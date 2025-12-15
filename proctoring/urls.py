"""
URL patterns for proctoring app.
"""

from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

app_name = 'proctoring'

router = DefaultRouter()

urlpatterns = [
    path('', include(router.urls)),
    
    # Dashboard views for examiners
    path('dashboard/', views.proctoring_dashboard, name='dashboard'),
    path('session-detail/<int:session_id>/', views.session_detail, name='session_detail'),
    path('session-export/<int:session_id>/', views.export_session_data, name='export_session'),
    path('recording/<int:recording_id>/download/', views.download_recording, name='download_recording'),
    path('recording/<int:recording_id>/stream/', views.stream_recording, name='stream_recording'),
    
    # Proctoring session management
    path('sessions/', views.ProctoringSessionView.as_view(), name='session-list'),
    path('sessions/<int:session_id>/', views.ProctoringSessionView.as_view(), name='session-detail'),
    
    # Incident management
    path('incidents/<int:session_id>/', views.ProctoringIncidentView.as_view(), name='incident-list'),
    path('incidents/', views.ProctoringIncidentView.as_view(), name='incident-create'),
    
    # Alert management
    path('alerts/', views.ProctoringAlertView.as_view(), name='alert-list'),
    path('alerts/<int:alert_id>/', views.ProctoringAlertView.as_view(), name='alert-detail'),
    
    # Status and monitoring
    path('status/<int:exam_session_id>/', views.proctoring_status, name='proctoring-status'),
    path('admin/dashboard/', views.admin_dashboard_data, name='admin-dashboard'),
    
    # Video processing
    path('video/process/', views.VideoProcessingView.as_view(), name='video-process'),
    path('video/recording-status/<int:session_id>/', views.video_recording_status, name='video-recording-status'),
    path('video/screenshot/', views.save_incident_screenshot, name='save-screenshot'),
    
    # Audio processing
    path('audio/process/', views.AudioProcessingView.as_view(), name='audio-process'),
    path('audio/recording-status/<int:session_id>/', views.audio_recording_status, name='audio-recording-status'),
    
    # Browser monitoring
    path('browser/process/', views.BrowserMonitoringView.as_view(), name='browser-process'),
    path('browser/monitoring-status/<int:session_id>/', views.browser_monitoring_status, name='browser-monitoring-status'),
    
    # Comprehensive monitoring
    path('monitoring/<int:session_id>/', views.ComprehensiveMonitoringView.as_view(), name='comprehensive-monitoring'),
    path('monitoring/analytics/', views.monitoring_analytics, name='monitoring-analytics'),
    
    # Incident detection and management
    path('incidents/detection/', views.IncidentDetectionView.as_view(), name='incident-detection'),
    path('incidents/patterns/<int:session_id>/', views.incident_patterns, name='incident-patterns'),
    path('incidents/screenshot/', views.capture_manual_screenshot, name='manual-screenshot'),
    path('alerts/real-time/', views.real_time_alerts, name='real-time-alerts'),
]