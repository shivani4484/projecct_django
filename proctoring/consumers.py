"""
WebSocket consumers for proctoring functionality.
"""

import json
import asyncio
import logging
from datetime import datetime, timedelta
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.contrib.auth.models import AnonymousUser
from django.utils import timezone
from django.core.exceptions import ObjectDoesNotExist

logger = logging.getLogger('proctoring')


class ProctoringConsumer(AsyncWebsocketConsumer):
    """
    WebSocket consumer for handling proctoring sessions with real-time communication.
    """
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.session_id = None
        self.room_group_name = None
        self.proctoring_session = None
        self.exam_session = None
        self.user = None
        self.heartbeat_task = None
        self.reconnection_attempts = 0
        self.max_reconnection_attempts = 5
    
    async def connect(self):
        """Accept WebSocket connection for authenticated users."""
        try:
            self.session_id = self.scope['url_route']['kwargs']['session_id']
            self.room_group_name = f'proctoring_{self.session_id}'
            self.user = self.scope.get("user")
            
            # Check if user is authenticated
            if self.user == AnonymousUser() or not self.user:
                logger.warning(f"Unauthenticated connection attempt for session {self.session_id}")
                await self.close(code=4001)
                return
            
            # Validate and get exam session
            self.exam_session = await self.get_exam_session()
            if not self.exam_session:
                logger.error(f"Invalid exam session {self.session_id} for user {self.user.id}")
                await self.close(code=4004)
                return
            
            # Check if user owns this session
            if self.exam_session.candidate_id != self.user.id:
                logger.warning(f"Unauthorized access attempt to session {self.session_id} by user {self.user.id}")
                await self.close(code=4003)
                return
            
            # Get or create proctoring session
            self.proctoring_session = await self.get_or_create_proctoring_session()
            
            # Join room group
            await self.channel_layer.group_add(
                self.room_group_name,
                self.channel_name
            )
            
            # Update connection info
            await self.update_connection_info(connect=True)
            
            # Start heartbeat monitoring
            self.heartbeat_task = asyncio.create_task(self.heartbeat_monitor())
            
            await self.accept()
            
            # Send connection confirmation
            await self.send(text_data=json.dumps({
                'type': 'connection_established',
                'session_id': self.session_id,
                'timestamp': timezone.now().isoformat(),
                'message': 'Proctoring session connected successfully'
            }))
            
            logger.info(f"Proctoring connection established for session {self.session_id}")
            
        except Exception as e:
            logger.error(f"Error during WebSocket connection: {str(e)}")
            await self.close(code=4000)
    
    async def disconnect(self, close_code):
        """Handle WebSocket disconnection and cleanup."""
        try:
            # Cancel heartbeat task
            if self.heartbeat_task:
                self.heartbeat_task.cancel()
            
            # Leave room group
            if self.room_group_name:
                await self.channel_layer.group_discard(
                    self.room_group_name,
                    self.channel_name
                )
            
            # Update connection info
            await self.update_connection_info(connect=False)
            
            # Cleanup all processors
            await self.cleanup_processors()
            
            # Log disconnection incident if unexpected
            if close_code not in [1000, 1001]:  # Normal closure codes
                await self.log_incident(
                    incident_type='network_disconnection',
                    severity='medium',
                    description=f'Unexpected WebSocket disconnection with code {close_code}',
                    details={'close_code': close_code, 'reconnection_attempts': self.reconnection_attempts}
                )
            
            logger.info(f"Proctoring connection closed for session {self.session_id} with code {close_code}")
            
        except Exception as e:
            logger.error(f"Error during WebSocket disconnection: {str(e)}")
    
    async def receive(self, text_data):
        """Receive and process messages from WebSocket."""
        try:
            data = json.loads(text_data)
            message_type = data.get('type')
            
            # Update heartbeat
            await self.update_heartbeat()
            
            # Route message based on type
            if message_type == 'heartbeat':
                await self.handle_heartbeat(data)
            elif message_type == 'video_frame':
                await self.handle_video_frame(data)
            elif message_type == 'audio_data':
                await self.handle_audio_data(data)
            elif message_type == 'browser_activity':
                await self.handle_browser_activity(data)
            elif message_type == 'reconnection':
                await self.handle_reconnection(data)
            elif message_type == 'session_status':
                await self.handle_session_status(data)
            else:
                logger.warning(f"Unknown message type: {message_type}")
                await self.send_error('Unknown message type')
                
        except json.JSONDecodeError:
            logger.error(f"Invalid JSON received from session {self.session_id}")
            await self.send_error('Invalid JSON format')
        except Exception as e:
            logger.error(f"Error processing message: {str(e)}")
            await self.send_error('Message processing error')
    
    async def handle_heartbeat(self, data):
        """Handle heartbeat messages from client."""
        await self.send(text_data=json.dumps({
            'type': 'heartbeat_ack',
            'timestamp': timezone.now().isoformat(),
            'server_time': timezone.now().isoformat()
        }))
    
    async def handle_video_frame(self, data):
        """Process video frame data with face detection."""
        frame_data = data.get('frame_data')
        timestamp = data.get('timestamp')
        
        if not frame_data:
            await self.send_error('No frame data provided')
            return
        
        try:
            # Process frame asynchronously
            result = await self.process_video_frame(frame_data, timestamp)
            
            # Send acknowledgment with processing results
            response = {
                'type': 'video_frame_ack',
                'timestamp': timestamp,
                'processed': result['success'],
                'frame_count': result.get('frame_count', 0)
            }
            
            # Include face detection results if available
            if result.get('face_detection'):
                response['face_detection'] = {
                    'faces_detected': result['face_detection']['faces_detected'],
                    'method': result['face_detection']['method']
                }
            
            # Include incident alerts
            if result.get('incidents'):
                response['incidents'] = len(result['incidents'])
                
                # Send separate incident alerts
                for incident in result['incidents']:
                    await self.send(text_data=json.dumps({
                        'type': 'incident_detected',
                        'incident_type': incident['type'],
                        'severity': incident['severity'],
                        'description': incident['description'],
                        'timestamp': timezone.now().isoformat()
                    }))
            
            await self.send(text_data=json.dumps(response))
            
        except Exception as e:
            logger.error(f"Error processing video frame: {str(e)}")
            await self.send_error('Video frame processing failed')
    
    async def handle_audio_data(self, data):
        """Process audio data for background noise detection."""
        audio_data = data.get('audio_data')
        timestamp = data.get('timestamp')
        
        if not audio_data:
            await self.send_error('No audio data provided')
            return
        
        try:
            # Process audio chunk asynchronously
            result = await self.process_audio_chunk(audio_data, timestamp)
            
            # Send acknowledgment with processing results
            response = {
                'type': 'audio_data_ack',
                'timestamp': timestamp,
                'processed': result['success'],
                'chunk_count': result.get('chunk_count', 0)
            }
            
            # Include audio analysis results if available
            if result.get('audio_analysis'):
                response['audio_analysis'] = {
                    'classification': result['audio_analysis']['classification']['type'],
                    'status': result['audio_analysis']['status']
                }
            
            # Include incident alerts
            if result.get('incidents'):
                response['incidents'] = len(result['incidents'])
                
                # Send separate incident alerts
                for incident in result['incidents']:
                    await self.send(text_data=json.dumps({
                        'type': 'incident_detected',
                        'incident_type': incident['type'],
                        'severity': incident['severity'],
                        'description': incident['description'],
                        'timestamp': timezone.now().isoformat()
                    }))
            
            await self.send(text_data=json.dumps(response))
            
        except Exception as e:
            logger.error(f"Error processing audio data: {str(e)}")
            await self.send_error('Audio data processing failed')
    
    async def handle_browser_activity(self, data):
        """Process browser activity data for monitoring and incident detection."""
        activity_type = data.get('type')
        timestamp = data.get('timestamp')
        
        if not activity_type:
            await self.send_error('No activity type provided')
            return
        
        try:
            # Process browser activity asynchronously
            result = await self.process_browser_activity(data, timestamp)
            
            # Send acknowledgment with processing results
            response = {
                'type': 'browser_activity_ack',
                'activity_type': activity_type,
                'timestamp': timestamp,
                'processed': result['success'],
                'activity_count': result.get('activity_count', 0)
            }
            
            # Include browser analysis results if available
            if result.get('browser_analysis'):
                response['browser_analysis'] = {
                    'activity_type': result['browser_analysis']['activity_type'],
                    'status': result['browser_analysis']['status']
                }
            
            # Include incident alerts
            if result.get('incidents'):
                response['incidents'] = len(result['incidents'])
                
                # Send separate incident alerts
                for incident in result['incidents']:
                    await self.send(text_data=json.dumps({
                        'type': 'incident_detected',
                        'incident_type': incident['type'],
                        'severity': incident['severity'],
                        'description': incident['description'],
                        'timestamp': timezone.now().isoformat()
                    }))
            
            await self.send(text_data=json.dumps(response))
            
        except Exception as e:
            logger.error(f"Error processing browser activity: {str(e)}")
            await self.send_error('Browser activity processing failed')
    
    async def handle_reconnection(self, data):
        """Handle reconnection attempts."""
        self.reconnection_attempts = data.get('attempt', 0)
        
        if self.reconnection_attempts > self.max_reconnection_attempts:
            await self.log_incident(
                incident_type='network_disconnection',
                severity='high',
                description='Maximum reconnection attempts exceeded',
                details={'attempts': self.reconnection_attempts}
            )
            await self.close(code=4008)
            return
        
        await self.send(text_data=json.dumps({
            'type': 'reconnection_ack',
            'attempt': self.reconnection_attempts,
            'max_attempts': self.max_reconnection_attempts,
            'timestamp': timezone.now().isoformat()
        }))
    
    async def handle_session_status(self, data):
        """Handle session status updates."""
        status = data.get('status')
        
        if status == 'start':
            await self.start_proctoring_session()
        elif status == 'pause':
            await self.pause_proctoring_session()
        elif status == 'resume':
            await self.resume_proctoring_session()
        elif status == 'end':
            await self.end_proctoring_session()
    
    async def heartbeat_monitor(self):
        """Monitor heartbeat and detect connection issues."""
        try:
            while True:
                await asyncio.sleep(30)  # Check every 30 seconds
                
                if self.proctoring_session:
                    last_heartbeat = await self.get_last_heartbeat()
                    if last_heartbeat:
                        time_diff = timezone.now() - last_heartbeat
                        if time_diff > timedelta(minutes=2):  # No heartbeat for 2 minutes
                            await self.log_incident(
                                incident_type='network_disconnection',
                                severity='medium',
                                description='Heartbeat timeout detected',
                                details={'last_heartbeat': last_heartbeat.isoformat()}
                            )
                            break
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error(f"Error in heartbeat monitor: {str(e)}")
    
    async def send_error(self, message):
        """Send error message to client."""
        await self.send(text_data=json.dumps({
            'type': 'error',
            'message': message,
            'timestamp': timezone.now().isoformat()
        }))
    
    # Group message handlers
    async def proctoring_alert(self, event):
        """Send proctoring alert to WebSocket."""
        await self.send(text_data=json.dumps({
            'type': 'alert',
            'alert_type': event.get('alert_type'),
            'message': event['message'],
            'severity': event['severity'],
            'timestamp': event.get('timestamp', timezone.now().isoformat())
        }))
    
    async def proctoring_notification(self, event):
        """Send proctoring notification to WebSocket."""
        await self.send(text_data=json.dumps({
            'type': 'notification',
            'notification_type': event.get('notification_type'),
            'message': event['message'],
            'timestamp': event.get('timestamp', timezone.now().isoformat())
        }))
    
    async def session_update(self, event):
        """Send session update to WebSocket."""
        await self.send(text_data=json.dumps({
            'type': 'session_update',
            'update_type': event.get('update_type'),
            'data': event.get('data', {}),
            'timestamp': event.get('timestamp', timezone.now().isoformat())
        }))
    
    # Database operations (async wrappers)
    @database_sync_to_async
    def get_exam_session(self):
        """Get exam session from database."""
        try:
            from exams.models import ExamSession
            return ExamSession.objects.select_related('exam', 'candidate').get(
                id=self.session_id,
                status__in=['in_progress', 'paused']
            )
        except ObjectDoesNotExist:
            return None
    
    @database_sync_to_async
    def get_or_create_proctoring_session(self):
        """Get or create proctoring session."""
        try:
            from .models import ProctoringSession
            proctoring_session, created = ProctoringSession.objects.get_or_create(
                exam_session=self.exam_session,
                defaults={
                    'status': 'not_started',
                    'channel_name': self.channel_name,
                    'connection_count': 1,
                    'monitoring_config': {
                        'face_detection_enabled': True,
                        'audio_monitoring_enabled': True,
                        'browser_monitoring_enabled': True,
                        'recording_enabled': True
                    }
                }
            )
            
            if not created:
                # Update existing session
                proctoring_session.channel_name = self.channel_name
                proctoring_session.connection_count += 1
                proctoring_session.save()
            
            return proctoring_session
        except Exception as e:
            logger.error(f"Error creating proctoring session: {str(e)}")
            return None
    
    @database_sync_to_async
    def update_connection_info(self, connect=True):
        """Update connection information."""
        if self.proctoring_session:
            if connect:
                self.proctoring_session.connection_count += 1
                self.proctoring_session.channel_name = self.channel_name
            else:
                self.proctoring_session.connection_count = max(0, self.proctoring_session.connection_count - 1)
                if self.proctoring_session.connection_count == 0:
                    self.proctoring_session.channel_name = ''
            
            self.proctoring_session.save()
    
    @database_sync_to_async
    def update_heartbeat(self):
        """Update last heartbeat timestamp."""
        if self.proctoring_session:
            self.proctoring_session.update_heartbeat()
    
    @database_sync_to_async
    def get_last_heartbeat(self):
        """Get last heartbeat timestamp."""
        if self.proctoring_session:
            self.proctoring_session.refresh_from_db()
            return self.proctoring_session.last_heartbeat
        return None
    
    @database_sync_to_async
    def start_proctoring_session(self):
        """Start proctoring session."""
        if self.proctoring_session and self.proctoring_session.status == 'not_started':
            self.proctoring_session.start_session(self.channel_name)
    
    @database_sync_to_async
    def pause_proctoring_session(self):
        """Pause proctoring session."""
        if self.proctoring_session and self.proctoring_session.status == 'active':
            self.proctoring_session.status = 'paused'
            self.proctoring_session.save()
    
    @database_sync_to_async
    def resume_proctoring_session(self):
        """Resume proctoring session."""
        if self.proctoring_session and self.proctoring_session.status == 'paused':
            self.proctoring_session.status = 'active'
            self.proctoring_session.save()
    
    @database_sync_to_async
    def end_proctoring_session(self):
        """End proctoring session."""
        if self.proctoring_session:
            self.proctoring_session.end_session()
    
    @database_sync_to_async
    def cleanup_processors(self):
        """Cleanup all processors for this session."""
        try:
            if self.proctoring_session:
                # Cleanup video processor
                from .video_processing import video_manager
                video_manager.remove_processor(self.proctoring_session.id)
                
                # Cleanup audio processor
                from .audio_processing import audio_manager
                audio_manager.remove_processor(self.proctoring_session.id)
                
                # Cleanup browser monitor
                from .browser_monitoring import browser_manager
                browser_manager.remove_monitor(self.proctoring_session.id)
                
        except Exception as e:
            logger.error(f"Error cleaning up processors: {str(e)}")
    
    @database_sync_to_async
    def log_incident(self, incident_type, severity, description, details=None):
        """Log a proctoring incident."""
        try:
            from .models import ProctoringIncident
            
            if self.proctoring_session:
                incident = ProctoringIncident.objects.create(
                    proctoring_session=self.proctoring_session,
                    incident_type=incident_type,
                    severity=severity,
                    description=description,
                    details=details or {},
                    auto_detected=True
                )
                
                # Update session incident count
                self.proctoring_session.increment_incidents()
                
                return incident
        except Exception as e:
            logger.error(f"Error logging incident: {str(e)}")
            return None
    
    @database_sync_to_async
    def process_video_frame(self, frame_data, timestamp):
        """Process video frame with face detection."""
        try:
            from .video_processing import video_manager
            
            if self.proctoring_session:
                processor = video_manager.get_processor(self.proctoring_session)
                result = processor.process_frame(frame_data, timestamp)
                return result
            else:
                return {'success': False, 'error': 'No proctoring session'}
        except Exception as e:
            logger.error(f"Error in video frame processing: {str(e)}")
            return {'success': False, 'error': str(e)}
    
    @database_sync_to_async
    def process_audio_chunk(self, audio_data, timestamp):
        """Process audio chunk for background noise detection."""
        try:
            from .audio_processing import audio_manager
            
            if self.proctoring_session:
                processor = audio_manager.get_processor(self.proctoring_session)
                result = processor.process_audio_chunk(audio_data, timestamp)
                result['chunk_count'] = processor.chunk_count
                return result
            else:
                return {'success': False, 'error': 'No proctoring session'}
        except Exception as e:
            logger.error(f"Error in audio chunk processing: {str(e)}")
            return {'success': False, 'error': str(e)}
    
    @database_sync_to_async
    def process_browser_activity(self, activity_data, timestamp):
        """Process browser activity for monitoring and incident detection."""
        try:
            from .browser_monitoring import browser_manager
            
            if self.proctoring_session:
                monitor = browser_manager.get_monitor(self.proctoring_session)
                result = monitor.process_browser_activity(activity_data, timestamp)
                result['activity_count'] = monitor.activity_count
                return result
            else:
                return {'success': False, 'error': 'No proctoring session'}
        except Exception as e:
            logger.error(f"Error in browser activity processing: {str(e)}")
            return {'success': False, 'error': str(e)}


class AdminProctoringConsumer(AsyncWebsocketConsumer):
    """
    WebSocket consumer for admin monitoring of proctoring sessions.
    """
    
    async def connect(self):
        """Accept WebSocket connection for admin users."""
        self.user = self.scope.get("user")
        
        # Check if user is authenticated and is admin
        if (self.user == AnonymousUser() or 
            not self.user or 
            not hasattr(self.user, 'role') or 
            self.user.role != 'admin'):
            await self.close(code=4003)
            return
        
        # Join admin monitoring group
        await self.channel_layer.group_add(
            'admin_proctoring_monitor',
            self.channel_name
        )
        
        await self.accept()
        
        # Send connection confirmation
        await self.send(text_data=json.dumps({
            'type': 'admin_connected',
            'timestamp': timezone.now().isoformat(),
            'message': 'Admin monitoring connected'
        }))
    
    async def disconnect(self, close_code):
        """Handle admin disconnection."""
        await self.channel_layer.group_discard(
            'admin_proctoring_monitor',
            self.channel_name
        )
    
    async def receive(self, text_data):
        """Handle admin commands."""
        try:
            data = json.loads(text_data)
            command = data.get('command')
            
            if command == 'get_active_sessions':
                await self.send_active_sessions()
            elif command == 'get_session_details':
                session_id = data.get('session_id')
                await self.send_session_details(session_id)
            elif command == 'acknowledge_alert':
                alert_id = data.get('alert_id')
                await self.acknowledge_alert(alert_id)
                
        except json.JSONDecodeError:
            await self.send_error('Invalid JSON format')
        except Exception as e:
            logger.error(f"Error processing admin command: {str(e)}")
            await self.send_error('Command processing error')
    
    async def send_active_sessions(self):
        """Send list of active proctoring sessions."""
        sessions = await self.get_active_sessions()
        await self.send(text_data=json.dumps({
            'type': 'active_sessions',
            'sessions': sessions,
            'timestamp': timezone.now().isoformat()
        }))
    
    async def send_session_details(self, session_id):
        """Send detailed information about a specific session."""
        details = await self.get_session_details(session_id)
        await self.send(text_data=json.dumps({
            'type': 'session_details',
            'session_id': session_id,
            'details': details,
            'timestamp': timezone.now().isoformat()
        }))
    
    async def send_error(self, message):
        """Send error message to admin."""
        await self.send(text_data=json.dumps({
            'type': 'error',
            'message': message,
            'timestamp': timezone.now().isoformat()
        }))
    
    # Group message handlers for admin notifications
    async def admin_alert(self, event):
        """Send alert to admin."""
        await self.send(text_data=json.dumps({
            'type': 'admin_alert',
            'alert_data': event['alert_data'],
            'timestamp': event.get('timestamp', timezone.now().isoformat())
        }))
    
    async def real_time_alert(self, event):
        """Send real-time alert to admin."""
        await self.send(text_data=json.dumps({
            'type': 'real_time_alert',
            'alert_data': event['alert_data'],
            'timestamp': event.get('timestamp', timezone.now().isoformat())
        }))
    
    async def session_status_update(self, event):
        """Send session status update to admin."""
        await self.send(text_data=json.dumps({
            'type': 'session_status_update',
            'session_data': event['session_data'],
            'timestamp': event.get('timestamp', timezone.now().isoformat())
        }))
    
    @database_sync_to_async
    def get_active_sessions(self):
        """Get list of active proctoring sessions."""
        try:
            from .models import ProctoringSession
            sessions = ProctoringSession.objects.filter(
                status='active'
            ).select_related('exam_session__candidate', 'exam_session__exam')
            
            return [
                {
                    'id': session.id,
                    'exam_session_id': session.exam_session.id,
                    'candidate_name': session.exam_session.candidate.get_full_name(),
                    'exam_title': session.exam_session.exam.title,
                    'incidents_count': session.incidents_count,
                    'duration': session.duration_seconds,
                    'connection_count': session.connection_count
                }
                for session in sessions
            ]
        except Exception as e:
            logger.error(f"Error getting active sessions: {str(e)}")
            return []
    
    @database_sync_to_async
    def get_session_details(self, session_id):
        """Get detailed information about a session."""
        try:
            from .models import ProctoringSession
            session = ProctoringSession.objects.select_related(
                'exam_session__candidate', 'exam_session__exam'
            ).get(id=session_id)
            
            return {
                'id': session.id,
                'status': session.status,
                'exam_session': {
                    'id': session.exam_session.id,
                    'candidate': session.exam_session.candidate.get_full_name(),
                    'exam': session.exam_session.exam.title,
                    'start_time': session.exam_session.start_time.isoformat() if session.exam_session.start_time else None
                },
                'incidents_count': session.incidents_count,
                'face_detection_failures': session.face_detection_failures,
                'audio_anomalies_count': session.audio_anomalies_count,
                'browser_violations_count': session.browser_violations_count,
                'connection_count': session.connection_count,
                'last_heartbeat': session.last_heartbeat.isoformat() if session.last_heartbeat else None,
                'duration': session.duration_seconds
            }
        except Exception as e:
            logger.error(f"Error getting session details: {str(e)}")
            return None
    
    @database_sync_to_async
    def acknowledge_alert(self, alert_id):
        """Acknowledge an alert."""
        try:
            from .models import ProctoringAlert
            alert = ProctoringAlert.objects.get(id=alert_id)
            alert.acknowledge(self.user)
            return True
        except Exception as e:
            logger.error(f"Error acknowledging alert: {str(e)}")
            return False