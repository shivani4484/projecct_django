"""
Proctoring models for the proctored exam platform.
"""

from django.db import models
from django.contrib.auth import get_user_model
from django.utils import timezone
from django.core.validators import MinValueValidator, MaxValueValidator
import json

User = get_user_model()


class ProctoringSession(models.Model):
    """
    Model to manage individual proctoring instances for exam sessions.
    """
    
    SESSION_STATUS_CHOICES = [
        ('not_started', 'Not Started'),
        ('active', 'Active'),
        ('paused', 'Paused'),
        ('completed', 'Completed'),
        ('terminated', 'Terminated'),
    ]
    
    exam_session = models.OneToOneField(
        'exams.ExamSession',
        on_delete=models.CASCADE,
        related_name='proctoring_session',
        help_text='Associated exam session'
    )
    
    status = models.CharField(
        max_length=20,
        choices=SESSION_STATUS_CHOICES,
        default='not_started',
        help_text='Current status of proctoring session'
    )
    
    # WebSocket Connection Info
    channel_name = models.CharField(
        max_length=255,
        blank=True,
        help_text='WebSocket channel name for real-time communication'
    )
    
    connection_count = models.PositiveIntegerField(
        default=0,
        help_text='Number of active WebSocket connections'
    )
    
    last_heartbeat = models.DateTimeField(
        null=True,
        blank=True,
        help_text='Last heartbeat received from client'
    )
    
    # Recording Paths
    video_recording_path = models.CharField(
        max_length=500,
        blank=True,
        help_text='Path to video recording file'
    )
    
    audio_recording_path = models.CharField(
        max_length=500,
        blank=True,
        help_text='Path to audio recording file'
    )
    
    # Monitoring Statistics
    incidents_count = models.PositiveIntegerField(
        default=0,
        help_text='Total number of incidents detected'
    )
    
    face_detection_failures = models.PositiveIntegerField(
        default=0,
        help_text='Number of face detection failures'
    )
    
    audio_anomalies_count = models.PositiveIntegerField(
        default=0,
        help_text='Number of audio anomalies detected'
    )
    
    browser_violations_count = models.PositiveIntegerField(
        default=0,
        help_text='Number of browser activity violations'
    )
    
    # Configuration
    monitoring_config = models.JSONField(
        default=dict,
        blank=True,
        help_text='Proctoring configuration and settings'
    )
    
    # Metadata
    started_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text='When proctoring session started'
    )
    
    ended_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text='When proctoring session ended'
    )
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'proctoring_session'
        verbose_name = 'Proctoring Session'
        verbose_name_plural = 'Proctoring Sessions'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Proctoring for {self.exam_session}"
    
    @property
    def is_active(self):
        """Check if proctoring session is active."""
        return self.status == 'active'
    
    @property
    def duration_seconds(self):
        """Calculate proctoring session duration."""
        if not self.started_at:
            return 0
        
        end_time = self.ended_at or timezone.now()
        return int((end_time - self.started_at).total_seconds())
    
    def start_session(self, channel_name=None):
        """Start the proctoring session."""
        self.status = 'active'
        self.started_at = timezone.now()
        if channel_name:
            self.channel_name = channel_name
        self.save()
    
    def end_session(self):
        """End the proctoring session."""
        self.status = 'completed'
        self.ended_at = timezone.now()
        self.channel_name = ''
        self.connection_count = 0
        self.save()
    
    def update_heartbeat(self):
        """Update last heartbeat timestamp."""
        self.last_heartbeat = timezone.now()
        self.save(update_fields=['last_heartbeat'])
    
    def increment_incidents(self):
        """Increment incidents count."""
        self.incidents_count += 1
        self.save(update_fields=['incidents_count'])


class ProctoringIncident(models.Model):
    """
    Model to log proctoring incidents and suspicious activities.
    """
    
    INCIDENT_TYPES = [
        ('face_not_detected', 'Face Not Detected'),
        ('multiple_faces', 'Multiple Faces Detected'),
        ('face_absence', 'Face Absence'),
        ('audio_anomaly', 'Audio Anomaly'),
        ('tab_switch', 'Tab Switch'),
        ('window_blur', 'Window Lost Focus'),
        ('fullscreen_exit', 'Fullscreen Mode Exited'),
        ('keyboard_activity', 'Suspicious Keyboard Activity'),
        ('mouse_activity', 'Suspicious Mouse Activity'),
        ('network_disconnection', 'Network Disconnection'),
        ('browser_navigation', 'Browser Navigation'),
        ('copy_paste', 'Copy/Paste Activity'),
        ('screenshot_attempt', 'Screenshot Attempt'),
        ('recording_attempt', 'Screen Recording Attempt'),
        ('external_device', 'External Device Connected'),
        ('other', 'Other Suspicious Activity'),
    ]
    
    SEVERITY_LEVELS = [
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
        ('critical', 'Critical'),
    ]
    
    proctoring_session = models.ForeignKey(
        ProctoringSession,
        on_delete=models.CASCADE,
        related_name='incidents',
        help_text='Associated proctoring session'
    )
    
    incident_type = models.CharField(
        max_length=50,
        choices=INCIDENT_TYPES,
        help_text='Type of incident detected'
    )
    
    severity = models.CharField(
        max_length=20,
        choices=SEVERITY_LEVELS,
        default='medium',
        help_text='Severity level of the incident'
    )
    
    description = models.TextField(
        help_text='Detailed description of the incident'
    )
    
    details = models.JSONField(
        default=dict,
        blank=True,
        help_text='Additional incident details and metadata'
    )
    
    # Evidence
    screenshot_path = models.CharField(
        max_length=500,
        blank=True,
        null=True,
        help_text='Path to screenshot captured during incident'
    )
    
    video_timestamp = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text='Timestamp in video recording (seconds)'
    )
    
    # Detection Info
    confidence_score = models.FloatField(
        validators=[MinValueValidator(0.0), MaxValueValidator(1.0)],
        null=True,
        blank=True,
        help_text='AI confidence score for incident detection (0.0-1.0)'
    )
    
    auto_detected = models.BooleanField(
        default=True,
        help_text='Whether incident was automatically detected'
    )
    
    # Review Status
    is_reviewed = models.BooleanField(
        default=False,
        help_text='Whether incident has been reviewed by admin'
    )
    
    reviewed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_incidents',
        help_text='Admin who reviewed this incident'
    )
    
    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text='When incident was reviewed'
    )
    
    is_false_positive = models.BooleanField(
        default=False,
        help_text='Whether incident was marked as false positive'
    )
    
    # Metadata
    timestamp = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'proctoring_incident'
        verbose_name = 'Proctoring Incident'
        verbose_name_plural = 'Proctoring Incidents'
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['proctoring_session', 'incident_type']),
            models.Index(fields=['severity', 'is_reviewed']),
            models.Index(fields=['timestamp']),
        ]
    
    def __str__(self):
        return f"{self.get_incident_type_display()} - {self.get_severity_display()}"
    
    def mark_reviewed(self, reviewer, is_false_positive=False):
        """Mark incident as reviewed."""
        self.is_reviewed = True
        self.reviewed_by = reviewer
        self.reviewed_at = timezone.now()
        self.is_false_positive = is_false_positive
        self.save()


class ProctoringAlert(models.Model):
    """
    Model for real-time alerts sent to administrators.
    """
    
    ALERT_TYPES = [
        ('incident_threshold', 'Incident Threshold Exceeded'),
        ('critical_incident', 'Critical Incident Detected'),
        ('connection_lost', 'Connection Lost'),
        ('session_anomaly', 'Session Anomaly'),
        ('technical_issue', 'Technical Issue'),
    ]
    
    ALERT_STATUS = [
        ('pending', 'Pending'),
        ('acknowledged', 'Acknowledged'),
        ('resolved', 'Resolved'),
        ('dismissed', 'Dismissed'),
    ]
    
    proctoring_session = models.ForeignKey(
        ProctoringSession,
        on_delete=models.CASCADE,
        related_name='alerts',
        help_text='Associated proctoring session'
    )
    
    alert_type = models.CharField(
        max_length=50,
        choices=ALERT_TYPES,
        help_text='Type of alert'
    )
    
    status = models.CharField(
        max_length=20,
        choices=ALERT_STATUS,
        default='pending',
        help_text='Current status of the alert'
    )
    
    title = models.CharField(
        max_length=200,
        help_text='Alert title'
    )
    
    message = models.TextField(
        help_text='Alert message content'
    )
    
    metadata = models.JSONField(
        default=dict,
        blank=True,
        help_text='Additional alert metadata'
    )
    
    # Response Info
    acknowledged_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='acknowledged_alerts',
        help_text='Admin who acknowledged this alert'
    )
    
    acknowledged_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text='When alert was acknowledged'
    )
    
    resolved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='resolved_alerts',
        help_text='Admin who resolved this alert'
    )
    
    resolved_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text='When alert was resolved'
    )
    
    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'proctoring_alert'
        verbose_name = 'Proctoring Alert'
        verbose_name_plural = 'Proctoring Alerts'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'alert_type']),
            models.Index(fields=['created_at']),
        ]
    
    def __str__(self):
        return f"{self.title} ({self.get_status_display()})"
    
    def acknowledge(self, admin_user):
        """Acknowledge the alert."""
        self.status = 'acknowledged'
        self.acknowledged_by = admin_user
        self.acknowledged_at = timezone.now()
        self.save()
    
    def resolve(self, admin_user):
        """Resolve the alert."""
        self.status = 'resolved'
        self.resolved_by = admin_user
        self.resolved_at = timezone.now()
        self.save()
    
    def dismiss(self, admin_user):
        """Dismiss the alert."""
        self.status = 'dismissed'
        self.acknowledged_by = admin_user
        self.acknowledged_at = timezone.now()
        self.save()


class ProctoringRecording(models.Model):
    """
    Model to store proctoring recording files and metadata.
    """
    
    RECORDING_TYPES = [
        ('video', 'Video Recording'),
        ('audio', 'Audio Recording'),
        ('screenshot', 'Screenshot'),
        ('screen_capture', 'Screen Capture'),
    ]
    
    session = models.ForeignKey(
        ProctoringSession,
        on_delete=models.CASCADE,
        related_name='recordings',
        help_text='Associated proctoring session'
    )
    
    recording_type = models.CharField(
        max_length=20,
        choices=RECORDING_TYPES,
        help_text='Type of recording'
    )
    
    file_path = models.CharField(
        max_length=500,
        help_text='Path to the recording file'
    )
    
    file_size = models.BigIntegerField(
        default=0,
        help_text='File size in bytes'
    )
    
    duration = models.PositiveIntegerField(
        default=0,
        help_text='Recording duration in seconds'
    )
    
    timestamp = models.DateTimeField(
        auto_now_add=True,
        help_text='When the recording was created'
    )
    
    checksum = models.CharField(
        max_length=64,
        blank=True,
        help_text='SHA-256 checksum for file integrity'
    )
    
    metadata = models.JSONField(
        default=dict,
        blank=True,
        help_text='Additional recording metadata'
    )
    
    # Video specific fields
    resolution = models.CharField(
        max_length=20,
        blank=True,
        help_text='Video resolution (e.g., 1920x1080)'
    )
    
    frame_rate = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text='Video frame rate (fps)'
    )
    
    # Processing status
    is_processed = models.BooleanField(
        default=False,
        help_text='Whether the recording has been processed'
    )
    
    processing_status = models.CharField(
        max_length=50,
        default='pending',
        help_text='Current processing status'
    )
    
    class Meta:
        db_table = 'proctoring_recording'
        verbose_name = 'Proctoring Recording'
        verbose_name_plural = 'Proctoring Recordings'
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['session', 'recording_type']),
            models.Index(fields=['timestamp']),
        ]
    
    def __str__(self):
        return f"{self.get_recording_type_display()} - {self.session}"
    
    @property
    def file_size_mb(self):
        """Return file size in MB."""
        return round(self.file_size / (1024 * 1024), 2) if self.file_size else 0
    
    @property
    def duration_formatted(self):
        """Return formatted duration string."""
        if not self.duration:
            return "0:00"
        
        minutes = self.duration // 60
        seconds = self.duration % 60
        return f"{minutes}:{seconds:02d}"