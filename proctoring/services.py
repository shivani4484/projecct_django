"""
Proctoring services for session management and real-time communication.
"""

import logging
from typing import Optional, Dict, Any, List
from django.utils import timezone
from django.contrib.auth import get_user_model
try:
    from channels.layers import get_channel_layer
    from asgiref.sync import async_to_sync
    channel_layer = get_channel_layer()
except ImportError:
    # Fallback if channels is not properly configured
    channel_layer = None
    def async_to_sync(func):
        return lambda *args, **kwargs: None
from .models import ProctoringSession, ProctoringIncident, ProctoringAlert

User = get_user_model()
logger = logging.getLogger('proctoring')


class ProctoringSessionManager:
    """
    Service class for managing proctoring sessions and real-time communication.
    """
    
    @staticmethod
    def create_session(exam_session, monitoring_config: Optional[Dict] = None) -> ProctoringSession:
        """
        Create a new proctoring session for an exam session.
        
        Args:
            exam_session: ExamSession instance
            monitoring_config: Optional monitoring configuration
            
        Returns:
            ProctoringSession instance
        """
        default_config = {
            'face_detection_enabled': True,
            'audio_monitoring_enabled': True,
            'browser_monitoring_enabled': True,
            'recording_enabled': True,
            'audio_recording_enabled': True,
            'incident_threshold': 5,
            'auto_submit_on_critical': True,
            'audio_analysis_enabled': True,
            'browser_activity_tracking': True
        }
        
        if monitoring_config:
            default_config.update(monitoring_config)
        
        proctoring_session = ProctoringSession.objects.create(
            exam_session=exam_session,
            status='not_started',
            monitoring_config=default_config
        )
        
        logger.info(f"Created proctoring session {proctoring_session.id} for exam session {exam_session.id}")
        return proctoring_session
    
    @staticmethod
    def get_session(session_id: int) -> Optional[ProctoringSession]:
        """
        Get proctoring session by ID.
        
        Args:
            session_id: Proctoring session ID
            
        Returns:
            ProctoringSession instance or None
        """
        try:
            return ProctoringSession.objects.select_related(
                'exam_session__candidate',
                'exam_session__exam'
            ).get(id=session_id)
        except ProctoringSession.DoesNotExist:
            return None
    
    @staticmethod
    def get_session_by_exam_session(exam_session_id: int) -> Optional[ProctoringSession]:
        """
        Get proctoring session by exam session ID.
        
        Args:
            exam_session_id: Exam session ID
            
        Returns:
            ProctoringSession instance or None
        """
        try:
            return ProctoringSession.objects.select_related(
                'exam_session__candidate',
                'exam_session__exam'
            ).get(exam_session_id=exam_session_id)
        except ProctoringSession.DoesNotExist:
            return None
    
    @staticmethod
    def start_session(session_id: int, channel_name: str = '') -> bool:
        """
        Start a proctoring session.
        
        Args:
            session_id: Proctoring session ID
            channel_name: WebSocket channel name
            
        Returns:
            True if started successfully, False otherwise
        """
        try:
            session = ProctoringSession.objects.get(id=session_id)
            session.start_session(channel_name)
            
            # Notify admin monitoring
            ProctoringSessionManager.notify_admin_session_update(session, 'started')
            
            logger.info(f"Started proctoring session {session_id}")
            return True
        except ProctoringSession.DoesNotExist:
            logger.error(f"Proctoring session {session_id} not found")
            return False
        except Exception as e:
            logger.error(f"Error starting proctoring session {session_id}: {str(e)}")
            return False
    
    @staticmethod
    def end_session(session_id: int) -> bool:
        """
        End a proctoring session.
        
        Args:
            session_id: Proctoring session ID
            
        Returns:
            True if ended successfully, False otherwise
        """
        try:
            session = ProctoringSession.objects.get(id=session_id)
            session.end_session()
            
            # Notify admin monitoring
            ProctoringSessionManager.notify_admin_session_update(session, 'ended')
            
            logger.info(f"Ended proctoring session {session_id}")
            return True
        except ProctoringSession.DoesNotExist:
            logger.error(f"Proctoring session {session_id} not found")
            return False
        except Exception as e:
            logger.error(f"Error ending proctoring session {session_id}: {str(e)}")
            return False
    
    @staticmethod
    def get_active_sessions() -> List[ProctoringSession]:
        """
        Get all active proctoring sessions.
        
        Returns:
            List of active ProctoringSession instances
        """
        return ProctoringSession.objects.filter(
            status='active'
        ).select_related('exam_session__candidate', 'exam_session__exam')
    
    @staticmethod
    def notify_admin_session_update(session: ProctoringSession, update_type: str):
        """
        Notify admin monitoring about session updates.
        
        Args:
            session: ProctoringSession instance
            update_type: Type of update (started, ended, incident, etc.)
        """
        try:
            session_data = {
                'id': session.id,
                'exam_session_id': session.exam_session.id,
                'candidate_name': session.exam_session.candidate.get_full_name(),
                'exam_title': session.exam_session.exam.title,
                'status': session.status,
                'incidents_count': session.incidents_count,
                'update_type': update_type,
                'timestamp': timezone.now().isoformat()
            }
            
            if channel_layer:
                async_to_sync(channel_layer.group_send)(
                    'admin_proctoring_monitor',
                    {
                        'type': 'session_status_update',
                        'session_data': session_data,
                        'timestamp': timezone.now().isoformat()
                    }
                )
        except Exception as e:
            logger.error(f"Error notifying admin about session update: {str(e)}")


class IncidentManager:
    """
    Service class for managing proctoring incidents.
    """
    
    @staticmethod
    def log_incident(
        proctoring_session: ProctoringSession,
        incident_type: str,
        severity: str,
        description: str,
        details: Optional[Dict] = None,
        confidence_score: Optional[float] = None,
        screenshot_path: Optional[str] = None,
        video_timestamp: Optional[int] = None
    ) -> ProctoringIncident:
        """
        Log a proctoring incident.
        
        Args:
            proctoring_session: ProctoringSession instance
            incident_type: Type of incident
            severity: Severity level
            description: Incident description
            details: Additional incident details
            confidence_score: AI confidence score
            screenshot_path: Path to screenshot
            video_timestamp: Timestamp in video
            
        Returns:
            ProctoringIncident instance
        """
        incident = ProctoringIncident.objects.create(
            proctoring_session=proctoring_session,
            incident_type=incident_type,
            severity=severity,
            description=description,
            details=details or {},
            confidence_score=confidence_score,
            screenshot_path=screenshot_path,
            video_timestamp=video_timestamp,
            auto_detected=True
        )
        
        # Update session incident count
        proctoring_session.increment_incidents()
        
        # Check if incident threshold is exceeded
        IncidentManager.check_incident_threshold(proctoring_session)
        
        # Send real-time notification
        IncidentManager.notify_incident(incident)
        
        logger.info(f"Logged {severity} incident: {incident_type} for session {proctoring_session.id}")
        return incident
    
    @staticmethod
    def check_incident_threshold(proctoring_session: ProctoringSession):
        """
        Check if incident threshold is exceeded and take action.
        
        Args:
            proctoring_session: ProctoringSession instance
        """
        threshold = proctoring_session.monitoring_config.get('incident_threshold', 5)
        
        if proctoring_session.incidents_count >= threshold:
            # Create alert
            AlertManager.create_alert(
                proctoring_session=proctoring_session,
                alert_type='incident_threshold',
                title='Incident Threshold Exceeded',
                message=f'Session has exceeded incident threshold ({threshold} incidents)',
                metadata={'threshold': threshold, 'current_count': proctoring_session.incidents_count}
            )
            
            # Auto-submit if configured
            if proctoring_session.monitoring_config.get('auto_submit_on_critical', False):
                try:
                    exam_session = proctoring_session.exam_session
                    if exam_session.can_submit:
                        exam_session.submit_session(auto_submit=True)
                        logger.warning(f"Auto-submitted exam session {exam_session.id} due to incident threshold")
                except Exception as e:
                    logger.error(f"Error auto-submitting exam session: {str(e)}")
    
    @staticmethod
    def notify_incident(incident: ProctoringIncident):
        """
        Send real-time notification about incident.
        
        Args:
            incident: ProctoringIncident instance
        """
        try:
            # Notify candidate
            if channel_layer:
                room_group_name = f'proctoring_{incident.proctoring_session.exam_session.id}'
                async_to_sync(channel_layer.group_send)(
                    room_group_name,
                    {
                        'type': 'proctoring_alert',
                        'alert_type': 'incident_detected',
                        'message': f'Incident detected: {incident.get_incident_type_display()}',
                        'severity': incident.severity,
                        'timestamp': incident.timestamp.isoformat()
                    }
                )
            
            # Notify admin if high severity
            if incident.severity in ['high', 'critical'] and channel_layer:
                async_to_sync(channel_layer.group_send)(
                    'admin_proctoring_monitor',
                    {
                        'type': 'admin_alert',
                        'alert_data': {
                            'incident_id': incident.id,
                            'session_id': incident.proctoring_session.id,
                            'exam_session_id': incident.proctoring_session.exam_session.id,
                            'candidate_name': incident.proctoring_session.exam_session.candidate.get_full_name(),
                            'incident_type': incident.incident_type,
                            'severity': incident.severity,
                            'description': incident.description
                        },
                        'timestamp': incident.timestamp.isoformat()
                    }
                )
        except Exception as e:
            logger.error(f"Error notifying incident: {str(e)}")
    
    @staticmethod
    def get_session_incidents(session_id: int, severity: Optional[str] = None) -> List[ProctoringIncident]:
        """
        Get incidents for a proctoring session.
        
        Args:
            session_id: Proctoring session ID
            severity: Optional severity filter
            
        Returns:
            List of ProctoringIncident instances
        """
        queryset = ProctoringIncident.objects.filter(proctoring_session_id=session_id)
        
        if severity:
            queryset = queryset.filter(severity=severity)
        
        return queryset.order_by('-timestamp')


class AlertManager:
    """
    Service class for managing proctoring alerts.
    """
    
    @staticmethod
    def create_alert(
        proctoring_session: ProctoringSession,
        alert_type: str,
        title: str,
        message: str,
        metadata: Optional[Dict] = None
    ) -> ProctoringAlert:
        """
        Create a proctoring alert.
        
        Args:
            proctoring_session: ProctoringSession instance
            alert_type: Type of alert
            title: Alert title
            message: Alert message
            metadata: Additional metadata
            
        Returns:
            ProctoringAlert instance
        """
        alert = ProctoringAlert.objects.create(
            proctoring_session=proctoring_session,
            alert_type=alert_type,
            title=title,
            message=message,
            metadata=metadata or {}
        )
        
        # Send real-time notification to admin
        AlertManager.notify_alert(alert)
        
        logger.info(f"Created alert: {title} for session {proctoring_session.id}")
        return alert
    
    @staticmethod
    def notify_alert(alert: ProctoringAlert):
        """
        Send real-time notification about alert.
        
        Args:
            alert: ProctoringAlert instance
        """
        try:
            if channel_layer:
                async_to_sync(channel_layer.group_send)(
                    'admin_proctoring_monitor',
                    {
                        'type': 'admin_alert',
                        'alert_data': {
                            'alert_id': alert.id,
                            'alert_type': alert.alert_type,
                            'title': alert.title,
                            'message': alert.message,
                            'session_id': alert.proctoring_session.id,
                            'exam_session_id': alert.proctoring_session.exam_session.id,
                            'candidate_name': alert.proctoring_session.exam_session.candidate.get_full_name(),
                            'status': alert.status
                        },
                        'timestamp': alert.created_at.isoformat()
                    }
                )
        except Exception as e:
            logger.error(f"Error notifying alert: {str(e)}")
    
    @staticmethod
    def acknowledge_alert(alert_id: int, admin_user: User) -> bool:
        """
        Acknowledge an alert.
        
        Args:
            alert_id: Alert ID
            admin_user: Admin user acknowledging the alert
            
        Returns:
            True if acknowledged successfully, False otherwise
        """
        try:
            alert = ProctoringAlert.objects.get(id=alert_id)
            alert.acknowledge(admin_user)
            
            logger.info(f"Alert {alert_id} acknowledged by {admin_user.username}")
            return True
        except ProctoringAlert.DoesNotExist:
            logger.error(f"Alert {alert_id} not found")
            return False
        except Exception as e:
            logger.error(f"Error acknowledging alert {alert_id}: {str(e)}")
            return False
    
    @staticmethod
    def resolve_alert(alert_id: int, admin_user: User) -> bool:
        """
        Resolve an alert.
        
        Args:
            alert_id: Alert ID
            admin_user: Admin user resolving the alert
            
        Returns:
            True if resolved successfully, False otherwise
        """
        try:
            alert = ProctoringAlert.objects.get(id=alert_id)
            alert.resolve(admin_user)
            
            logger.info(f"Alert {alert_id} resolved by {admin_user.username}")
            return True
        except ProctoringAlert.DoesNotExist:
            logger.error(f"Alert {alert_id} not found")
            return False
        except Exception as e:
            logger.error(f"Error resolving alert {alert_id}: {str(e)}")
            return False
    
    @staticmethod
    def get_pending_alerts() -> List[ProctoringAlert]:
        """
        Get all pending alerts.
        
        Returns:
            List of pending ProctoringAlert instances
        """
        return ProctoringAlert.objects.filter(
            status='pending'
        ).select_related('proctoring_session__exam_session__candidate').order_by('-created_at')


class ConnectionManager:
    """
    Service class for managing WebSocket connections and reconnection logic.
    """
    
    @staticmethod
    def handle_connection_lost(session_id: int, reason: str = 'unknown'):
        """
        Handle lost WebSocket connection.
        
        Args:
            session_id: Exam session ID
            reason: Reason for connection loss
        """
        try:
            proctoring_session = ProctoringSessionManager.get_session_by_exam_session(session_id)
            if proctoring_session:
                # Log incident
                IncidentManager.log_incident(
                    proctoring_session=proctoring_session,
                    incident_type='network_disconnection',
                    severity='medium',
                    description=f'WebSocket connection lost: {reason}',
                    details={'reason': reason, 'timestamp': timezone.now().isoformat()}
                )
                
                # Update connection count
                proctoring_session.connection_count = 0
                proctoring_session.channel_name = ''
                proctoring_session.save()
                
                logger.warning(f"Connection lost for session {session_id}: {reason}")
        except Exception as e:
            logger.error(f"Error handling connection loss: {str(e)}")
    
    @staticmethod
    def handle_reconnection(session_id: int, attempt: int):
        """
        Handle WebSocket reconnection attempt.
        
        Args:
            session_id: Exam session ID
            attempt: Reconnection attempt number
        """
        try:
            proctoring_session = ProctoringSessionManager.get_session_by_exam_session(session_id)
            if proctoring_session:
                if attempt > 5:  # Max reconnection attempts
                    # Create critical alert
                    AlertManager.create_alert(
                        proctoring_session=proctoring_session,
                        alert_type='connection_lost',
                        title='Connection Lost - Max Attempts Exceeded',
                        message=f'Candidate has exceeded maximum reconnection attempts ({attempt})',
                        metadata={'attempts': attempt, 'max_attempts': 5}
                    )
                
                logger.info(f"Reconnection attempt {attempt} for session {session_id}")
        except Exception as e:
            logger.error(f"Error handling reconnection: {str(e)}")
    
    @staticmethod
    def send_notification_to_session(session_id: int, notification_type: str, message: str, data: Optional[Dict] = None):
        """
        Send notification to a specific proctoring session.
        
        Args:
            session_id: Exam session ID
            notification_type: Type of notification
            message: Notification message
            data: Additional data
        """
        try:
            if channel_layer:
                room_group_name = f'proctoring_{session_id}'
                async_to_sync(channel_layer.group_send)(
                    room_group_name,
                    {
                        'type': 'proctoring_notification',
                        'notification_type': notification_type,
                        'message': message,
                        'data': data or {},
                        'timestamp': timezone.now().isoformat()
                    }
                )
        except Exception as e:
            logger.error(f"Error sending notification to session {session_id}: {str(e)}")
    
    @staticmethod
    def broadcast_to_all_sessions(notification_type: str, message: str, data: Optional[Dict] = None):
        """
        Broadcast notification to all active proctoring sessions.
        
        Args:
            notification_type: Type of notification
            message: Notification message
            data: Additional data
        """
        try:
            active_sessions = ProctoringSessionManager.get_active_sessions()
            
            for session in active_sessions:
                ConnectionManager.send_notification_to_session(
                    session.exam_session.id,
                    notification_type,
                    message,
                    data
                )
        except Exception as e:
            logger.error(f"Error broadcasting to all sessions: {str(e)}")