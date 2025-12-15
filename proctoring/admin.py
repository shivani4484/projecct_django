"""
Admin interface for proctoring models.
"""

from django.contrib import admin
from django.utils.html import format_html
from django.urls import reverse
from django.utils import timezone
from .models import ProctoringSession, ProctoringIncident, ProctoringAlert


@admin.register(ProctoringSession)
class ProctoringSessionAdmin(admin.ModelAdmin):
    """
    Admin interface for ProctoringSession model.
    """
    
    list_display = [
        'id', 'exam_session_info', 'status', 'incidents_count', 
        'connection_count', 'duration_display', 'created_at'
    ]
    
    list_filter = [
        'status', 'created_at', 'started_at', 'ended_at'
    ]
    
    search_fields = [
        'exam_session__candidate__username',
        'exam_session__candidate__email',
        'exam_session__exam__title'
    ]
    
    readonly_fields = [
        'exam_session', 'created_at', 'updated_at', 'duration_display',
        'incidents_count', 'face_detection_failures', 'audio_anomalies_count',
        'browser_violations_count'
    ]
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('exam_session', 'status', 'created_at', 'updated_at')
        }),
        ('Connection Info', {
            'fields': ('channel_name', 'connection_count', 'last_heartbeat')
        }),
        ('Recording', {
            'fields': ('video_recording_path', 'audio_recording_path')
        }),
        ('Statistics', {
            'fields': (
                'incidents_count', 'face_detection_failures',
                'audio_anomalies_count', 'browser_violations_count'
            )
        }),
        ('Timing', {
            'fields': ('started_at', 'ended_at', 'duration_display')
        }),
        ('Configuration', {
            'fields': ('monitoring_config',),
            'classes': ('collapse',)
        })
    )
    
    def exam_session_info(self, obj):
        """Display exam session information."""
        return format_html(
            '<a href="{}">{} - {}</a>',
            reverse('admin:exams_examsession_change', args=[obj.exam_session.id]),
            obj.exam_session.candidate.get_full_name(),
            obj.exam_session.exam.title
        )
    exam_session_info.short_description = 'Exam Session'
    
    def duration_display(self, obj):
        """Display session duration."""
        if obj.started_at:
            end_time = obj.ended_at or timezone.now()
            duration = end_time - obj.started_at
            hours, remainder = divmod(duration.total_seconds(), 3600)
            minutes, seconds = divmod(remainder, 60)
            return f"{int(hours):02d}:{int(minutes):02d}:{int(seconds):02d}"
        return "Not started"
    duration_display.short_description = 'Duration'
    
    def has_add_permission(self, request):
        """Disable manual creation of proctoring sessions."""
        return False


@admin.register(ProctoringIncident)
class ProctoringIncidentAdmin(admin.ModelAdmin):
    """
    Admin interface for ProctoringIncident model.
    """
    
    list_display = [
        'id', 'proctoring_session_info', 'incident_type', 'severity',
        'auto_detected', 'is_reviewed', 'timestamp'
    ]
    
    list_filter = [
        'incident_type', 'severity', 'auto_detected', 'is_reviewed',
        'is_false_positive', 'timestamp'
    ]
    
    search_fields = [
        'proctoring_session__exam_session__candidate__username',
        'proctoring_session__exam_session__candidate__email',
        'description'
    ]
    
    readonly_fields = [
        'proctoring_session', 'timestamp', 'auto_detected'
    ]
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('proctoring_session', 'incident_type', 'severity', 'timestamp')
        }),
        ('Details', {
            'fields': ('description', 'details', 'confidence_score', 'auto_detected')
        }),
        ('Evidence', {
            'fields': ('screenshot_path', 'video_timestamp')
        }),
        ('Review', {
            'fields': ('is_reviewed', 'reviewed_by', 'reviewed_at', 'is_false_positive')
        })
    )
    
    actions = ['mark_as_reviewed', 'mark_as_false_positive']
    
    def proctoring_session_info(self, obj):
        """Display proctoring session information."""
        return format_html(
            '<a href="{}">{}</a>',
            reverse('admin:proctoring_proctoringsession_change', args=[obj.proctoring_session.id]),
            f"Session {obj.proctoring_session.id}"
        )
    proctoring_session_info.short_description = 'Proctoring Session'
    
    def mark_as_reviewed(self, request, queryset):
        """Mark selected incidents as reviewed."""
        updated = 0
        for incident in queryset.filter(is_reviewed=False):
            incident.mark_reviewed(request.user, is_false_positive=False)
            updated += 1
        
        self.message_user(
            request,
            f'{updated} incidents marked as reviewed.'
        )
    mark_as_reviewed.short_description = 'Mark selected incidents as reviewed'
    
    def mark_as_false_positive(self, request, queryset):
        """Mark selected incidents as false positive."""
        updated = 0
        for incident in queryset.filter(is_reviewed=False):
            incident.mark_reviewed(request.user, is_false_positive=True)
            updated += 1
        
        self.message_user(
            request,
            f'{updated} incidents marked as false positive.'
        )
    mark_as_false_positive.short_description = 'Mark selected incidents as false positive'


@admin.register(ProctoringAlert)
class ProctoringAlertAdmin(admin.ModelAdmin):
    """
    Admin interface for ProctoringAlert model.
    """
    
    list_display = [
        'id', 'proctoring_session_info', 'alert_type', 'status',
        'title', 'acknowledged_by', 'created_at'
    ]
    
    list_filter = [
        'alert_type', 'status', 'created_at', 'acknowledged_at', 'resolved_at'
    ]
    
    search_fields = [
        'proctoring_session__exam_session__candidate__username',
        'proctoring_session__exam_session__candidate__email',
        'title', 'message'
    ]
    
    readonly_fields = [
        'proctoring_session', 'created_at', 'updated_at'
    ]
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('proctoring_session', 'alert_type', 'status', 'created_at', 'updated_at')
        }),
        ('Content', {
            'fields': ('title', 'message', 'metadata')
        }),
        ('Response', {
            'fields': (
                'acknowledged_by', 'acknowledged_at',
                'resolved_by', 'resolved_at'
            )
        })
    )
    
    actions = ['acknowledge_alerts', 'resolve_alerts']
    
    def proctoring_session_info(self, obj):
        """Display proctoring session information."""
        return format_html(
            '<a href="{}">{}</a>',
            reverse('admin:proctoring_proctoringsession_change', args=[obj.proctoring_session.id]),
            f"Session {obj.proctoring_session.id}"
        )
    proctoring_session_info.short_description = 'Proctoring Session'
    
    def acknowledge_alerts(self, request, queryset):
        """Acknowledge selected alerts."""
        updated = 0
        for alert in queryset.filter(status='pending'):
            alert.acknowledge(request.user)
            updated += 1
        
        self.message_user(
            request,
            f'{updated} alerts acknowledged.'
        )
    acknowledge_alerts.short_description = 'Acknowledge selected alerts'
    
    def resolve_alerts(self, request, queryset):
        """Resolve selected alerts."""
        updated = 0
        for alert in queryset.filter(status__in=['pending', 'acknowledged']):
            alert.resolve(request.user)
            updated += 1
        
        self.message_user(
            request,
            f'{updated} alerts resolved.'
        )
    resolve_alerts.short_description = 'Resolve selected alerts'
