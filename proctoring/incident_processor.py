"""
Incident processor for automated detection and handling.
"""

import logging
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from django.utils import timezone
from django.db import transaction
from .models import ProctoringSession, ProctoringIncident, ProctoringAlert
from .services import IncidentManager, AlertManager
from .incident_detection import (
    incident_detection_engine, 
    screenshot_capture, 
    alert_system
)

logger = logging.getLogger('proctoring')


class IncidentProcessor:
    """
    Main incident processor that coordinates detection, logging, and alerting.
    """
    
    def __init__(self):
        """Initialize incident processor."""
        self.detection_engine = incident_detection_engine
        self.screenshot_system = screenshot_capture
        self.alert_system = alert_system
        
        # Processing configuration
        self.auto_screenshot_types = {
            'face_not_detected', 'multiple_faces', 'browser_navigation',
            'developer_tools', 'screenshot_attempt'
        }
        
        self.immediate_alert_types = {
            'browser_navigation', 'developer_tools', 'screenshot_attempt',
            'coordinated_cheating', 'technical_manipulation'
        }
        
        # Session state tracking
        self.session_states = {}
    
    def process_incident(
        self, 
        proctoring_session: ProctoringSession,
        incident_data: Dict[str, Any],
        frame_data: Optional[str] = None,
        cv_frame: Optional[Any] = None
    ) -> Dict[str, Any]:
        """
        Process a detected incident through the complete workflow.
        
        Args:
            proctoring_session: ProctoringSession instance
            incident_data: Incident information
            frame_data: Optional base64 frame data for screenshot
            cv_frame: Optional OpenCV frame for screenshot
            
        Returns:
            Processing results
        """
        result = {
            'success': False,
            'incident_logged': False,
            'screenshot_captured': False,
            'alert_sent': False,
            'patterns_detected': [],
            'risk_assessment': {},
            'recommended_actions': []
        }
        
        try:
            with transaction.atomic():
                # 1. Log the incident
                incident = self._log_incident(proctoring_session, incident_data)
                if incident:
                    result['incident_logged'] = True
                    result['incident_id'] = incident.id
                
                # 2. Capture screenshot if needed
                screenshot_path = self._capture_screenshot_if_needed(
                    incident_data, proctoring_session.id, frame_data, cv_frame
                )
                if screenshot_path:
                    result['screenshot_captured'] = True
                    result['screenshot_path'] = screenshot_path
                    
                    # Update incident with screenshot path
                    if incident:
                        incident.screenshot_path = screenshot_path
                        incident.save()
                
                # 3. Get session context and analyze patterns
                session_context = self._get_session_context(proctoring_session)
                patterns = self.detection_engine.analyze_incident_patterns(
                    session_context['recent_incidents'], 
                    proctoring_session.id
                )
                result['patterns_detected'] = patterns
                
                # 4. Calculate risk assessment
                risk_assessment = self.detection_engine.calculate_risk_score({
                    'incidents': session_context['all_incidents'],
                    'patterns': patterns,
                    'duration_minutes': session_context['duration_minutes']
                })
                result['risk_assessment'] = risk_assessment
                
                # 5. Determine if alert should be sent
                alert_decision = self.detection_engine.should_trigger_alert(
                    incident_data, session_context
                )
                
                if alert_decision.get('should_alert', False):
                    alert_sent = self._send_alert(
                        proctoring_session, incident_data, alert_decision, 
                        patterns, risk_assessment
                    )
                    result['alert_sent'] = alert_sent
                
                # 6. Generate recommended actions
                recommended_actions = self._generate_recommendations(
                    incident_data, patterns, risk_assessment, session_context
                )
                result['recommended_actions'] = recommended_actions
                
                # 7. Update session state
                self._update_session_state(proctoring_session, result)
                
                result['success'] = True
                
        except Exception as e:
            logger.error(f"Error processing incident: {str(e)}")
            result['error'] = str(e)
        
        return result
    
    def _log_incident(
        self, 
        proctoring_session: ProctoringSession, 
        incident_data: Dict[str, Any]
    ) -> Optional[ProctoringIncident]:
        """Log incident to database."""
        try:
            incident = IncidentManager.log_incident(
                proctoring_session=proctoring_session,
                incident_type=incident_data.get('type', 'unknown'),
                severity=incident_data.get('severity', 'medium'),
                description=incident_data.get('description', 'Incident detected'),
                details=incident_data.get('details', {}),
                confidence_score=incident_data.get('confidence', 0.5)
            )
            return incident
        except Exception as e:
            logger.error(f"Error logging incident: {str(e)}")
            return None
    
    def _capture_screenshot_if_needed(
        self, 
        incident_data: Dict[str, Any], 
        session_id: int,
        frame_data: Optional[str] = None,
        cv_frame: Optional[Any] = None
    ) -> Optional[str]:
        """Capture screenshot if incident type requires it."""
        incident_type = incident_data.get('type', '')
        
        if incident_type not in self.auto_screenshot_types:
            return None
        
        try:
            if cv_frame is not None:
                return self.screenshot_system.capture_from_opencv_frame(
                    cv_frame, incident_data, session_id
                )
            elif frame_data:
                return self.screenshot_system.capture_incident_screenshot(
                    frame_data, incident_data, session_id
                )
        except Exception as e:
            logger.error(f"Error capturing screenshot: {str(e)}")
        
        return None
    
    def _get_session_context(self, proctoring_session: ProctoringSession) -> Dict[str, Any]:
        """Get comprehensive session context for analysis."""
        current_time = timezone.now()
        
        # Get all incidents for this session
        all_incidents = list(ProctoringIncident.objects.filter(
            proctoring_session=proctoring_session
        ).order_by('-timestamp'))
        
        # Get recent incidents (last 5 minutes)
        recent_cutoff = current_time - timedelta(minutes=5)
        recent_incidents = [
            {
                'type': incident.incident_type,
                'severity': incident.severity,
                'timestamp': incident.timestamp,
                'confidence': incident.confidence_score,
                'details': incident.details
            }
            for incident in all_incidents
            if incident.timestamp >= recent_cutoff
        ]
        
        # Calculate session duration
        duration_minutes = 0
        if proctoring_session.started_at:
            duration = current_time - proctoring_session.started_at
            duration_minutes = duration.total_seconds() / 60
        
        return {
            'all_incidents': [
                {
                    'type': incident.incident_type,
                    'severity': incident.severity,
                    'timestamp': incident.timestamp,
                    'confidence': incident.confidence_score,
                    'details': incident.details
                }
                for incident in all_incidents
            ],
            'recent_incidents': recent_incidents,
            'duration_minutes': duration_minutes,
            'total_incident_count': len(all_incidents),
            'recent_incident_count': len(recent_incidents),
            'session_status': proctoring_session.status,
            'connection_count': proctoring_session.connection_count
        }
    
    def _send_alert(
        self, 
        proctoring_session: ProctoringSession,
        incident_data: Dict[str, Any],
        alert_decision: Dict[str, Any],
        patterns: List[Dict[str, Any]],
        risk_assessment: Dict[str, Any]
    ) -> bool:
        """Send alert based on decision."""
        try:
            alert_data = {
                'alert_type': alert_decision.get('alert_type', 'incident'),
                'title': self._generate_alert_title(incident_data, alert_decision),
                'message': self._generate_alert_message(
                    incident_data, alert_decision, patterns, risk_assessment
                ),
                'metadata': {
                    'incident_type': incident_data.get('type'),
                    'severity': incident_data.get('severity'),
                    'patterns': patterns,
                    'risk_score': risk_assessment.get('risk_score'),
                    'risk_level': risk_assessment.get('risk_level'),
                    'priority': alert_decision.get('priority', 'medium')
                }
            }
            
            session_data = {
                'proctoring_session': proctoring_session,
                'priority': alert_decision.get('priority', 'medium')
            }
            
            return self.alert_system.send_real_time_alert(alert_data, session_data)
            
        except Exception as e:
            logger.error(f"Error sending alert: {str(e)}")
            return False
    
    def _generate_alert_title(
        self, 
        incident_data: Dict[str, Any], 
        alert_decision: Dict[str, Any]
    ) -> str:
        """Generate appropriate alert title."""
        incident_type = incident_data.get('type', 'unknown')
        severity = incident_data.get('severity', 'medium')
        alert_type = alert_decision.get('alert_type', 'incident')
        
        title_templates = {
            'critical_incident': f'CRITICAL: {incident_type.replace("_", " ").title()} Detected',
            'critical_severity': f'CRITICAL INCIDENT: {incident_type.replace("_", " ").title()}',
            'incident_threshold': 'ALERT: Multiple Incidents Detected',
            'high_risk_session': 'HIGH RISK: Session Requires Attention',
            'coordinated_cheating': 'CRITICAL: Coordinated Cheating Detected',
            'technical_manipulation': 'CRITICAL: Technical Manipulation Attempt'
        }
        
        return title_templates.get(
            alert_type, 
            f'{severity.upper()}: {incident_type.replace("_", " ").title()}'
        )
    
    def _generate_alert_message(
        self, 
        incident_data: Dict[str, Any],
        alert_decision: Dict[str, Any],
        patterns: List[Dict[str, Any]],
        risk_assessment: Dict[str, Any]
    ) -> str:
        """Generate detailed alert message."""
        incident_type = incident_data.get('type', 'unknown')
        description = incident_data.get('description', 'Incident detected')
        risk_level = risk_assessment.get('risk_level', 'unknown')
        risk_score = risk_assessment.get('risk_score', 0)
        
        message_parts = [
            f"Incident: {description}",
            f"Risk Level: {risk_level.upper()} (Score: {risk_score})"
        ]
        
        if patterns:
            pattern_descriptions = [p.get('description', '') for p in patterns]
            message_parts.append(f"Patterns: {'; '.join(pattern_descriptions)}")
        
        recommendation = risk_assessment.get('recommendation', 'continue_monitoring')
        message_parts.append(f"Recommended Action: {recommendation.replace('_', ' ').title()}")
        
        return " | ".join(message_parts)
    
    def _generate_recommendations(
        self, 
        incident_data: Dict[str, Any],
        patterns: List[Dict[str, Any]],
        risk_assessment: Dict[str, Any],
        session_context: Dict[str, Any]
    ) -> List[str]:
        """Generate actionable recommendations."""
        recommendations = []
        
        risk_level = risk_assessment.get('risk_level', 'minimal')
        incident_type = incident_data.get('type', '')
        
        # Risk-based recommendations
        if risk_level == 'critical':
            recommendations.append('Consider terminating the exam session immediately')
            recommendations.append('Review all recorded evidence')
            recommendations.append('Flag candidate for manual review')
        elif risk_level == 'high':
            recommendations.append('Increase monitoring intensity')
            recommendations.append('Send warning to candidate')
            recommendations.append('Prepare for potential intervention')
        elif risk_level == 'medium':
            recommendations.append('Continue enhanced monitoring')
            recommendations.append('Document all activities')
        
        # Incident-specific recommendations
        if incident_type in ['browser_navigation', 'developer_tools']:
            recommendations.append('Block browser developer tools if possible')
            recommendations.append('Restrict browser navigation')
        elif incident_type in ['face_not_detected', 'multiple_faces']:
            recommendations.append('Request candidate to adjust camera position')
            recommendations.append('Verify identity if multiple faces detected')
        elif incident_type in ['tab_switch', 'window_blur']:
            recommendations.append('Remind candidate to stay focused on exam')
            recommendations.append('Monitor for additional attention issues')
        
        # Pattern-based recommendations
        for pattern in patterns:
            pattern_type = pattern.get('type', '')
            if pattern_type == 'coordinated_cheating':
                recommendations.append('Investigate potential external assistance')
                recommendations.append('Cross-reference with other suspicious sessions')
            elif pattern_type == 'technical_manipulation':
                recommendations.append('Implement additional technical restrictions')
                recommendations.append('Consider switching to secure browser mode')
        
        return list(set(recommendations))  # Remove duplicates
    
    def _update_session_state(self, proctoring_session: ProctoringSession, result: Dict[str, Any]):
        """Update session state tracking."""
        session_id = proctoring_session.id
        
        if session_id not in self.session_states:
            self.session_states[session_id] = {
                'last_incident_time': timezone.now(),
                'incident_count': 0,
                'alert_count': 0,
                'risk_level': 'minimal',
                'patterns_detected': []
            }
        
        state = self.session_states[session_id]
        state['last_incident_time'] = timezone.now()
        
        if result.get('incident_logged'):
            state['incident_count'] += 1
        
        if result.get('alert_sent'):
            state['alert_count'] += 1
        
        if result.get('risk_assessment'):
            state['risk_level'] = result['risk_assessment'].get('risk_level', 'minimal')
        
        if result.get('patterns_detected'):
            state['patterns_detected'].extend(result['patterns_detected'])
    
    def get_session_summary(self, proctoring_session: ProctoringSession) -> Dict[str, Any]:
        """Get comprehensive session summary."""
        session_context = self._get_session_context(proctoring_session)
        
        # Calculate final risk assessment
        risk_assessment = self.detection_engine.calculate_risk_score({
            'incidents': session_context['all_incidents'],
            'patterns': [],
            'duration_minutes': session_context['duration_minutes']
        })
        
        # Get session state
        session_state = self.session_states.get(proctoring_session.id, {})
        
        return {
            'session_id': proctoring_session.id,
            'total_incidents': session_context['total_incident_count'],
            'recent_incidents': session_context['recent_incident_count'],
            'duration_minutes': session_context['duration_minutes'],
            'final_risk_assessment': risk_assessment,
            'alerts_sent': session_state.get('alert_count', 0),
            'patterns_detected': session_state.get('patterns_detected', []),
            'session_status': proctoring_session.status,
            'summary_timestamp': timezone.now().isoformat()
        }
    
    def cleanup_session_state(self, session_id: int):
        """Cleanup session state when session ends."""
        if session_id in self.session_states:
            del self.session_states[session_id]


# Global incident processor instance
incident_processor = IncidentProcessor()