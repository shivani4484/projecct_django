"""
Integration module for comprehensive proctoring monitoring.
Combines video, audio, and browser monitoring for complete session oversight.
"""

import logging
from typing import Dict, List, Optional, Any
from django.utils import timezone
from .models import ProctoringSession
from .video_processing import video_manager
from .audio_processing import audio_manager
from .browser_monitoring import browser_manager
from .services import IncidentManager, AlertManager

logger = logging.getLogger('proctoring')


class ComprehensiveMonitor:
    """
    Comprehensive monitoring class that integrates all proctoring components.
    """
    
    def __init__(self, proctoring_session: ProctoringSession):
        """
        Initialize comprehensive monitor for a proctoring session.
        
        Args:
            proctoring_session: ProctoringSession instance
        """
        self.proctoring_session = proctoring_session
        self.config = proctoring_session.monitoring_config
        
        # Initialize component processors
        self.video_processor = None
        self.audio_processor = None
        self.browser_monitor = None
        
        # Monitoring state
        self.monitoring_active = False
        self.start_time = None
        self.last_health_check = None
        
        # Incident correlation
        self.recent_incidents = []
        self.incident_patterns = {}
        self.correlation_window = 30  # seconds
        
        self._initialize_components()
    
    def _initialize_components(self):
        """Initialize monitoring components based on configuration."""
        try:
            # Initialize video processing if enabled
            if self.config.get('face_detection_enabled', True):
                self.video_processor = video_manager.get_processor(self.proctoring_session)
                logger.info(f"Video processing initialized for session {self.proctoring_session.id}")
            
            # Initialize audio processing if enabled
            if self.config.get('audio_monitoring_enabled', True):
                self.audio_processor = audio_manager.get_processor(self.proctoring_session)
                logger.info(f"Audio processing initialized for session {self.proctoring_session.id}")
            
            # Initialize browser monitoring if enabled
            if self.config.get('browser_monitoring_enabled', True):
                self.browser_monitor = browser_manager.get_monitor(self.proctoring_session)
                logger.info(f"Browser monitoring initialized for session {self.proctoring_session.id}")
                
        except Exception as e:
            logger.error(f"Error initializing monitoring components: {str(e)}")
    
    def start_monitoring(self) -> bool:
        """
        Start comprehensive monitoring.
        
        Returns:
            True if monitoring started successfully, False otherwise
        """
        try:
            self.monitoring_active = True
            self.start_time = timezone.now()
            self.last_health_check = self.start_time
            
            logger.info(f"Comprehensive monitoring started for session {self.proctoring_session.id}")
            return True
            
        except Exception as e:
            logger.error(f"Error starting monitoring: {str(e)}")
            return False
    
    def stop_monitoring(self) -> bool:
        """
        Stop comprehensive monitoring and cleanup resources.
        
        Returns:
            True if monitoring stopped successfully, False otherwise
        """
        try:
            self.monitoring_active = False
            
            # Cleanup components
            if self.video_processor:
                video_manager.remove_processor(self.proctoring_session.id)
            
            if self.audio_processor:
                audio_manager.remove_processor(self.proctoring_session.id)
            
            if self.browser_monitor:
                browser_manager.remove_monitor(self.proctoring_session.id)
            
            logger.info(f"Comprehensive monitoring stopped for session {self.proctoring_session.id}")
            return True
            
        except Exception as e:
            logger.error(f"Error stopping monitoring: {str(e)}")
            return False
    
    def process_multimodal_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process data from multiple monitoring sources simultaneously.
        
        Args:
            data: Dictionary containing video, audio, and browser data
            
        Returns:
            Comprehensive processing results
        """
        results = {
            'timestamp': timezone.now().isoformat(),
            'video_result': None,
            'audio_result': None,
            'browser_result': None,
            'correlated_incidents': [],
            'overall_status': 'normal',
            'confidence_score': 0.0
        }
        
        if not self.monitoring_active:
            results['error'] = 'Monitoring not active'
            return results
        
        try:
            # Process video data
            if data.get('video_frame') and self.video_processor:
                results['video_result'] = self.video_processor.process_frame(
                    data['video_frame'], 
                    data.get('timestamp')
                )
            
            # Process audio data
            if data.get('audio_chunk') and self.audio_processor:
                results['audio_result'] = self.audio_processor.process_audio_chunk(
                    data['audio_chunk'], 
                    data.get('timestamp')
                )
            
            # Process browser activity
            if data.get('browser_activity') and self.browser_monitor:
                results['browser_result'] = self.browser_monitor.process_browser_activity(
                    data['browser_activity'], 
                    data.get('timestamp')
                )
            
            # Correlate incidents across modalities
            correlated_incidents = self._correlate_incidents(results)
            results['correlated_incidents'] = correlated_incidents
            
            # Calculate overall status and confidence
            overall_status, confidence = self._calculate_overall_assessment(results)
            results['overall_status'] = overall_status
            results['confidence_score'] = confidence
            
            # Update health check
            self.last_health_check = timezone.now()
            
        except Exception as e:
            logger.error(f"Error in multimodal processing: {str(e)}")
            results['error'] = str(e)
        
        return results
    
    def _correlate_incidents(self, processing_results: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Correlate incidents across different monitoring modalities.
        
        Args:
            processing_results: Results from all processing components
            
        Returns:
            List of correlated incidents
        """
        correlated_incidents = []
        current_time = timezone.now()
        
        # Collect all incidents from current processing
        all_incidents = []
        
        if processing_results.get('video_result', {}).get('incidents'):
            for incident in processing_results['video_result']['incidents']:
                incident['modality'] = 'video'
                incident['timestamp'] = current_time
                all_incidents.append(incident)
        
        if processing_results.get('audio_result', {}).get('incidents'):
            for incident in processing_results['audio_result']['incidents']:
                incident['modality'] = 'audio'
                incident['timestamp'] = current_time
                all_incidents.append(incident)
        
        if processing_results.get('browser_result', {}).get('incidents'):
            for incident in processing_results['browser_result']['incidents']:
                incident['modality'] = 'browser'
                incident['timestamp'] = current_time
                all_incidents.append(incident)
        
        # Add to recent incidents buffer
        self.recent_incidents.extend(all_incidents)
        
        # Remove old incidents outside correlation window
        cutoff_time = current_time - timezone.timedelta(seconds=self.correlation_window)
        self.recent_incidents = [
            incident for incident in self.recent_incidents
            if incident['timestamp'] >= cutoff_time
        ]
        
        # Look for correlation patterns
        correlated_incidents.extend(self._detect_suspicious_patterns())
        correlated_incidents.extend(self._detect_coordinated_cheating())
        correlated_incidents.extend(self._detect_technical_issues())
        
        return correlated_incidents
    
    def _detect_suspicious_patterns(self) -> List[Dict[str, Any]]:
        """Detect suspicious patterns across modalities."""
        patterns = []
        
        # Pattern 1: Face absence + browser activity + audio silence
        face_absent = any(
            incident['type'] == 'face_not_detected' and incident['modality'] == 'video'
            for incident in self.recent_incidents
        )
        browser_active = any(
            incident['modality'] == 'browser' and incident['severity'] in ['medium', 'high']
            for incident in self.recent_incidents
        )
        audio_silent = any(
            incident['type'] == 'audio_anomaly' and 'silence' in incident['description'].lower()
            for incident in self.recent_incidents
        )
        
        if face_absent and browser_active and audio_silent:
            patterns.append({
                'type': 'coordinated_absence',
                'severity': 'critical',
                'description': 'Coordinated suspicious behavior: face absence, browser activity, and audio silence',
                'confidence': 0.95,
                'details': {
                    'pattern': 'absence_with_activity',
                    'modalities': ['video', 'browser', 'audio'],
                    'correlation_strength': 'high'
                }
            })
        
        # Pattern 2: Multiple faces + background noise + tab switching
        multiple_faces = any(
            incident['type'] == 'multiple_faces' and incident['modality'] == 'video'
            for incident in self.recent_incidents
        )
        background_noise = any(
            incident['type'] == 'audio_anomaly' and 'noise' in incident['description'].lower()
            for incident in self.recent_incidents
        )
        tab_switching = any(
            incident['type'] == 'tab_switch' and incident['modality'] == 'browser'
            for incident in self.recent_incidents
        )
        
        if multiple_faces and background_noise and tab_switching:
            patterns.append({
                'type': 'collaboration_pattern',
                'severity': 'critical',
                'description': 'Potential collaboration: multiple faces, background noise, and tab switching',
                'confidence': 0.90,
                'details': {
                    'pattern': 'collaboration_indicators',
                    'modalities': ['video', 'audio', 'browser'],
                    'correlation_strength': 'high'
                }
            })
        
        return patterns
    
    def _detect_coordinated_cheating(self) -> List[Dict[str, Any]]:
        """Detect coordinated cheating attempts."""
        cheating_patterns = []
        
        # Look for copy-paste activity combined with face absence
        copy_paste = any(
            incident['type'] == 'copy_paste' and incident['modality'] == 'browser'
            for incident in self.recent_incidents
        )
        face_issues = any(
            incident['modality'] == 'video' and incident['type'] in ['face_not_detected', 'multiple_faces']
            for incident in self.recent_incidents
        )
        
        if copy_paste and face_issues:
            cheating_patterns.append({
                'type': 'potential_cheating',
                'severity': 'critical',
                'description': 'Potential cheating: copy-paste activity with face detection issues',
                'confidence': 0.85,
                'details': {
                    'pattern': 'copy_paste_with_face_issues',
                    'risk_level': 'high'
                }
            })
        
        # Developer tools usage
        dev_tools = any(
            incident['type'] == 'browser_navigation' and 'developer' in incident['description'].lower()
            for incident in self.recent_incidents
        )
        
        if dev_tools:
            cheating_patterns.append({
                'type': 'technical_cheating',
                'severity': 'critical',
                'description': 'Developer tools usage detected',
                'confidence': 1.0,
                'details': {
                    'pattern': 'developer_tools_usage',
                    'risk_level': 'critical'
                }
            })
        
        return cheating_patterns
    
    def _detect_technical_issues(self) -> List[Dict[str, Any]]:
        """Detect technical issues that might affect monitoring."""
        technical_issues = []
        
        # Network connectivity issues
        network_issues = [
            incident for incident in self.recent_incidents
            if incident['type'] == 'network_disconnection'
        ]
        
        if len(network_issues) >= 3:  # Multiple network issues
            technical_issues.append({
                'type': 'technical_issue',
                'severity': 'medium',
                'description': f'Multiple network connectivity issues detected: {len(network_issues)} events',
                'confidence': 0.8,
                'details': {
                    'issue_type': 'network_connectivity',
                    'event_count': len(network_issues)
                }
            })
        
        return technical_issues
    
    def _calculate_overall_assessment(self, results: Dict[str, Any]) -> tuple:
        """
        Calculate overall monitoring assessment.
        
        Args:
            results: Processing results from all components
            
        Returns:
            Tuple of (status, confidence_score)
        """
        status = 'normal'
        confidence = 0.0
        
        # Count incidents by severity
        incident_counts = {'low': 0, 'medium': 0, 'high': 0, 'critical': 0}
        
        # Count from all result sources
        for result_key in ['video_result', 'audio_result', 'browser_result']:
            if results.get(result_key, {}).get('incidents'):
                for incident in results[result_key]['incidents']:
                    severity = incident.get('severity', 'low')
                    incident_counts[severity] += 1
        
        # Count correlated incidents
        for incident in results.get('correlated_incidents', []):
            severity = incident.get('severity', 'low')
            incident_counts[severity] += 1
        
        # Determine status based on incident severity
        if incident_counts['critical'] > 0:
            status = 'critical'
            confidence = 0.95
        elif incident_counts['high'] > 0:
            status = 'high_risk'
            confidence = 0.85
        elif incident_counts['medium'] > 2:
            status = 'medium_risk'
            confidence = 0.70
        elif incident_counts['low'] > 5:
            status = 'low_risk'
            confidence = 0.60
        else:
            status = 'normal'
            confidence = 0.90
        
        return status, confidence
    
    def get_monitoring_summary(self) -> Dict[str, Any]:
        """
        Get comprehensive monitoring summary.
        
        Returns:
            Monitoring summary with statistics from all components
        """
        summary = {
            'session_id': self.proctoring_session.id,
            'monitoring_active': self.monitoring_active,
            'start_time': self.start_time.isoformat() if self.start_time else None,
            'last_health_check': self.last_health_check.isoformat() if self.last_health_check else None,
            'components': {},
            'recent_incidents_count': len(self.recent_incidents),
            'configuration': self.config
        }
        
        # Get component statistics
        if self.video_processor:
            summary['components']['video'] = self.video_processor.get_recording_stats()
        
        if self.audio_processor:
            summary['components']['audio'] = self.audio_processor.get_recording_stats()
        
        if self.browser_monitor:
            summary['components']['browser'] = self.browser_monitor.get_monitoring_stats()
        
        return summary
    
    def perform_health_check(self) -> Dict[str, Any]:
        """
        Perform health check on all monitoring components.
        
        Returns:
            Health check results
        """
        health_status = {
            'timestamp': timezone.now().isoformat(),
            'overall_health': 'healthy',
            'components': {},
            'issues': []
        }
        
        try:
            # Check video processing health
            if self.config.get('face_detection_enabled', True):
                if self.video_processor:
                    health_status['components']['video'] = 'active'
                else:
                    health_status['components']['video'] = 'inactive'
                    health_status['issues'].append('Video processor not initialized')
            
            # Check audio processing health
            if self.config.get('audio_monitoring_enabled', True):
                if self.audio_processor:
                    health_status['components']['audio'] = 'active'
                else:
                    health_status['components']['audio'] = 'inactive'
                    health_status['issues'].append('Audio processor not initialized')
            
            # Check browser monitoring health
            if self.config.get('browser_monitoring_enabled', True):
                if self.browser_monitor:
                    health_status['components']['browser'] = 'active'
                else:
                    health_status['components']['browser'] = 'inactive'
                    health_status['issues'].append('Browser monitor not initialized')
            
            # Determine overall health
            if health_status['issues']:
                health_status['overall_health'] = 'degraded' if len(health_status['issues']) < 3 else 'unhealthy'
            
            self.last_health_check = timezone.now()
            
        except Exception as e:
            health_status['overall_health'] = 'error'
            health_status['error'] = str(e)
            logger.error(f"Error in health check: {str(e)}")
        
        return health_status


class MonitoringIntegrationManager:
    """
    Manager class for comprehensive monitoring integration.
    """
    
    def __init__(self):
        """Initialize monitoring integration manager."""
        self.active_monitors = {}
    
    def get_comprehensive_monitor(self, proctoring_session: ProctoringSession) -> ComprehensiveMonitor:
        """
        Get or create comprehensive monitor for a session.
        
        Args:
            proctoring_session: ProctoringSession instance
            
        Returns:
            ComprehensiveMonitor instance
        """
        session_id = proctoring_session.id
        
        if session_id not in self.active_monitors:
            self.active_monitors[session_id] = ComprehensiveMonitor(proctoring_session)
        
        return self.active_monitors[session_id]
    
    def remove_monitor(self, session_id: int):
        """
        Remove and cleanup comprehensive monitor for a session.
        
        Args:
            session_id: Proctoring session ID
        """
        if session_id in self.active_monitors:
            monitor = self.active_monitors[session_id]
            monitor.stop_monitoring()
            del self.active_monitors[session_id]
    
    def cleanup_all(self):
        """Cleanup all active monitors."""
        for session_id in list(self.active_monitors.keys()):
            self.remove_monitor(session_id)
    
    def get_all_active_sessions(self) -> List[Dict[str, Any]]:
        """
        Get summary of all active monitoring sessions.
        
        Returns:
            List of active session summaries
        """
        summaries = []
        
        for session_id, monitor in self.active_monitors.items():
            try:
                summary = monitor.get_monitoring_summary()
                summaries.append(summary)
            except Exception as e:
                logger.error(f"Error getting summary for session {session_id}: {str(e)}")
        
        return summaries


# Global monitoring integration manager instance
integration_manager = MonitoringIntegrationManager()