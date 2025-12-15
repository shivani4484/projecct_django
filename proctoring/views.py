"""
API views for proctoring functionality.
"""

import logging
from rest_framework import status, permissions
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.views import APIView
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.contrib.auth import get_user_model
from django.db import models
from exams.models import ExamSession
from .models import ProctoringSession, ProctoringIncident, ProctoringAlert
from .services import ProctoringSessionManager, IncidentManager, AlertManager
from users.permissions import IsCandidateUser, IsAdminUser, IsExaminerUser, IsAdminOrExaminer, CanViewProctoring

User = get_user_model()
logger = logging.getLogger('proctoring')


class ProctoringSessionView(APIView):
    """
    API view for managing proctoring sessions.
    """
    
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request, session_id=None):
        """Get proctoring session information."""
        if session_id:
            # Get specific session
            proctoring_session = get_object_or_404(ProctoringSession, id=session_id)
            
            # Check permissions
            if (request.user.role == 'candidate' and 
                proctoring_session.exam_session.candidate != request.user):
                return Response(
                    {'error': 'Permission denied'},
                    status=status.HTTP_403_FORBIDDEN
                )
            
            data = {
                'id': proctoring_session.id,
                'exam_session_id': proctoring_session.exam_session.id,
                'status': proctoring_session.status,
                'incidents_count': proctoring_session.incidents_count,
                'connection_count': proctoring_session.connection_count,
                'last_heartbeat': proctoring_session.last_heartbeat,
                'monitoring_config': proctoring_session.monitoring_config,
                'started_at': proctoring_session.started_at,
                'ended_at': proctoring_session.ended_at,
                'duration_seconds': proctoring_session.duration_seconds
            }
            
            return Response(data)
        
        else:
            # Get sessions based on user role
            if request.user.role == 'admin':
                sessions = ProctoringSession.objects.all()
            elif request.user.role == 'examiner':
                sessions = ProctoringSession.objects.filter(
                    exam_session__exam__created_by=request.user
                )
            else:  # candidate
                sessions = ProctoringSession.objects.filter(
                    exam_session__candidate=request.user
                )
            
            sessions = sessions.select_related(
                'exam_session__candidate', 'exam_session__exam'
            ).order_by('-created_at')
            
            data = []
            for session in sessions:
                data.append({
                    'id': session.id,
                    'exam_session_id': session.exam_session.id,
                    'candidate_name': session.exam_session.candidate.get_full_name(),
                    'exam_title': session.exam_session.exam.title,
                    'status': session.status,
                    'incidents_count': session.incidents_count,
                    'created_at': session.created_at,
                    'duration_seconds': session.duration_seconds
                })
            
            return Response(data)
    
    def post(self, request):
        """Create or start a proctoring session."""
        exam_session_id = request.data.get('exam_session_id')
        action = request.data.get('action', 'create')
        
        if not exam_session_id:
            return Response(
                {'error': 'exam_session_id is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        exam_session = get_object_or_404(ExamSession, id=exam_session_id)
        
        # Check permissions
        if (request.user.role == 'candidate' and 
            exam_session.candidate != request.user):
            return Response(
                {'error': 'Permission denied'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        try:
            if action == 'create':
                # Create new proctoring session
                monitoring_config = request.data.get('monitoring_config', {})
                proctoring_session = ProctoringSessionManager.create_session(
                    exam_session, monitoring_config
                )
                
                return Response({
                    'id': proctoring_session.id,
                    'status': proctoring_session.status,
                    'message': 'Proctoring session created successfully'
                }, status=status.HTTP_201_CREATED)
            
            elif action == 'start':
                # Start existing session
                proctoring_session = ProctoringSessionManager.get_session_by_exam_session(
                    exam_session_id
                )
                
                if not proctoring_session:
                    return Response(
                        {'error': 'Proctoring session not found'},
                        status=status.HTTP_404_NOT_FOUND
                    )
                
                success = ProctoringSessionManager.start_session(proctoring_session.id)
                
                if success:
                    return Response({
                        'id': proctoring_session.id,
                        'status': 'active',
                        'message': 'Proctoring session started successfully'
                    })
                else:
                    return Response(
                        {'error': 'Failed to start proctoring session'},
                        status=status.HTTP_400_BAD_REQUEST
                    )
            
            else:
                return Response(
                    {'error': 'Invalid action'},
                    status=status.HTTP_400_BAD_REQUEST
                )
        
        except Exception as e:
            logger.error(f"Error in proctoring session operation: {str(e)}")
            return Response(
                {'error': 'Internal server error'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    def patch(self, request, session_id):
        """Update proctoring session status."""
        proctoring_session = get_object_or_404(ProctoringSession, id=session_id)
        
        # Check permissions
        if (request.user.role == 'candidate' and 
            proctoring_session.exam_session.candidate != request.user):
            return Response(
                {'error': 'Permission denied'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        action = request.data.get('action')
        
        try:
            if action == 'end':
                success = ProctoringSessionManager.end_session(session_id)
                if success:
                    return Response({
                        'status': 'completed',
                        'message': 'Proctoring session ended successfully'
                    })
                else:
                    return Response(
                        {'error': 'Failed to end proctoring session'},
                        status=status.HTTP_400_BAD_REQUEST
                    )
            
            elif action == 'pause':
                proctoring_session.status = 'paused'
                proctoring_session.save()
                return Response({
                    'status': 'paused',
                    'message': 'Proctoring session paused'
                })
            
            elif action == 'resume':
                proctoring_session.status = 'active'
                proctoring_session.save()
                return Response({
                    'status': 'active',
                    'message': 'Proctoring session resumed'
                })
            
            else:
                return Response(
                    {'error': 'Invalid action'},
                    status=status.HTTP_400_BAD_REQUEST
                )
        
        except Exception as e:
            logger.error(f"Error updating proctoring session: {str(e)}")
            return Response(
                {'error': 'Internal server error'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class ProctoringIncidentView(APIView):
    """
    API view for managing proctoring incidents.
    """
    
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request, session_id=None):
        """Get proctoring incidents."""
        if session_id:
            # Get incidents for specific session
            proctoring_session = get_object_or_404(ProctoringSession, id=session_id)
            
            # Check permissions
            if (request.user.role == 'candidate' and 
                proctoring_session.exam_session.candidate != request.user):
                return Response(
                    {'error': 'Permission denied'},
                    status=status.HTTP_403_FORBIDDEN
                )
            
            severity_filter = request.query_params.get('severity')
            incidents = IncidentManager.get_session_incidents(session_id, severity_filter)
            
            data = []
            for incident in incidents:
                incident_data = {
                    'id': incident.id,
                    'incident_type': incident.incident_type,
                    'severity': incident.severity,
                    'description': incident.description,
                    'timestamp': incident.timestamp,
                    'auto_detected': incident.auto_detected,
                    'is_reviewed': incident.is_reviewed,
                    'confidence_score': incident.confidence_score
                }
                
                # Include review info for admin/examiner
                if request.user.role in ['admin', 'examiner']:
                    incident_data.update({
                        'details': incident.details,
                        'screenshot_path': incident.screenshot_path,
                        'video_timestamp': incident.video_timestamp,
                        'reviewed_by': incident.reviewed_by.username if incident.reviewed_by else None,
                        'reviewed_at': incident.reviewed_at,
                        'is_false_positive': incident.is_false_positive
                    })
                
                data.append(incident_data)
            
            return Response(data)
        
        else:
            return Response(
                {'error': 'session_id is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
    
    def post(self, request):
        """Create a new incident (manual reporting)."""
        session_id = request.data.get('session_id')
        incident_type = request.data.get('incident_type')
        severity = request.data.get('severity', 'medium')
        description = request.data.get('description', '')
        details = request.data.get('details', {})
        
        if not session_id or not incident_type:
            return Response(
                {'error': 'session_id and incident_type are required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        proctoring_session = get_object_or_404(ProctoringSession, id=session_id)
        
        # Check permissions (only admin can manually create incidents)
        if request.user.role != 'admin':
            return Response(
                {'error': 'Permission denied'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        try:
            incident = IncidentManager.log_incident(
                proctoring_session=proctoring_session,
                incident_type=incident_type,
                severity=severity,
                description=description,
                details=details
            )
            
            return Response({
                'id': incident.id,
                'message': 'Incident created successfully'
            }, status=status.HTTP_201_CREATED)
        
        except Exception as e:
            logger.error(f"Error creating incident: {str(e)}")
            return Response(
                {'error': 'Internal server error'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class ProctoringAlertView(APIView):
    """
    API view for managing proctoring alerts.
    """
    
    permission_classes = [permissions.IsAuthenticated, CanViewProctoring]
    
    def get(self, request):
        """Get proctoring alerts."""
        status_filter = request.query_params.get('status', 'pending')
        
        if status_filter == 'all':
            alerts = ProctoringAlert.objects.all()
        else:
            alerts = ProctoringAlert.objects.filter(status=status_filter)
        
        alerts = alerts.select_related(
            'proctoring_session__exam_session__candidate',
            'proctoring_session__exam_session__exam'
        ).order_by('-created_at')
        
        data = []
        for alert in alerts:
            data.append({
                'id': alert.id,
                'alert_type': alert.alert_type,
                'status': alert.status,
                'title': alert.title,
                'message': alert.message,
                'session_id': alert.proctoring_session.id,
                'exam_session_id': alert.proctoring_session.exam_session.id,
                'candidate_name': alert.proctoring_session.exam_session.candidate.get_full_name(),
                'exam_title': alert.proctoring_session.exam_session.exam.title,
                'created_at': alert.created_at,
                'acknowledged_by': alert.acknowledged_by.username if alert.acknowledged_by else None,
                'acknowledged_at': alert.acknowledged_at,
                'resolved_by': alert.resolved_by.username if alert.resolved_by else None,
                'resolved_at': alert.resolved_at
            })
        
        return Response(data)
    
    def patch(self, request, alert_id):
        """Update alert status."""
        alert = get_object_or_404(ProctoringAlert, id=alert_id)
        action = request.data.get('action')
        
        try:
            if action == 'acknowledge':
                success = AlertManager.acknowledge_alert(alert_id, request.user)
                if success:
                    return Response({
                        'status': 'acknowledged',
                        'message': 'Alert acknowledged successfully'
                    })
            
            elif action == 'resolve':
                success = AlertManager.resolve_alert(alert_id, request.user)
                if success:
                    return Response({
                        'status': 'resolved',
                        'message': 'Alert resolved successfully'
                    })
            
            elif action == 'dismiss':
                alert.dismiss(request.user)
                return Response({
                    'status': 'dismissed',
                    'message': 'Alert dismissed successfully'
                })
            
            else:
                return Response(
                    {'error': 'Invalid action'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            return Response(
                {'error': 'Failed to update alert'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        except Exception as e:
            logger.error(f"Error updating alert: {str(e)}")
            return Response(
                {'error': 'Internal server error'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def proctoring_status(request, exam_session_id):
    """
    Get proctoring status for an exam session.
    """
    exam_session = get_object_or_404(ExamSession, id=exam_session_id)
    
    # Check permissions
    if (request.user.role == 'candidate' and 
        exam_session.candidate != request.user):
        return Response(
            {'error': 'Permission denied'},
            status=status.HTTP_403_FORBIDDEN
        )
    
    try:
        proctoring_session = ProctoringSessionManager.get_session_by_exam_session(exam_session_id)
        
        if proctoring_session:
            data = {
                'proctoring_enabled': True,
                'session_id': proctoring_session.id,
                'status': proctoring_session.status,
                'incidents_count': proctoring_session.incidents_count,
                'connection_count': proctoring_session.connection_count,
                'monitoring_config': proctoring_session.monitoring_config,
                'websocket_url': f'/ws/proctoring/{exam_session_id}/'
            }
        else:
            data = {
                'proctoring_enabled': exam_session.exam.is_proctored,
                'session_id': None,
                'status': 'not_created',
                'incidents_count': 0,
                'connection_count': 0,
                'monitoring_config': {},
                'websocket_url': f'/ws/proctoring/{exam_session_id}/' if exam_session.exam.is_proctored else None
            }
        
        return Response(data)
    
    except Exception as e:
        logger.error(f"Error getting proctoring status: {str(e)}")
        return Response(
            {'error': 'Internal server error'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated, CanViewProctoring])
def admin_dashboard_data(request):
    """
    Get dashboard data for admin monitoring.
    """
    try:
        # Get active sessions
        active_sessions = ProctoringSessionManager.get_active_sessions()
        
        # Get pending alerts
        pending_alerts = AlertManager.get_pending_alerts()
        
        # Calculate statistics
        total_incidents = ProctoringIncident.objects.filter(
            proctoring_session__status='active'
        ).count()
        
        high_severity_incidents = ProctoringIncident.objects.filter(
            proctoring_session__status='active',
            severity__in=['high', 'critical']
        ).count()
        
        data = {
            'active_sessions_count': len(active_sessions),
            'pending_alerts_count': len(pending_alerts),
            'total_incidents_today': total_incidents,
            'high_severity_incidents': high_severity_incidents,
            'active_sessions': [
                {
                    'id': session.id,
                    'exam_session_id': session.exam_session.id,
                    'candidate_name': session.exam_session.candidate.get_full_name(),
                    'exam_title': session.exam_session.exam.title,
                    'incidents_count': session.incidents_count,
                    'duration': session.duration_seconds,
                    'connection_count': session.connection_count
                }
                for session in active_sessions[:10]  # Limit to 10 for dashboard
            ],
            'recent_alerts': [
                {
                    'id': alert.id,
                    'title': alert.title,
                    'alert_type': alert.alert_type,
                    'candidate_name': alert.proctoring_session.exam_session.candidate.get_full_name(),
                    'created_at': alert.created_at
                }
                for alert in pending_alerts[:5]  # Limit to 5 for dashboard
            ]
        }
        
        return Response(data)
    
    except Exception as e:
        logger.error(f"Error getting admin dashboard data: {str(e)}")
        return Response(
            {'error': 'Internal server error'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


class VideoProcessingView(APIView):
    """
    API view for video processing operations.
    """
    
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request):
        """Process video frame manually (for testing or backup processing)."""
        session_id = request.data.get('session_id')
        frame_data = request.data.get('frame_data')
        
        if not session_id or not frame_data:
            return Response(
                {'error': 'session_id and frame_data are required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            proctoring_session = get_object_or_404(ProctoringSession, id=session_id)
            
            # Check permissions
            if (request.user.role == 'candidate' and 
                proctoring_session.exam_session.candidate != request.user):
                return Response(
                    {'error': 'Permission denied'},
                    status=status.HTTP_403_FORBIDDEN
                )
            
            # Process frame
            from .video_processing import video_manager
            processor = video_manager.get_processor(proctoring_session)
            result = processor.process_frame(frame_data)
            
            return Response({
                'success': result['success'],
                'face_detection': result.get('face_detection'),
                'incidents': len(result.get('incidents', [])),
                'frame_processed': result.get('frame_processed', False)
            })
        
        except Exception as e:
            logger.error(f"Error processing video frame: {str(e)}")
            return Response(
                {'error': 'Video processing failed'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def video_recording_status(request, session_id):
    """
    Get video recording status for a proctoring session.
    """
    try:
        proctoring_session = get_object_or_404(ProctoringSession, id=session_id)
        
        # Check permissions
        if (request.user.role == 'candidate' and 
            proctoring_session.exam_session.candidate != request.user):
            return Response(
                {'error': 'Permission denied'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        from .video_processing import video_manager
        
        # Get processor if exists
        if session_id in video_manager.active_processors:
            processor = video_manager.active_processors[session_id]
            stats = processor.get_recording_stats()
        else:
            stats = {
                'frames_processed': 0,
                'recording_enabled': False,
                'video_path': proctoring_session.video_recording_path,
                'estimated_duration': 0
            }
        
        return Response({
            'session_id': session_id,
            'recording_status': stats,
            'video_path': proctoring_session.video_recording_path,
            'monitoring_config': proctoring_session.monitoring_config
        })
    
    except Exception as e:
        logger.error(f"Error getting video recording status: {str(e)}")
        return Response(
            {'error': 'Internal server error'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def save_incident_screenshot(request):
    """
    Save screenshot for incident documentation.
    """
    session_id = request.data.get('session_id')
    frame_data = request.data.get('frame_data')
    incident_type = request.data.get('incident_type', 'manual')
    
    if not session_id or not frame_data:
        return Response(
            {'error': 'session_id and frame_data are required'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    try:
        proctoring_session = get_object_or_404(ProctoringSession, id=session_id)
        
        # Check permissions (admin or session owner)
        if (request.user.role not in ['admin', 'examiner'] and 
            proctoring_session.exam_session.candidate != request.user):
            return Response(
                {'error': 'Permission denied'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        from .video_processing import video_manager
        processor = video_manager.get_processor(proctoring_session)
        screenshot_path = processor.save_screenshot(frame_data, incident_type)
        
        if screenshot_path:
            return Response({
                'success': True,
                'screenshot_path': screenshot_path,
                'message': 'Screenshot saved successfully'
            })
        else:
            return Response(
                {'error': 'Failed to save screenshot'},
                status=status.HTTP_400_BAD_REQUEST
            )
    
    except Exception as e:
        logger.error(f"Error saving screenshot: {str(e)}")
        return Response(
            {'error': 'Internal server error'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


class AudioProcessingView(APIView):
    """
    API view for audio processing operations.
    """
    
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request):
        """Process audio chunk manually (for testing or backup processing)."""
        session_id = request.data.get('session_id')
        audio_data = request.data.get('audio_data')
        
        if not session_id or not audio_data:
            return Response(
                {'error': 'session_id and audio_data are required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            proctoring_session = get_object_or_404(ProctoringSession, id=session_id)
            
            # Check permissions
            if (request.user.role == 'candidate' and 
                proctoring_session.exam_session.candidate != request.user):
                return Response(
                    {'error': 'Permission denied'},
                    status=status.HTTP_403_FORBIDDEN
                )
            
            # Process audio chunk
            from .audio_processing import audio_manager
            processor = audio_manager.get_processor(proctoring_session)
            result = processor.process_audio_chunk(audio_data)
            
            return Response({
                'success': result['success'],
                'audio_analysis': result.get('audio_analysis'),
                'incidents': len(result.get('incidents', [])),
                'chunk_processed': result.get('chunk_processed', False)
            })
        
        except Exception as e:
            logger.error(f"Error processing audio chunk: {str(e)}")
            return Response(
                {'error': 'Audio processing failed'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def audio_recording_status(request, session_id):
    """
    Get audio recording status for a proctoring session.
    """
    try:
        proctoring_session = get_object_or_404(ProctoringSession, id=session_id)
        
        # Check permissions
        if (request.user.role == 'candidate' and 
            proctoring_session.exam_session.candidate != request.user):
            return Response(
                {'error': 'Permission denied'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        from .audio_processing import audio_manager
        
        # Get processor if exists
        if session_id in audio_manager.active_processors:
            processor = audio_manager.active_processors[session_id]
            stats = processor.get_recording_stats()
        else:
            stats = {
                'chunks_processed': 0,
                'recording_enabled': False,
                'audio_path': proctoring_session.audio_recording_path,
                'estimated_duration': 0
            }
        
        return Response({
            'session_id': session_id,
            'recording_status': stats,
            'audio_path': proctoring_session.audio_recording_path,
            'audio_anomalies_count': proctoring_session.audio_anomalies_count,
            'monitoring_config': proctoring_session.monitoring_config
        })
    
    except Exception as e:
        logger.error(f"Error getting audio recording status: {str(e)}")
        return Response(
            {'error': 'Internal server error'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


class BrowserMonitoringView(APIView):
    """
    API view for browser monitoring operations.
    """
    
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request):
        """Process browser activity manually (for testing or backup processing)."""
        session_id = request.data.get('session_id')
        activity_data = request.data.get('activity_data')
        
        if not session_id or not activity_data:
            return Response(
                {'error': 'session_id and activity_data are required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            proctoring_session = get_object_or_404(ProctoringSession, id=session_id)
            
            # Check permissions
            if (request.user.role == 'candidate' and 
                proctoring_session.exam_session.candidate != request.user):
                return Response(
                    {'error': 'Permission denied'},
                    status=status.HTTP_403_FORBIDDEN
                )
            
            # Process browser activity
            from .browser_monitoring import browser_manager
            monitor = browser_manager.get_monitor(proctoring_session)
            result = monitor.process_browser_activity(activity_data)
            
            return Response({
                'success': result['success'],
                'browser_analysis': result.get('browser_analysis'),
                'incidents': len(result.get('incidents', [])),
                'activity_processed': result.get('activity_processed', False)
            })
        
        except Exception as e:
            logger.error(f"Error processing browser activity: {str(e)}")
            return Response(
                {'error': 'Browser activity processing failed'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def browser_monitoring_status(request, session_id):
    """
    Get browser monitoring status for a proctoring session.
    """
    try:
        proctoring_session = get_object_or_404(ProctoringSession, id=session_id)
        
        # Check permissions
        if (request.user.role == 'candidate' and 
            proctoring_session.exam_session.candidate != request.user):
            return Response(
                {'error': 'Permission denied'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        from .browser_monitoring import browser_manager
        
        # Get monitor if exists
        if session_id in browser_manager.active_monitors:
            monitor = browser_manager.active_monitors[session_id]
            stats = monitor.get_monitoring_stats()
        else:
            stats = {
                'activities_processed': 0,
                'monitoring_enabled': False,
                'activity_summary': {},
                'browser_violations_count': proctoring_session.browser_violations_count
            }
        
        return Response({
            'session_id': session_id,
            'monitoring_status': stats,
            'browser_violations_count': proctoring_session.browser_violations_count,
            'monitoring_config': proctoring_session.monitoring_config
        })
    
    except Exception as e:
        logger.error(f"Error getting browser monitoring status: {str(e)}")
        return Response(
            {'error': 'Internal server error'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


class ComprehensiveMonitoringView(APIView):
    """
    API view for comprehensive monitoring operations.
    """
    
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request, session_id):
        """Get comprehensive monitoring summary."""
        try:
            proctoring_session = get_object_or_404(ProctoringSession, id=session_id)
            
            # Check permissions
            if (request.user.role == 'candidate' and 
                proctoring_session.exam_session.candidate != request.user):
                return Response(
                    {'error': 'Permission denied'},
                    status=status.HTTP_403_FORBIDDEN
                )
            
            from .monitoring_integration import integration_manager
            monitor = integration_manager.get_comprehensive_monitor(proctoring_session)
            
            summary = monitor.get_monitoring_summary()
            health_check = monitor.perform_health_check()
            
            return Response({
                'session_id': session_id,
                'monitoring_summary': summary,
                'health_check': health_check,
                'timestamp': timezone.now().isoformat()
            })
        
        except Exception as e:
            logger.error(f"Error getting comprehensive monitoring summary: {str(e)}")
            return Response(
                {'error': 'Internal server error'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    def post(self, request, session_id):
        """Process multimodal data."""
        try:
            proctoring_session = get_object_or_404(ProctoringSession, id=session_id)
            
            # Check permissions
            if (request.user.role == 'candidate' and 
                proctoring_session.exam_session.candidate != request.user):
                return Response(
                    {'error': 'Permission denied'},
                    status=status.HTTP_403_FORBIDDEN
                )
            
            multimodal_data = request.data.get('data', {})
            
            from .monitoring_integration import integration_manager
            monitor = integration_manager.get_comprehensive_monitor(proctoring_session)
            
            result = monitor.process_multimodal_data(multimodal_data)
            
            return Response({
                'success': True,
                'processing_result': result,
                'timestamp': timezone.now().isoformat()
            })
        
        except Exception as e:
            logger.error(f"Error processing multimodal data: {str(e)}")
            return Response(
                {'error': 'Multimodal processing failed'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated, CanViewProctoring])
def monitoring_analytics(request):
    """
    Get monitoring analytics and statistics.
    """
    try:
        from .monitoring_integration import integration_manager
        
        # Get all active sessions summary
        active_sessions = integration_manager.get_all_active_sessions()
        
        # Calculate analytics
        total_sessions = len(active_sessions)
        total_incidents = sum(
            session.get('monitoring_summary', {}).get('recent_incidents_count', 0)
            for session in active_sessions
        )
        
        # Component health statistics
        component_health = {
            'video_active': 0,
            'audio_active': 0,
            'browser_active': 0,
            'all_active': 0
        }
        
        for session in active_sessions:
            components = session.get('monitoring_summary', {}).get('components', {})
            if components.get('video'):
                component_health['video_active'] += 1
            if components.get('audio'):
                component_health['audio_active'] += 1
            if components.get('browser'):
                component_health['browser_active'] += 1
            if len(components) == 3:
                component_health['all_active'] += 1
        
        # Recent incident types
        recent_incidents = ProctoringIncident.objects.filter(
            timestamp__gte=timezone.now() - timezone.timedelta(hours=24)
        ).values('incident_type').annotate(
            count=models.Count('id')
        ).order_by('-count')[:10]
        
        return Response({
            'total_active_sessions': total_sessions,
            'total_recent_incidents': total_incidents,
            'component_health': component_health,
            'active_sessions_summary': active_sessions,
            'recent_incident_types': list(recent_incidents),
            'timestamp': timezone.now().isoformat()
        })
    
    except Exception as e:
        logger.error(f"Error getting monitoring analytics: {str(e)}")
        return Response(
            {'error': 'Internal server error'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


class IncidentDetectionView(APIView):
    """
    API view for incident detection and analysis.
    """
    
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request):
        """Manually trigger incident detection analysis."""
        session_id = request.data.get('session_id')
        
        if not session_id:
            return Response(
                {'error': 'session_id is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            proctoring_session = get_object_or_404(ProctoringSession, id=session_id)
            
            # Check permissions
            if (request.user.role == 'candidate' and 
                proctoring_session.exam_session.candidate != request.user):
                return Response(
                    {'error': 'Permission denied'},
                    status=status.HTTP_403_FORBIDDEN
                )
            
            from .incident_processor import incident_processor
            
            # Get session summary and analysis
            summary = incident_processor.get_session_summary(proctoring_session)
            
            return Response({
                'session_summary': summary,
                'timestamp': timezone.now().isoformat()
            })
        
        except Exception as e:
            logger.error(f"Error in incident detection analysis: {str(e)}")
            return Response(
                {'error': 'Analysis failed'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def incident_patterns(request, session_id):
    """
    Get detected incident patterns for a session.
    """
    try:
        proctoring_session = get_object_or_404(ProctoringSession, id=session_id)
        
        # Check permissions
        if (request.user.role == 'candidate' and 
            proctoring_session.exam_session.candidate != request.user):
            return Response(
                {'error': 'Permission denied'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        from .incident_detection import incident_detection_engine
        
        # Get recent incidents
        recent_incidents = ProctoringIncident.objects.filter(
            proctoring_session=proctoring_session,
            timestamp__gte=timezone.now() - timezone.timedelta(minutes=10)
        ).order_by('-timestamp')
        
        incident_data = [
            {
                'type': incident.incident_type,
                'severity': incident.severity,
                'timestamp': incident.timestamp,
                'confidence': incident.confidence_score,
                'details': incident.details
            }
            for incident in recent_incidents
        ]
        
        # Analyze patterns
        patterns = incident_detection_engine.analyze_incident_patterns(incident_data, session_id)
        
        # Calculate risk assessment
        risk_assessment = incident_detection_engine.calculate_risk_score({
            'incidents': incident_data,
            'patterns': patterns,
            'duration_minutes': 10  # Last 10 minutes
        })
        
        return Response({
            'session_id': session_id,
            'patterns': patterns,
            'risk_assessment': risk_assessment,
            'recent_incidents_count': len(incident_data),
            'analysis_timestamp': timezone.now().isoformat()
        })
    
    except Exception as e:
        logger.error(f"Error getting incident patterns: {str(e)}")
        return Response(
            {'error': 'Internal server error'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def capture_manual_screenshot(request):
    """
    Manually capture screenshot for incident documentation.
    """
    session_id = request.data.get('session_id')
    frame_data = request.data.get('frame_data')
    incident_type = request.data.get('incident_type', 'manual_capture')
    description = request.data.get('description', 'Manual screenshot capture')
    
    if not session_id or not frame_data:
        return Response(
            {'error': 'session_id and frame_data are required'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    try:
        proctoring_session = get_object_or_404(ProctoringSession, id=session_id)
        
        # Check permissions (admin, examiner, or session owner)
        if (request.user.role not in ['admin', 'examiner'] and 
            proctoring_session.exam_session.candidate != request.user):
            return Response(
                {'error': 'Permission denied'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        from .incident_detection import screenshot_capture
        
        # Prepare incident data for screenshot
        incident_data = {
            'type': incident_type,
            'severity': 'medium',
            'description': description
        }
        
        # Capture screenshot
        screenshot_path = screenshot_capture.capture_incident_screenshot(
            frame_data, incident_data, session_id
        )
        
        if screenshot_path:
            # Optionally log as incident if requested
            if request.data.get('log_as_incident', False):
                from .incident_processor import incident_processor
                
                incident_processor.process_incident(
                    proctoring_session=proctoring_session,
                    incident_data=incident_data,
                    frame_data=frame_data
                )
            
            return Response({
                'success': True,
                'screenshot_path': screenshot_path,
                'message': 'Screenshot captured successfully'
            })
        else:
            return Response(
                {'error': 'Failed to capture screenshot'},
                status=status.HTTP_400_BAD_REQUEST
            )
    
    except Exception as e:
        logger.error(f"Error capturing manual screenshot: {str(e)}")
        return Response(
            {'error': 'Internal server error'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated, CanViewProctoring])
def real_time_alerts(request):
    """
    Get real-time alerts dashboard data.
    """
    try:
        # Get recent alerts
        time_filter = request.query_params.get('hours', '24')
        hours = int(time_filter)
        
        cutoff_time = timezone.now() - timezone.timedelta(hours=hours)
        
        alerts = ProctoringAlert.objects.filter(
            created_at__gte=cutoff_time
        ).select_related(
            'proctoring_session__exam_session__candidate',
            'proctoring_session__exam_session__exam'
        ).order_by('-created_at')
        
        # Group alerts by type and priority
        alert_summary = {}
        critical_alerts = []
        
        for alert in alerts:
            alert_type = alert.alert_type
            if alert_type not in alert_summary:
                alert_summary[alert_type] = {
                    'count': 0,
                    'pending': 0,
                    'acknowledged': 0,
                    'resolved': 0
                }
            
            alert_summary[alert_type]['count'] += 1
            alert_summary[alert_type][alert.status] += 1
            
            # Collect critical alerts
            if alert.metadata.get('priority') == 'immediate':
                critical_alerts.append({
                    'id': alert.id,
                    'title': alert.title,
                    'message': alert.message,
                    'session_id': alert.proctoring_session.id,
                    'candidate_name': alert.proctoring_session.exam_session.candidate.get_full_name(),
                    'exam_title': alert.proctoring_session.exam_session.exam.title,
                    'created_at': alert.created_at.isoformat(),
                    'status': alert.status
                })
        
        return Response({
            'alert_summary': alert_summary,
            'critical_alerts': critical_alerts,
            'total_alerts': len(alerts),
            'time_range_hours': hours,
            'timestamp': timezone.now().isoformat()
        })
    
    except Exception as e:
        logger.error(f"Error getting real-time alerts: {str(e)}")
        return Response(
            {'error': 'Internal server error'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


# Web-based proctoring dashboard views for examiners
from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.core.paginator import Paginator
from django.db.models import Q, Count
from django.core.files.storage import default_storage
import os


@login_required
def proctoring_dashboard(request):
    """
    Proctoring dashboard for examiners to view monitoring data.
    """
    if request.user.role not in ['examiner', 'admin']:
        return HttpResponse('Unauthorized', status=403)
    
    # Get filter parameters
    exam_id = request.GET.get('exam')
    incident_type = request.GET.get('incident_type')
    date_from = request.GET.get('date_from')
    date_to = request.GET.get('date_to')
    search = request.GET.get('search')
    
    # Base queryset for exams
    from exams.models import Exam
    if request.user.role == 'admin':
        exams = Exam.objects.all()
    else:
        exams = Exam.objects.filter(created_by=request.user)
    
    # Get proctoring sessions
    sessions = ProctoringSession.objects.filter(
        exam_session__exam__in=exams
    ).select_related(
        'exam_session__exam',
        'exam_session__candidate'
    ).prefetch_related('incidents')
    
    # If no proctoring sessions exist, check if there are exam sessions that need proctoring sessions
    if not sessions.exists():
        from exams.models import ExamSession
        exam_sessions_without_proctoring = ExamSession.objects.filter(
            exam__in=exams,
            exam__is_proctored=True
        ).exclude(
            proctoring_session__isnull=False
        )
        
        # Create proctoring sessions for exam sessions that don't have them
        for exam_session in exam_sessions_without_proctoring:
            ProctoringSession.objects.get_or_create(
                exam_session=exam_session,
                defaults={
                    'status': 'not_started' if exam_session.status == 'scheduled' else 'active',
                    'started_at': exam_session.start_time,
                    'monitoring_config': {}
                }
            )
        
        # Re-query sessions after creating them
        sessions = ProctoringSession.objects.filter(
            exam_session__exam__in=exams
        ).select_related(
            'exam_session__exam',
            'exam_session__candidate'
        ).prefetch_related('incidents')
    
    # Apply filters
    if exam_id:
        sessions = sessions.filter(exam_session__exam_id=exam_id)
    
    if date_from:
        sessions = sessions.filter(started_at__date__gte=date_from)
    
    if date_to:
        sessions = sessions.filter(started_at__date__lte=date_to)
    
    if search:
        sessions = sessions.filter(
            Q(exam_session__candidate__username__icontains=search) |
            Q(exam_session__candidate__email__icontains=search) |
            Q(exam_session__exam__title__icontains=search)
        )
    
    # Get incidents
    incidents = ProctoringIncident.objects.filter(
        proctoring_session__in=sessions
    ).select_related('proctoring_session__exam_session__candidate')
    
    if incident_type:
        incidents = incidents.filter(incident_type=incident_type)
    
    # Pagination
    sessions_paginator = Paginator(sessions.order_by('-created_at'), 20)
    sessions_page = request.GET.get('sessions_page', 1)
    sessions_obj = sessions_paginator.get_page(sessions_page)
    
    incidents_paginator = Paginator(incidents.order_by('-timestamp'), 50)
    incidents_page = request.GET.get('incidents_page', 1)
    incidents_obj = incidents_paginator.get_page(incidents_page)
    
    # Statistics
    stats = {
        'total_sessions': sessions.count(),
        'active_sessions': sessions.filter(status='active').count(),
        'total_incidents': incidents.count(),
        'high_risk_sessions': sessions.filter(
            incidents__severity='high'
        ).distinct().count(),
        'incident_types': incidents.values('incident_type').annotate(
            count=Count('id')
        ).order_by('-count')[:5]
    }
    
    # Debug information
    from exams.models import ExamSession
    debug_info = {
        'total_exams': exams.count(),
        'total_exam_sessions': ExamSession.objects.filter(exam__in=exams).count(),
        'proctored_exams': exams.filter(is_proctored=True).count(),
        'proctored_exam_sessions': ExamSession.objects.filter(exam__in=exams, exam__is_proctored=True).count(),
    }
    
    context = {
        'sessions': sessions_obj,
        'incidents': incidents_obj,
        'exams': exams,
        'stats': stats,
        'debug_info': debug_info,
        'filters': {
            'exam_id': exam_id,
            'incident_type': incident_type,
            'date_from': date_from,
            'date_to': date_to,
            'search': search,
        },
        'incident_types': ProctoringIncident.INCIDENT_TYPES,
    }
    
    return render(request, 'proctoring/dashboard.html', context)


@login_required
def session_detail(request, session_id):
    """
    Detailed view of a proctoring session with all monitoring data.
    """
    if request.user.role not in ['examiner', 'admin']:
        return HttpResponse('Unauthorized', status=403)
    
    session = get_object_or_404(
        ProctoringSession.objects.select_related(
            'exam_session__exam',
            'exam_session__candidate'
        ).prefetch_related('incidents', 'recordings'),
        id=session_id
    )
    
    # Check permissions
    if (request.user.role == 'examiner' and 
        session.exam_session.exam.created_by != request.user):
        return HttpResponse('Unauthorized', status=403)
    
    # Get timeline data
    incidents = session.incidents.all().order_by('timestamp')
    recordings = session.recordings.all().order_by('timestamp')
    
    # Ensure querysets are evaluated
    incidents_list = list(incidents)
    recordings_list = list(recordings)
    
    # Create timeline
    timeline = []
    
    for incident in incidents_list:
        timeline.append({
            'type': 'incident',
            'timestamp': incident.timestamp,
            'data': incident,
            'severity': incident.severity
        })
    
    for recording in recordings_list:
        timeline.append({
            'type': 'recording',
            'timestamp': recording.timestamp,
            'data': recording,
            'severity': 'info'
        })
    
    timeline.sort(key=lambda x: x['timestamp'])
    
    # Get recording statistics
    video_recordings = [r for r in recordings_list if r.recording_type == 'video']
    audio_recordings = [r for r in recordings_list if r.recording_type == 'audio']
    screenshots = [r for r in recordings_list if r.recording_type == 'screenshot']
    
    recording_stats = {
        'total_recordings': len(recordings_list),
        'video_count': len(video_recordings),
        'audio_count': len(audio_recordings),
        'screenshot_count': len(screenshots),
        'total_size_mb': sum(r.file_size_mb for r in recordings_list),
        'total_duration': sum(r.duration for r in recordings_list if r.duration),
    }
    
    context = {
        'session': session,
        'incidents': incidents_list,
        'recordings': recordings_list,
        'timeline': timeline,
        'incident_stats': {
            'total': len(incidents_list),
            'high': len([i for i in incidents_list if i.severity == 'high']),
            'medium': len([i for i in incidents_list if i.severity == 'medium']),
            'low': len([i for i in incidents_list if i.severity == 'low']),
        },
        'recording_stats': recording_stats,
    }
    
    return render(request, 'proctoring/session_detail.html', context)


@login_required
def export_session_data(request, session_id):
    """
    Export all session data as JSON.
    """
    if request.user.role not in ['examiner', 'admin']:
        return HttpResponse('Unauthorized', status=403)
    
    session = get_object_or_404(ProctoringSession, id=session_id)
    
    # Check permissions
    if (request.user.role == 'examiner' and 
        session.exam_session.exam.created_by != request.user):
        return HttpResponse('Unauthorized', status=403)
    
    # Compile all session data
    data = {
        'session_info': {
            'id': session.id,
            'exam': session.exam_session.exam.title,
            'candidate': session.exam_session.candidate.username,
            'started_at': session.started_at.isoformat() if session.started_at else None,
            'ended_at': session.ended_at.isoformat() if session.ended_at else None,
            'status': session.status,
            'monitoring_config': session.monitoring_config,
        },
        'incidents': [
            {
                'id': incident.id,
                'type': incident.incident_type,
                'severity': incident.severity,
                'timestamp': incident.timestamp.isoformat(),
                'description': incident.description,
                'details': incident.details,
            }
            for incident in session.incidents.all()
        ]
    }
    
    response = JsonResponse(data, json_dumps_params={'indent': 2})
    filename = f'proctoring_session_{session_id}_{timezone.now().strftime("%Y%m%d_%H%M%S")}.json'
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    
    return response


@login_required
def download_recording(request, recording_id):
    """
    Download a proctoring recording file.
    """
    if request.user.role not in ['examiner', 'admin']:
        return HttpResponse('Unauthorized', status=403)
    
    from .models import ProctoringRecording
    recording = get_object_or_404(ProctoringRecording, id=recording_id)
    
    # Check permissions
    if (request.user.role == 'examiner' and 
        recording.session.exam_session.exam.created_by != request.user):
        return HttpResponse('Unauthorized', status=403)
    
    if recording.file_path and default_storage.exists(recording.file_path):
        try:
            with default_storage.open(recording.file_path, 'rb') as f:
                response = HttpResponse(
                    f.read(),
                    content_type='application/octet-stream'
                )
                filename = os.path.basename(recording.file_path)
                response['Content-Disposition'] = f'attachment; filename="{filename}"'
                return response
        except Exception as e:
            return HttpResponse(f'Error downloading file: {str(e)}', status=500)
    
    return HttpResponse('File not found', status=404)


@login_required 
def stream_recording(request, recording_id):
    """
    Stream a video recording for online viewing.
    """
    if request.user.role not in ['examiner', 'admin']:
        return HttpResponse('Unauthorized', status=403)
    
    from .models import ProctoringRecording
    recording = get_object_or_404(ProctoringRecording, id=recording_id)
    
    # Check permissions
    if (request.user.role == 'examiner' and 
        recording.session.exam_session.exam.created_by != request.user):
        return HttpResponse('Unauthorized', status=403)
    
    if recording.file_path and default_storage.exists(recording.file_path):
        try:
            with default_storage.open(recording.file_path, 'rb') as f:
                response = HttpResponse(
                    f.read(),
                    content_type='video/webm' if recording.recording_type == 'video' else 'audio/webm'
                )
                response['Content-Length'] = recording.file_size
                return response
        except Exception as e:
            return HttpResponse(f'Error streaming file: {str(e)}', status=500)
    
    return HttpResponse('File not found', status=404)