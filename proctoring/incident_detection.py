"""
Incident detection and flagging system for proctoring.
"""

import logging
import os
import base64
import cv2
import numpy as np
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timedelta
from django.conf import settings
from django.utils import timezone
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from .models import ProctoringSession, ProctoringIncident, ProctoringAlert
from .services import IncidentManager, AlertManager

logger = logging.getLogger('proctoring')


class IncidentDetectionEngine:
    """
    Advanced incident detection engine with machine learning capabilities.
    """
    
    def __init__(self):
        """Initialize incident detection engine."""
        # Detection thresholds
        self.face_absence_threshold = 5  # seconds
        self.multiple_faces_threshold = 2
        self.audio_anomaly_threshold = 0.5
        self.browser_violation_threshold = 3
        
        # Severity scoring weights
        self.severity_weights = {
            'face_not_detected': 0.7,
            'multiple_faces': 0.9,
            'face_absence': 0.8,
            'audio_anomaly': 0.6,
            'tab_switch': 0.8,
            'window_blur': 0.5,
            'fullscreen_exit': 0.9,
            'keyboard_activity': 0.7,
            'mouse_activity': 0.4,
            'browser_navigation': 1.0,
            'developer_tools': 1.0,
            'copy_paste': 0.8,
            'screenshot_attempt': 1.0,
            'network_disconnection': 0.6
        }
        
        # Pattern detection
        self.pattern_window = 60  # seconds
        self.incident_buffer = []
        self.pattern_cache = {}
        
        # Alert thresholds
        self.critical_incident_types = {
            'browser_navigation', 'developer_tools', 'screenshot_attempt'
        }
        self.high_severity_threshold = 3  # incidents in pattern window
        self.critical_alert_threshold = 1  # critical incidents
    
    def analyze_incident_patterns(self, incidents: List[Dict[str, Any]], session_id: int) -> List[Dict[str, Any]]:
        """
        Analyze incident patterns and detect suspicious behavior.
        
        Args:
            incidents: List of recent incidents
            session_id: Proctoring session ID
            
        Returns:
            List of detected patterns and alerts
        """
        patterns = []
        current_time = timezone.now()
        
        # Filter incidents within pattern window
        recent_incidents = [
            incident for incident in incidents
            if (current_time - incident.get('timestamp', current_time)).total_seconds() <= self.pattern_window
        ]
        
        # Pattern 1: Coordinated cheating attempt
        coordinated_pattern = self._detect_coordinated_cheating(recent_incidents)
        if coordinated_pattern:
            patterns.append(coordinated_pattern)
        
        # Pattern 2: Technical manipulation
        tech_manipulation = self._detect_technical_manipulation(recent_incidents)
        if tech_manipulation:
            patterns.append(tech_manipulation)
        
        # Pattern 3: Distraction patterns
        distraction_pattern = self._detect_distraction_patterns(recent_incidents)
        if distraction_pattern:
            patterns.append(distraction_pattern)
        
        # Pattern 4: Escalating violations
        escalation_pattern = self._detect_escalating_violations(recent_incidents)
        if escalation_pattern:
            patterns.append(escalation_pattern)
        
        # Cache patterns for session
        self.pattern_cache[session_id] = {
            'patterns': patterns,
            'timestamp': current_time,
            'incident_count': len(recent_incidents)
        }
        
        return patterns
    
    def _detect_coordinated_cheating(self, incidents: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Detect coordinated cheating patterns."""
        # Look for face absence + browser activity + audio silence
        face_issues = [i for i in incidents if i.get('type') in ['face_not_detected', 'face_absence']]
        browser_violations = [i for i in incidents if i.get('type') in ['tab_switch', 'browser_navigation']]
        audio_issues = [i for i in incidents if i.get('type') == 'audio_anomaly']
        
        if len(face_issues) >= 1 and len(browser_violations) >= 1 and len(audio_issues) >= 1:
            return {
                'type': 'coordinated_cheating',
                'severity': 'critical',
                'confidence': 0.85,
                'description': 'Coordinated cheating pattern detected: face absence with browser activity',
                'evidence': {
                    'face_incidents': len(face_issues),
                    'browser_violations': len(browser_violations),
                    'audio_anomalies': len(audio_issues)
                },
                'recommended_action': 'immediate_intervention'
            }
        return None
    
    def _detect_technical_manipulation(self, incidents: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Detect technical manipulation attempts."""
        tech_incidents = [
            i for i in incidents 
            if i.get('type') in ['developer_tools', 'browser_navigation', 'screenshot_attempt']
        ]
        
        if len(tech_incidents) >= 1:
            return {
                'type': 'technical_manipulation',
                'severity': 'critical',
                'confidence': 0.95,
                'description': f'Technical manipulation detected: {len(tech_incidents)} technical violations',
                'evidence': {
                    'technical_incidents': len(tech_incidents),
                    'incident_types': [i.get('type') for i in tech_incidents]
                },
                'recommended_action': 'terminate_session'
            }
        return None
    
    def _detect_distraction_patterns(self, incidents: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Detect distraction and attention patterns."""
        attention_incidents = [
            i for i in incidents 
            if i.get('type') in ['window_blur', 'tab_switch', 'face_absence']
        ]
        
        if len(attention_incidents) >= 5:  # Multiple attention issues
            return {
                'type': 'attention_deficit',
                'severity': 'high',
                'confidence': 0.75,
                'description': f'Attention deficit pattern: {len(attention_incidents)} attention-related incidents',
                'evidence': {
                    'attention_incidents': len(attention_incidents),
                    'pattern_duration': self.pattern_window
                },
                'recommended_action': 'warning_notification'
            }
        return None
    
    def _detect_escalating_violations(self, incidents: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Detect escalating violation patterns."""
        # Sort incidents by timestamp
        sorted_incidents = sorted(incidents, key=lambda x: x.get('timestamp', timezone.now()))
        
        if len(sorted_incidents) < 3:
            return None
        
        # Check for increasing severity
        severity_scores = []
        for incident in sorted_incidents:
            incident_type = incident.get('type', '')
            weight = self.severity_weights.get(incident_type, 0.5)
            severity_scores.append(weight)
        
        # Check if severity is generally increasing
        if len(severity_scores) >= 3:
            recent_avg = sum(severity_scores[-3:]) / 3
            early_avg = sum(severity_scores[:3]) / 3
            
            if recent_avg > early_avg * 1.5:  # 50% increase in severity
                return {
                    'type': 'escalating_violations',
                    'severity': 'high',
                    'confidence': 0.8,
                    'description': 'Escalating violation pattern detected',
                    'evidence': {
                        'total_incidents': len(sorted_incidents),
                        'severity_increase': f'{((recent_avg / early_avg - 1) * 100):.1f}%',
                        'recent_severity': recent_avg,
                        'early_severity': early_avg
                    },
                    'recommended_action': 'increased_monitoring'
                }
        return None
    
    def calculate_risk_score(self, session_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Calculate comprehensive risk score for a proctoring session.
        
        Args:
            session_data: Session data including incidents and patterns
            
        Returns:
            Risk assessment with score and recommendations
        """
        incidents = session_data.get('incidents', [])
        patterns = session_data.get('patterns', [])
        session_duration = session_data.get('duration_minutes', 0)
        
        # Base risk calculation
        incident_score = 0
        for incident in incidents:
            incident_type = incident.get('type', '')
            weight = self.severity_weights.get(incident_type, 0.5)
            severity_multiplier = {
                'low': 1.0,
                'medium': 1.5,
                'high': 2.0,
                'critical': 3.0
            }.get(incident.get('severity', 'medium'), 1.5)
            
            incident_score += weight * severity_multiplier
        
        # Pattern score
        pattern_score = 0
        for pattern in patterns:
            pattern_weight = {
                'coordinated_cheating': 5.0,
                'technical_manipulation': 4.0,
                'attention_deficit': 2.0,
                'escalating_violations': 3.0
            }.get(pattern.get('type', ''), 1.0)
            
            pattern_score += pattern_weight * pattern.get('confidence', 0.5)
        
        # Time-based normalization
        time_factor = max(1.0, session_duration / 60.0)  # Normalize to hours
        normalized_score = (incident_score + pattern_score) / time_factor
        
        # Risk level determination
        if normalized_score >= 8.0:
            risk_level = 'critical'
            recommendation = 'terminate_session'
        elif normalized_score >= 5.0:
            risk_level = 'high'
            recommendation = 'immediate_intervention'
        elif normalized_score >= 3.0:
            risk_level = 'medium'
            recommendation = 'increased_monitoring'
        elif normalized_score >= 1.0:
            risk_level = 'low'
            recommendation = 'continue_monitoring'
        else:
            risk_level = 'minimal'
            recommendation = 'normal_monitoring'
        
        return {
            'risk_score': round(normalized_score, 2),
            'risk_level': risk_level,
            'recommendation': recommendation,
            'components': {
                'incident_score': round(incident_score, 2),
                'pattern_score': round(pattern_score, 2),
                'time_factor': round(time_factor, 2)
            },
            'incident_count': len(incidents),
            'pattern_count': len(patterns),
            'assessment_timestamp': timezone.now().isoformat()
        }
    
    def should_trigger_alert(self, incident_data: Dict[str, Any], session_context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Determine if an incident should trigger an alert.
        
        Args:
            incident_data: Incident information
            session_context: Session context and history
            
        Returns:
            Alert decision with details
        """
        incident_type = incident_data.get('type', '')
        severity = incident_data.get('severity', 'medium')
        
        # Immediate alert conditions
        if incident_type in self.critical_incident_types:
            return {
                'should_alert': True,
                'alert_type': 'critical_incident',
                'priority': 'immediate',
                'reason': f'Critical incident type: {incident_type}'
            }
        
        if severity == 'critical':
            return {
                'should_alert': True,
                'alert_type': 'critical_severity',
                'priority': 'immediate',
                'reason': 'Critical severity incident'
            }
        
        # Pattern-based alerts
        recent_incidents = session_context.get('recent_incidents', [])
        if len(recent_incidents) >= self.high_severity_threshold:
            return {
                'should_alert': True,
                'alert_type': 'incident_threshold',
                'priority': 'high',
                'reason': f'Incident threshold exceeded: {len(recent_incidents)} incidents'
            }
        
        # Risk-based alerts
        risk_assessment = session_context.get('risk_assessment', {})
        risk_level = risk_assessment.get('risk_level', 'minimal')
        
        if risk_level in ['high', 'critical']:
            return {
                'should_alert': True,
                'alert_type': 'high_risk_session',
                'priority': 'high',
                'reason': f'High risk session: {risk_level} risk level'
            }
        
        return {
            'should_alert': False,
            'reason': 'No alert conditions met'
        }


class ScreenshotCapture:
    """
    Screenshot capture system for incident documentation.
    """
    
    def __init__(self):
        """Initialize screenshot capture system."""
        self.screenshot_dir = 'proctoring_screenshots'
        self.max_screenshot_size = 2 * 1024 * 1024  # 2MB
        self.supported_formats = ['jpg', 'jpeg', 'png']
    
    def capture_incident_screenshot(
        self, 
        frame_data: str, 
        incident_data: Dict[str, Any], 
        session_id: int
    ) -> Optional[str]:
        """
        Capture and save screenshot for incident documentation.
        
        Args:
            frame_data: Base64 encoded frame data
            incident_data: Incident information
            session_id: Proctoring session ID
            
        Returns:
            Screenshot file path or None if failed
        """
        try:
            # Decode frame data
            if frame_data.startswith('data:image'):
                frame_data = frame_data.split(',')[1]
            
            img_data = base64.b64decode(frame_data)
            
            # Validate size
            if len(img_data) > self.max_screenshot_size:
                logger.warning(f"Screenshot too large: {len(img_data)} bytes")
                return None
            
            # Generate filename
            timestamp = timezone.now().strftime('%Y%m%d_%H%M%S_%f')
            incident_type = incident_data.get('type', 'unknown')
            severity = incident_data.get('severity', 'medium')
            filename = f"session_{session_id}_{incident_type}_{severity}_{timestamp}.jpg"
            
            # Save screenshot
            file_path = os.path.join(self.screenshot_dir, filename)
            saved_path = default_storage.save(file_path, ContentFile(img_data))
            
            logger.info(f"Screenshot captured for incident: {saved_path}")
            return saved_path
            
        except Exception as e:
            logger.error(f"Error capturing screenshot: {str(e)}")
            return None
    
    def capture_from_opencv_frame(
        self, 
        cv_frame: np.ndarray, 
        incident_data: Dict[str, Any], 
        session_id: int
    ) -> Optional[str]:
        """
        Capture screenshot from OpenCV frame.
        
        Args:
            cv_frame: OpenCV frame
            incident_data: Incident information
            session_id: Proctoring session ID
            
        Returns:
            Screenshot file path or None if failed
        """
        try:
            # Encode frame as JPEG
            encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), 85]
            success, img_encoded = cv2.imencode('.jpg', cv_frame, encode_param)
            
            if not success:
                logger.error("Failed to encode OpenCV frame")
                return None
            
            # Convert to bytes
            img_bytes = img_encoded.tobytes()
            
            # Generate filename
            timestamp = timezone.now().strftime('%Y%m%d_%H%M%S_%f')
            incident_type = incident_data.get('type', 'unknown')
            severity = incident_data.get('severity', 'medium')
            filename = f"session_{session_id}_{incident_type}_{severity}_{timestamp}.jpg"
            
            # Save screenshot
            file_path = os.path.join(self.screenshot_dir, filename)
            saved_path = default_storage.save(file_path, ContentFile(img_bytes))
            
            logger.info(f"OpenCV screenshot captured: {saved_path}")
            return saved_path
            
        except Exception as e:
            logger.error(f"Error capturing OpenCV screenshot: {str(e)}")
            return None
    
    def annotate_screenshot(
        self, 
        screenshot_path: str, 
        annotations: List[Dict[str, Any]]
    ) -> Optional[str]:
        """
        Add annotations to screenshot for better incident documentation.
        
        Args:
            screenshot_path: Path to screenshot file
            annotations: List of annotations to add
            
        Returns:
            Annotated screenshot path or None if failed
        """
        try:
            # Load image
            img_data = default_storage.open(screenshot_path).read()
            nparr = np.frombuffer(img_data, np.uint8)
            img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            
            if img is None:
                logger.error("Failed to load screenshot for annotation")
                return None
            
            # Add annotations
            for annotation in annotations:
                annotation_type = annotation.get('type', 'text')
                
                if annotation_type == 'text':
                    self._add_text_annotation(img, annotation)
                elif annotation_type == 'rectangle':
                    self._add_rectangle_annotation(img, annotation)
                elif annotation_type == 'circle':
                    self._add_circle_annotation(img, annotation)
            
            # Save annotated image
            annotated_filename = screenshot_path.replace('.jpg', '_annotated.jpg')
            encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), 90]
            success, img_encoded = cv2.imencode('.jpg', img, encode_param)
            
            if success:
                annotated_path = default_storage.save(
                    annotated_filename, 
                    ContentFile(img_encoded.tobytes())
                )
                logger.info(f"Annotated screenshot saved: {annotated_path}")
                return annotated_path
            
        except Exception as e:
            logger.error(f"Error annotating screenshot: {str(e)}")
        
        return None
    
    def _add_text_annotation(self, img: np.ndarray, annotation: Dict[str, Any]):
        """Add text annotation to image."""
        text = annotation.get('text', '')
        position = annotation.get('position', (10, 30))
        color = annotation.get('color', (0, 0, 255))  # Red
        font_scale = annotation.get('font_scale', 0.7)
        thickness = annotation.get('thickness', 2)
        
        cv2.putText(
            img, text, position, 
            cv2.FONT_HERSHEY_SIMPLEX, font_scale, color, thickness
        )
    
    def _add_rectangle_annotation(self, img: np.ndarray, annotation: Dict[str, Any]):
        """Add rectangle annotation to image."""
        start_point = annotation.get('start_point', (0, 0))
        end_point = annotation.get('end_point', (100, 100))
        color = annotation.get('color', (0, 255, 0))  # Green
        thickness = annotation.get('thickness', 2)
        
        cv2.rectangle(img, start_point, end_point, color, thickness)
    
    def _add_circle_annotation(self, img: np.ndarray, annotation: Dict[str, Any]):
        """Add circle annotation to image."""
        center = annotation.get('center', (50, 50))
        radius = annotation.get('radius', 25)
        color = annotation.get('color', (255, 0, 0))  # Blue
        thickness = annotation.get('thickness', 2)
        
        cv2.circle(img, center, radius, color, thickness)


class RealTimeAlertSystem:
    """
    Real-time alert system for administrators.
    """
    
    def __init__(self):
        """Initialize real-time alert system."""
        self.alert_channels = {
            'websocket': True,
            'email': False,  # Can be enabled based on configuration
            'sms': False     # Can be enabled based on configuration
        }
        
        self.alert_priorities = {
            'immediate': 0,
            'high': 1,
            'medium': 2,
            'low': 3
        }
    
    def send_real_time_alert(
        self, 
        alert_data: Dict[str, Any], 
        session_data: Dict[str, Any]
    ) -> bool:
        """
        Send real-time alert to administrators.
        
        Args:
            alert_data: Alert information
            session_data: Session context
            
        Returns:
            True if alert sent successfully, False otherwise
        """
        try:
            # Create alert record
            alert = self._create_alert_record(alert_data, session_data)
            
            # Send WebSocket notification
            if self.alert_channels['websocket']:
                self._send_websocket_alert(alert, session_data)
            
            # Send email notification (if enabled)
            if self.alert_channels['email']:
                self._send_email_alert(alert, session_data)
            
            # Send SMS notification (if enabled)
            if self.alert_channels['sms']:
                self._send_sms_alert(alert, session_data)
            
            logger.info(f"Real-time alert sent: {alert.title}")
            return True
            
        except Exception as e:
            logger.error(f"Error sending real-time alert: {str(e)}")
            return False
    
    def _create_alert_record(
        self, 
        alert_data: Dict[str, Any], 
        session_data: Dict[str, Any]
    ) -> ProctoringAlert:
        """Create alert record in database."""
        proctoring_session = session_data.get('proctoring_session')
        
        alert = AlertManager.create_alert(
            proctoring_session=proctoring_session,
            alert_type=alert_data.get('alert_type', 'incident'),
            title=alert_data.get('title', 'Proctoring Alert'),
            message=alert_data.get('message', 'Alert triggered'),
            metadata=alert_data.get('metadata', {})
        )
        
        return alert
    
    def _send_websocket_alert(self, alert: ProctoringAlert, session_data: Dict[str, Any]):
        """Send WebSocket alert to admin monitoring."""
        try:
            from channels.layers import get_channel_layer
            from asgiref.sync import async_to_sync
            
            channel_layer = get_channel_layer()
            if channel_layer:
                async_to_sync(channel_layer.group_send)(
                    'admin_proctoring_monitor',
                    {
                        'type': 'real_time_alert',
                        'alert_data': {
                            'alert_id': alert.id,
                            'alert_type': alert.alert_type,
                            'title': alert.title,
                            'message': alert.message,
                            'priority': session_data.get('priority', 'medium'),
                            'session_id': alert.proctoring_session.id,
                            'exam_session_id': alert.proctoring_session.exam_session.id,
                            'candidate_name': alert.proctoring_session.exam_session.candidate.get_full_name(),
                            'exam_title': alert.proctoring_session.exam_session.exam.title,
                            'timestamp': alert.created_at.isoformat()
                        }
                    }
                )
        except Exception as e:
            logger.error(f"Error sending WebSocket alert: {str(e)}")
    
    def _send_email_alert(self, alert: ProctoringAlert, session_data: Dict[str, Any]):
        """Send email alert (placeholder for email integration)."""
        # This would integrate with Django's email system
        # Implementation depends on email service configuration
        logger.info(f"Email alert would be sent: {alert.title}")
    
    def _send_sms_alert(self, alert: ProctoringAlert, session_data: Dict[str, Any]):
        """Send SMS alert (placeholder for SMS integration)."""
        # This would integrate with SMS service like Twilio
        # Implementation depends on SMS service configuration
        logger.info(f"SMS alert would be sent: {alert.title}")


# Global instances
incident_detection_engine = IncidentDetectionEngine()
screenshot_capture = ScreenshotCapture()
alert_system = RealTimeAlertSystem()