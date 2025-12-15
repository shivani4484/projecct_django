"""
Browser activity monitoring module for proctoring with tab switching and activity tracking.
"""

import json
import logging
from typing import Dict, List, Optional, Any, Set
from datetime import datetime, timedelta
from django.utils import timezone
from .models import ProctoringSession, ProctoringIncident
from .services import IncidentManager

logger = logging.getLogger('proctoring')


class BrowserActivityTracker:
    """
    Browser activity tracking class for monitoring suspicious behavior.
    """
    
    def __init__(self):
        """Initialize browser activity tracker."""
        # Violation thresholds
        self.tab_switch_threshold = 3  # Max tab switches per minute
        self.window_blur_threshold = 5  # Max window blur events per minute
        self.copy_paste_threshold = 2  # Max copy/paste events per minute
        self.right_click_threshold = 5  # Max right clicks per minute
        self.key_combination_threshold = 3  # Max suspicious key combinations per minute
        
        # Tracking windows
        self.tracking_window = 60  # seconds
        self.activity_buffer = []
        self.buffer_max_size = 1000  # Max activities to keep in buffer
        
        # Suspicious key combinations
        self.suspicious_keys = {
            'ctrl+c', 'ctrl+v', 'ctrl+x', 'ctrl+a', 'ctrl+s', 'ctrl+z',
            'ctrl+shift+i', 'ctrl+shift+j', 'ctrl+shift+c', 'ctrl+u',
            'f12', 'ctrl+shift+del', 'alt+tab', 'ctrl+tab', 'ctrl+shift+tab',
            'ctrl+w', 'ctrl+t', 'ctrl+n', 'ctrl+shift+n', 'ctrl+r', 'f5'
        }
        
        # State tracking
        self.current_tab_active = True
        self.window_focused = True
        self.fullscreen_mode = False
        self.last_activity_time = timezone.now()
        
        # Violation counters (reset every minute)
        self.violation_counters = {
            'tab_switches': 0,
            'window_blurs': 0,
            'copy_paste_events': 0,
            'right_clicks': 0,
            'key_combinations': 0
        }
        self.last_reset_time = timezone.now()
    
    def reset_violation_counters(self):
        """Reset violation counters if tracking window has passed."""
        current_time = timezone.now()
        if (current_time - self.last_reset_time).total_seconds() >= self.tracking_window:
            self.violation_counters = {key: 0 for key in self.violation_counters}
            self.last_reset_time = current_time
    
    def track_activity(self, activity_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Track browser activity and detect violations.
        
        Args:
            activity_data: Browser activity information
            
        Returns:
            Analysis results with incidents
        """
        analysis = {
            'timestamp': timezone.now(),
            'activity_type': activity_data.get('type', 'unknown'),
            'incidents': [],
            'status': 'normal',
            'details': activity_data
        }
        
        try:
            # Reset counters if needed
            self.reset_violation_counters()
            
            # Add to activity buffer
            activity_data['timestamp'] = analysis['timestamp']
            self.activity_buffer.append(activity_data)
            if len(self.activity_buffer) > self.buffer_max_size:
                self.activity_buffer = self.activity_buffer[-self.buffer_max_size:]
            
            # Process different activity types
            activity_type = activity_data.get('type')
            
            if activity_type == 'tab_switch':
                incidents = self._handle_tab_switch(activity_data)
            elif activity_type == 'window_blur':
                incidents = self._handle_window_blur(activity_data)
            elif activity_type == 'window_focus':
                incidents = self._handle_window_focus(activity_data)
            elif activity_type == 'fullscreen_change':
                incidents = self._handle_fullscreen_change(activity_data)
            elif activity_type == 'key_combination':
                incidents = self._handle_key_combination(activity_data)
            elif activity_type == 'copy_paste':
                incidents = self._handle_copy_paste(activity_data)
            elif activity_type == 'right_click':
                incidents = self._handle_right_click(activity_data)
            elif activity_type == 'navigation':
                incidents = self._handle_navigation(activity_data)
            elif activity_type == 'developer_tools':
                incidents = self._handle_developer_tools(activity_data)
            elif activity_type == 'screenshot_attempt':
                incidents = self._handle_screenshot_attempt(activity_data)
            elif activity_type == 'print_attempt':
                incidents = self._handle_print_attempt(activity_data)
            else:
                incidents = []
            
            analysis['incidents'] = incidents
            if incidents:
                analysis['status'] = 'violation'
            
            # Update last activity time
            self.last_activity_time = analysis['timestamp']
            
        except Exception as e:
            logger.error(f"Error tracking browser activity: {str(e)}")
            analysis['error'] = str(e)
        
        return analysis
    
    def _handle_tab_switch(self, activity_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Handle tab switch events."""
        incidents = []
        
        self.violation_counters['tab_switches'] += 1
        
        # Check if threshold exceeded
        if self.violation_counters['tab_switches'] > self.tab_switch_threshold:
            incidents.append({
                'type': 'tab_switch',
                'severity': 'high',
                'description': f'Excessive tab switching detected: {self.violation_counters["tab_switches"]} switches in {self.tracking_window} seconds',
                'confidence': 0.9,
                'details': {
                    'switch_count': self.violation_counters['tab_switches'],
                    'threshold': self.tab_switch_threshold,
                    'window_seconds': self.tracking_window,
                    'from_tab': activity_data.get('from_tab'),
                    'to_tab': activity_data.get('to_tab')
                }
            })
        
        # Update tab state
        self.current_tab_active = activity_data.get('tab_active', True)
        
        return incidents
    
    def _handle_window_blur(self, activity_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Handle window blur (lost focus) events."""
        incidents = []
        
        self.violation_counters['window_blurs'] += 1
        self.window_focused = False
        
        # Check if threshold exceeded
        if self.violation_counters['window_blurs'] > self.window_blur_threshold:
            incidents.append({
                'type': 'window_blur',
                'severity': 'medium',
                'description': f'Excessive window focus loss: {self.violation_counters["window_blurs"]} events in {self.tracking_window} seconds',
                'confidence': 0.8,
                'details': {
                    'blur_count': self.violation_counters['window_blurs'],
                    'threshold': self.window_blur_threshold,
                    'window_seconds': self.tracking_window
                }
            })
        
        # Always log window blur as it's suspicious during exams
        incidents.append({
            'type': 'window_blur',
            'severity': 'low',
            'description': 'Exam window lost focus',
            'confidence': 0.95,
            'details': {
                'event': 'window_blur',
                'duration': activity_data.get('duration', 0)
            }
        })
        
        return incidents
    
    def _handle_window_focus(self, activity_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Handle window focus (regained focus) events."""
        incidents = []
        
        self.window_focused = True
        
        # Check duration of focus loss
        blur_duration = activity_data.get('blur_duration', 0)
        if blur_duration > 10:  # More than 10 seconds
            incidents.append({
                'type': 'window_blur',
                'severity': 'medium',
                'description': f'Extended window focus loss: {blur_duration} seconds',
                'confidence': 0.85,
                'details': {
                    'event': 'extended_blur',
                    'blur_duration': blur_duration,
                    'threshold': 10
                }
            })
        
        return incidents
    
    def _handle_fullscreen_change(self, activity_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Handle fullscreen mode changes."""
        incidents = []
        
        is_fullscreen = activity_data.get('fullscreen', False)
        
        if not is_fullscreen and self.fullscreen_mode:
            # Exited fullscreen mode
            incidents.append({
                'type': 'fullscreen_exit',
                'severity': 'high',
                'description': 'Candidate exited fullscreen mode',
                'confidence': 1.0,
                'details': {
                    'event': 'fullscreen_exit',
                    'previous_state': 'fullscreen',
                    'current_state': 'windowed'
                }
            })
        
        self.fullscreen_mode = is_fullscreen
        return incidents
    
    def _handle_key_combination(self, activity_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Handle suspicious key combinations."""
        incidents = []
        
        key_combo = activity_data.get('keys', '').lower()
        
        if key_combo in self.suspicious_keys:
            self.violation_counters['key_combinations'] += 1
            
            # Determine severity based on key combination
            severity = 'high' if key_combo in ['f12', 'ctrl+shift+i', 'ctrl+shift+j', 'ctrl+u'] else 'medium'
            
            incidents.append({
                'type': 'keyboard_activity',
                'severity': severity,
                'description': f'Suspicious key combination detected: {key_combo}',
                'confidence': 0.9,
                'details': {
                    'key_combination': key_combo,
                    'category': self._categorize_key_combination(key_combo),
                    'count_in_window': self.violation_counters['key_combinations']
                }
            })
            
            # Check if threshold exceeded
            if self.violation_counters['key_combinations'] > self.key_combination_threshold:
                incidents.append({
                    'type': 'keyboard_activity',
                    'severity': 'high',
                    'description': f'Excessive suspicious key combinations: {self.violation_counters["key_combinations"]} in {self.tracking_window} seconds',
                    'confidence': 0.95,
                    'details': {
                        'combination_count': self.violation_counters['key_combinations'],
                        'threshold': self.key_combination_threshold,
                        'window_seconds': self.tracking_window
                    }
                })
        
        return incidents
    
    def _handle_copy_paste(self, activity_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Handle copy/paste events."""
        incidents = []
        
        self.violation_counters['copy_paste_events'] += 1
        
        operation = activity_data.get('operation', 'unknown')
        
        incidents.append({
            'type': 'copy_paste',
            'severity': 'medium',
            'description': f'Copy/paste operation detected: {operation}',
            'confidence': 0.9,
            'details': {
                'operation': operation,
                'content_length': activity_data.get('content_length', 0),
                'count_in_window': self.violation_counters['copy_paste_events']
            }
        })
        
        # Check if threshold exceeded
        if self.violation_counters['copy_paste_events'] > self.copy_paste_threshold:
            incidents.append({
                'type': 'copy_paste',
                'severity': 'high',
                'description': f'Excessive copy/paste activity: {self.violation_counters["copy_paste_events"]} events in {self.tracking_window} seconds',
                'confidence': 0.95,
                'details': {
                    'event_count': self.violation_counters['copy_paste_events'],
                    'threshold': self.copy_paste_threshold,
                    'window_seconds': self.tracking_window
                }
            })
        
        return incidents
    
    def _handle_right_click(self, activity_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Handle right-click events."""
        incidents = []
        
        self.violation_counters['right_clicks'] += 1
        
        # Right-click is always suspicious during exams
        incidents.append({
            'type': 'mouse_activity',
            'severity': 'low',
            'description': 'Right-click detected',
            'confidence': 0.8,
            'details': {
                'event': 'right_click',
                'element': activity_data.get('element', 'unknown'),
                'count_in_window': self.violation_counters['right_clicks']
            }
        })
        
        # Check if threshold exceeded
        if self.violation_counters['right_clicks'] > self.right_click_threshold:
            incidents.append({
                'type': 'mouse_activity',
                'severity': 'medium',
                'description': f'Excessive right-click activity: {self.violation_counters["right_clicks"]} clicks in {self.tracking_window} seconds',
                'confidence': 0.9,
                'details': {
                    'click_count': self.violation_counters['right_clicks'],
                    'threshold': self.right_click_threshold,
                    'window_seconds': self.tracking_window
                }
            })
        
        return incidents
    
    def _handle_navigation(self, activity_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Handle browser navigation events."""
        incidents = []
        
        navigation_type = activity_data.get('navigation_type', 'unknown')
        url = activity_data.get('url', '')
        
        # Any navigation during exam is suspicious
        incidents.append({
            'type': 'browser_navigation',
            'severity': 'high',
            'description': f'Browser navigation detected: {navigation_type}',
            'confidence': 1.0,
            'details': {
                'navigation_type': navigation_type,
                'url': url,
                'referrer': activity_data.get('referrer', ''),
                'method': activity_data.get('method', 'unknown')
            }
        })
        
        return incidents
    
    def _handle_developer_tools(self, activity_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Handle developer tools events."""
        incidents = []
        
        action = activity_data.get('action', 'unknown')
        
        incidents.append({
            'type': 'browser_navigation',
            'severity': 'critical',
            'description': f'Developer tools {action}',
            'confidence': 1.0,
            'details': {
                'action': action,
                'tool': activity_data.get('tool', 'unknown'),
                'panel': activity_data.get('panel', 'unknown')
            }
        })
        
        return incidents
    
    def _handle_screenshot_attempt(self, activity_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Handle screenshot attempt events."""
        incidents = []
        
        method = activity_data.get('method', 'unknown')
        
        incidents.append({
            'type': 'screenshot_attempt',
            'severity': 'critical',
            'description': f'Screenshot attempt detected: {method}',
            'confidence': 0.95,
            'details': {
                'method': method,
                'blocked': activity_data.get('blocked', False),
                'source': activity_data.get('source', 'unknown')
            }
        })
        
        return incidents
    
    def _handle_print_attempt(self, activity_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Handle print attempt events."""
        incidents = []
        
        incidents.append({
            'type': 'screenshot_attempt',
            'severity': 'high',
            'description': 'Print attempt detected',
            'confidence': 0.9,
            'details': {
                'event': 'print_attempt',
                'blocked': activity_data.get('blocked', False),
                'trigger': activity_data.get('trigger', 'unknown')
            }
        })
        
        return incidents
    
    def _categorize_key_combination(self, key_combo: str) -> str:
        """Categorize key combination by type."""
        if key_combo in ['ctrl+c', 'ctrl+v', 'ctrl+x', 'ctrl+a']:
            return 'clipboard_operations'
        elif key_combo in ['ctrl+shift+i', 'ctrl+shift+j', 'f12', 'ctrl+u']:
            return 'developer_tools'
        elif key_combo in ['alt+tab', 'ctrl+tab', 'ctrl+shift+tab']:
            return 'window_switching'
        elif key_combo in ['ctrl+w', 'ctrl+t', 'ctrl+n', 'ctrl+shift+n']:
            return 'browser_control'
        elif key_combo in ['ctrl+r', 'f5']:
            return 'page_refresh'
        else:
            return 'other'
    
    def get_activity_summary(self, time_window: int = 300) -> Dict[str, Any]:
        """
        Get summary of browser activity for a time window.
        
        Args:
            time_window: Time window in seconds (default: 5 minutes)
            
        Returns:
            Activity summary
        """
        current_time = timezone.now()
        cutoff_time = current_time - timedelta(seconds=time_window)
        
        # Filter activities within time window
        recent_activities = [
            activity for activity in self.activity_buffer
            if activity.get('timestamp', current_time) >= cutoff_time
        ]
        
        # Count activities by type
        activity_counts = {}
        for activity in recent_activities:
            activity_type = activity.get('type', 'unknown')
            activity_counts[activity_type] = activity_counts.get(activity_type, 0) + 1
        
        return {
            'time_window_seconds': time_window,
            'total_activities': len(recent_activities),
            'activity_counts': activity_counts,
            'current_state': {
                'tab_active': self.current_tab_active,
                'window_focused': self.window_focused,
                'fullscreen_mode': self.fullscreen_mode
            },
            'violation_counters': self.violation_counters.copy(),
            'last_activity': self.last_activity_time.isoformat() if self.last_activity_time else None
        }


class BrowserMonitor:
    """
    Main browser monitoring class for proctoring sessions.
    """
    
    def __init__(self, proctoring_session: ProctoringSession):
        """
        Initialize browser monitor for a proctoring session.
        
        Args:
            proctoring_session: ProctoringSession instance
        """
        self.proctoring_session = proctoring_session
        self.activity_tracker = BrowserActivityTracker()
        self.monitoring_enabled = proctoring_session.monitoring_config.get('browser_monitoring_enabled', True)
        self.activity_count = 0
        self.last_incident_time = {}
        self.incident_cooldown = 5  # seconds between similar incidents
    
    def process_browser_activity(self, activity_data: Dict[str, Any], timestamp: Optional[str] = None) -> Dict[str, Any]:
        """
        Process browser activity data for monitoring and incident detection.
        
        Args:
            activity_data: Browser activity information
            timestamp: Activity timestamp
            
        Returns:
            Processing results
        """
        result = {
            'success': False,
            'activity_processed': False,
            'browser_analysis': None,
            'incidents': [],
            'timestamp': timestamp or timezone.now().isoformat()
        }
        
        if not self.monitoring_enabled:
            result['success'] = True
            result['message'] = 'Browser monitoring disabled'
            return result
        
        try:
            self.activity_count += 1
            
            # Track browser activity
            analysis = self.activity_tracker.track_activity(activity_data)
            
            result['browser_analysis'] = {
                'activity_type': analysis['activity_type'],
                'status': analysis['status'],
                'details': analysis.get('details', {})
            }
            
            # Process incidents
            for incident_data in analysis['incidents']:
                incident_logged = self._log_incident_if_needed(incident_data)
                if incident_logged:
                    result['incidents'].append(incident_data)
            
            result['success'] = True
            result['activity_processed'] = True
            
        except Exception as e:
            logger.error(f"Error processing browser activity: {str(e)}")
            result['error'] = str(e)
        
        return result
    
    def _log_incident_if_needed(self, incident_data: Dict[str, Any]) -> bool:
        """
        Log incident if cooldown period has passed.
        
        Args:
            incident_data: Incident information
            
        Returns:
            True if incident was logged, False otherwise
        """
        incident_type = incident_data['type']
        current_time = timezone.now()
        
        # Check cooldown (except for critical incidents)
        if incident_data['severity'] != 'critical':
            if incident_type in self.last_incident_time:
                time_diff = (current_time - self.last_incident_time[incident_type]).total_seconds()
                if time_diff < self.incident_cooldown:
                    return False
        
        # Process incident through detection system
        try:
            from .incident_processor import incident_processor
            
            # Add browser-specific details
            incident_data['details'] = incident_data.get('details', {})
            incident_data['details']['activity_count'] = self.activity_count
            
            # Process incident
            result = incident_processor.process_incident(
                proctoring_session=self.proctoring_session,
                incident_data=incident_data
            )
            
            if result.get('success'):
                # Update session browser violations count
                self.proctoring_session.browser_violations_count += 1
                self.proctoring_session.save(update_fields=['browser_violations_count'])
                
                self.last_incident_time[incident_type] = current_time
                return True
            
        except Exception as e:
            logger.error(f"Error processing browser incident: {str(e)}")
            
            # Fallback to basic logging
            try:
                IncidentManager.log_incident(
                    proctoring_session=self.proctoring_session,
                    incident_type=incident_data['type'],
                    severity=incident_data['severity'],
                    description=incident_data['description'],
                    details=incident_data.get('details', {}),
                    confidence_score=incident_data.get('confidence')
                )
                
                # Update session browser violations count
                self.proctoring_session.browser_violations_count += 1
                self.proctoring_session.save(update_fields=['browser_violations_count'])
                
                self.last_incident_time[incident_type] = current_time
                return True
                
            except Exception as e2:
                logger.error(f"Error in fallback browser incident logging: {str(e2)}")
        
        return False
    
    def get_monitoring_stats(self) -> Dict[str, Any]:
        """
        Get browser monitoring statistics.
        
        Returns:
            Monitoring statistics
        """
        activity_summary = self.activity_tracker.get_activity_summary()
        
        return {
            'activities_processed': self.activity_count,
            'monitoring_enabled': self.monitoring_enabled,
            'activity_summary': activity_summary,
            'browser_violations_count': self.proctoring_session.browser_violations_count
        }


class BrowserMonitoringManager:
    """
    Manager class for handling multiple browser monitoring sessions.
    """
    
    def __init__(self):
        """Initialize browser monitoring manager."""
        self.active_monitors = {}
    
    def get_monitor(self, proctoring_session: ProctoringSession) -> BrowserMonitor:
        """
        Get or create browser monitor for a session.
        
        Args:
            proctoring_session: ProctoringSession instance
            
        Returns:
            BrowserMonitor instance
        """
        session_id = proctoring_session.id
        
        if session_id not in self.active_monitors:
            self.active_monitors[session_id] = BrowserMonitor(proctoring_session)
        
        return self.active_monitors[session_id]
    
    def remove_monitor(self, session_id: int):
        """
        Remove browser monitor for a session.
        
        Args:
            session_id: Proctoring session ID
        """
        if session_id in self.active_monitors:
            del self.active_monitors[session_id]
    
    def cleanup_all(self):
        """Cleanup all active monitors."""
        self.active_monitors.clear()


# Global browser monitoring manager instance
browser_manager = BrowserMonitoringManager()