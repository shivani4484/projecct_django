"""
Incident management views for admin dashboard alert system.
"""

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from django.contrib.auth import get_user_model
from django.db.models import Count, Q, F
from django.utils import timezone
from datetime import timedelta
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404

from .permissions import IsAdminUser
from proctoring.models import ProctoringIncident, ProctoringAlert, ProctoringSession

User = get_user_model()


@api_view(['GET'])
@permission_classes([IsAdminUser])
def incident_dashboard(request):
    """
    Get incident management dashboard with filtering and search.
    Requirements: 6.3
    """
    # Get query parameters
    page = int(request.GET.get('page', 1))
    page_size = int(request.GET.get('page_size', 20))
    severity_filter = request.GET.get('severity')
    incident_type_filter = request.GET.get('incident_type')
    reviewed_filter = request.GET.get('reviewed')  # 'true', 'false', or None
    search_query = request.GET.get('search', '').strip()
    time_range = request.GET.get('time_range', '24h')  # 1h, 6h, 24h, 7d, 30d
    
    # Calculate time filter
    now = timezone.now()
    if time_range == '1h':
        time_filter = now - timedelta(hours=1)
    elif time_range == '6h':
        time_filter = now - timedelta(hours=6)
    elif time_range == '24h':
        time_filter = now - timedelta(hours=24)
    elif time_range == '7d':
        time_filter = now - timedelta(days=7)
    elif time_range == '30d':
        time_filter = now - timedelta(days=30)
    else:
        time_filter = now - timedelta(hours=24)
    
    # Base queryset
    incidents = ProctoringIncident.objects.filter(
        timestamp__gte=time_filter
    ).select_related(
        'proctoring_session__exam_session__candidate',
        'proctoring_session__exam_session__exam',
        'reviewed_by'
    )
    
    # Apply filters
    if severity_filter:
        incidents = incidents.filter(severity=severity_filter)
    
    if incident_type_filter:
        incidents = incidents.filter(incident_type=incident_type_filter)
    
    if reviewed_filter == 'true':
        incidents = incidents.filter(is_reviewed=True)
    elif reviewed_filter == 'false':
        incidents = incidents.filter(is_reviewed=False)
    
    # Apply search
    if search_query:
        incidents = incidents.filter(
            Q(description__icontains=search_query) |
            Q(proctoring_session__exam_session__candidate__username__icontains=search_query) |
            Q(proctoring_session__exam_session__candidate__first_name__icontains=search_query) |
            Q(proctoring_session__exam_session__candidate__last_name__icontains=search_query) |
            Q(proctoring_session__exam_session__exam__title__icontains=search_query)
        )
    
    # Order by timestamp (newest first)
    incidents = incidents.order_by('-timestamp')
    
    # Get summary statistics before pagination
    total_incidents = incidents.count()
    unreviewed_count = incidents.filter(is_reviewed=False).count()
    critical_count = incidents.filter(severity='critical').count()
    
    # Severity breakdown
    severity_breakdown = incidents.values('severity').annotate(
        count=Count('id')
    ).order_by('severity')
    
    # Incident type breakdown
    type_breakdown = incidents.values('incident_type').annotate(
        count=Count('id')
    ).order_by('-count')[:10]  # Top 10 incident types
    
    # Paginate results
    paginator = Paginator(incidents, page_size)
    page_obj = paginator.get_page(page)
    
    # Serialize incident data
    incidents_data = []
    for incident in page_obj:
        session = incident.proctoring_session.exam_session
        
        incident_info = {
            'id': incident.id,
            'incident_type': incident.incident_type,
            'incident_type_display': incident.get_incident_type_display(),
            'severity': incident.severity,
            'severity_display': incident.get_severity_display(),
            'description': incident.description,
            'timestamp': incident.timestamp.isoformat(),
            'confidence_score': incident.confidence_score,
            'auto_detected': incident.auto_detected,
            'screenshot_path': incident.screenshot_path,
            'video_timestamp': incident.video_timestamp,
            'details': incident.details,
            'candidate': {
                'id': session.candidate.id,
                'username': session.candidate.username,
                'full_name': f"{session.candidate.first_name} {session.candidate.last_name}".strip(),
            },
            'exam': {
                'id': session.exam.id,
                'title': session.exam.title,
            },
            'session_id': session.id,
            'review_status': {
                'is_reviewed': incident.is_reviewed,
                'reviewed_by': incident.reviewed_by.username if incident.reviewed_by else None,
                'reviewed_at': incident.reviewed_at.isoformat() if incident.reviewed_at else None,
                'is_false_positive': incident.is_false_positive,
            },
        }
        
        incidents_data.append(incident_info)
    
    response_data = {
        'summary': {
            'total_incidents': total_incidents,
            'unreviewed_count': unreviewed_count,
            'critical_count': critical_count,
            'severity_breakdown': list(severity_breakdown),
            'type_breakdown': list(type_breakdown),
            'time_range': time_range,
            'last_updated': now.isoformat(),
        },
        'incidents': incidents_data,
        'pagination': {
            'current_page': page,
            'total_pages': paginator.num_pages,
            'total_items': paginator.count,
            'page_size': page_size,
            'has_next': page_obj.has_next(),
            'has_previous': page_obj.has_previous(),
        },
        'filters': {
            'severity_options': ProctoringIncident.SEVERITY_LEVELS,
            'incident_type_options': ProctoringIncident.INCIDENT_TYPES,
        },
    }
    
    return Response(response_data, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAdminUser])
def review_incident(request, incident_id):
    """
    Review and mark an incident as reviewed.
    Requirements: 6.3
    """
    incident = get_object_or_404(ProctoringIncident, id=incident_id)
    
    is_false_positive = request.data.get('is_false_positive', False)
    
    # Mark incident as reviewed
    incident.mark_reviewed(request.user, is_false_positive)
    
    response_data = {
        'message': 'Incident reviewed successfully',
        'incident_id': incident.id,
        'is_false_positive': is_false_positive,
        'reviewed_at': incident.reviewed_at.isoformat(),
        'reviewed_by': incident.reviewed_by.username,
    }
    
    return Response(response_data, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAdminUser])
def bulk_review_incidents(request):
    """
    Review multiple incidents in bulk.
    Requirements: 6.3
    """
    incident_ids = request.data.get('incident_ids', [])
    is_false_positive = request.data.get('is_false_positive', False)
    
    if not incident_ids:
        return Response(
            {'error': 'No incident IDs provided'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    # Get incidents
    incidents = ProctoringIncident.objects.filter(
        id__in=incident_ids,
        is_reviewed=False
    )
    
    reviewed_count = 0
    for incident in incidents:
        incident.mark_reviewed(request.user, is_false_positive)
        reviewed_count += 1
    
    response_data = {
        'message': f'Successfully reviewed {reviewed_count} incidents',
        'reviewed_count': reviewed_count,
        'is_false_positive': is_false_positive,
    }
    
    return Response(response_data, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAdminUser])
def alert_dashboard(request):
    """
    Get alert management dashboard with real-time notifications.
    Requirements: 6.3
    """
    # Get query parameters
    page = int(request.GET.get('page', 1))
    page_size = int(request.GET.get('page_size', 20))
    alert_type_filter = request.GET.get('alert_type')
    status_filter = request.GET.get('status')
    
    # Base queryset
    alerts = ProctoringAlert.objects.select_related(
        'proctoring_session__exam_session__candidate',
        'proctoring_session__exam_session__exam',
        'acknowledged_by',
        'resolved_by'
    )
    
    # Apply filters
    if alert_type_filter:
        alerts = alerts.filter(alert_type=alert_type_filter)
    
    if status_filter:
        alerts = alerts.filter(status=status_filter)
    
    # Order by creation time (newest first)
    alerts = alerts.order_by('-created_at')
    
    # Get summary statistics
    total_alerts = alerts.count()
    pending_count = alerts.filter(status='pending').count()
    acknowledged_count = alerts.filter(status='acknowledged').count()
    resolved_count = alerts.filter(status='resolved').count()
    
    # Alert type breakdown
    type_breakdown = alerts.values('alert_type').annotate(
        count=Count('id')
    ).order_by('-count')
    
    # Recent critical alerts (last 1 hour)
    recent_critical = alerts.filter(
        alert_type='critical_incident',
        created_at__gte=timezone.now() - timedelta(hours=1)
    ).count()
    
    # Paginate results
    paginator = Paginator(alerts, page_size)
    page_obj = paginator.get_page(page)
    
    # Serialize alert data
    alerts_data = []
    for alert in page_obj:
        session = alert.proctoring_session.exam_session
        
        alert_info = {
            'id': alert.id,
            'alert_type': alert.alert_type,
            'alert_type_display': alert.get_alert_type_display(),
            'status': alert.status,
            'status_display': alert.get_status_display(),
            'title': alert.title,
            'message': alert.message,
            'metadata': alert.metadata,
            'created_at': alert.created_at.isoformat(),
            'candidate': {
                'id': session.candidate.id,
                'username': session.candidate.username,
                'full_name': f"{session.candidate.first_name} {session.candidate.last_name}".strip(),
            },
            'exam': {
                'id': session.exam.id,
                'title': session.exam.title,
            },
            'session_id': session.id,
            'proctoring_session_id': alert.proctoring_session.id,
            'acknowledgment': {
                'acknowledged_by': alert.acknowledged_by.username if alert.acknowledged_by else None,
                'acknowledged_at': alert.acknowledged_at.isoformat() if alert.acknowledged_at else None,
            },
            'resolution': {
                'resolved_by': alert.resolved_by.username if alert.resolved_by else None,
                'resolved_at': alert.resolved_at.isoformat() if alert.resolved_at else None,
            },
        }
        
        alerts_data.append(alert_info)
    
    response_data = {
        'summary': {
            'total_alerts': total_alerts,
            'pending_count': pending_count,
            'acknowledged_count': acknowledged_count,
            'resolved_count': resolved_count,
            'recent_critical': recent_critical,
            'type_breakdown': list(type_breakdown),
            'last_updated': timezone.now().isoformat(),
        },
        'alerts': alerts_data,
        'pagination': {
            'current_page': page,
            'total_pages': paginator.num_pages,
            'total_items': paginator.count,
            'page_size': page_size,
            'has_next': page_obj.has_next(),
            'has_previous': page_obj.has_previous(),
        },
        'filters': {
            'alert_type_options': ProctoringAlert.ALERT_TYPES,
            'status_options': ProctoringAlert.ALERT_STATUS,
        },
    }
    
    return Response(response_data, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAdminUser])
def acknowledge_alert(request, alert_id):
    """
    Acknowledge an alert.
    Requirements: 6.3
    """
    alert = get_object_or_404(ProctoringAlert, id=alert_id)
    
    if alert.status != 'pending':
        return Response(
            {'error': 'Alert is not in pending status'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    alert.acknowledge(request.user)
    
    response_data = {
        'message': 'Alert acknowledged successfully',
        'alert_id': alert.id,
        'acknowledged_at': alert.acknowledged_at.isoformat(),
        'acknowledged_by': alert.acknowledged_by.username,
    }
    
    return Response(response_data, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAdminUser])
def resolve_alert(request, alert_id):
    """
    Resolve an alert.
    Requirements: 6.3
    """
    alert = get_object_or_404(ProctoringAlert, id=alert_id)
    
    if alert.status not in ['pending', 'acknowledged']:
        return Response(
            {'error': 'Alert cannot be resolved from current status'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    alert.resolve(request.user)
    
    response_data = {
        'message': 'Alert resolved successfully',
        'alert_id': alert.id,
        'resolved_at': alert.resolved_at.isoformat(),
        'resolved_by': alert.resolved_by.username,
    }
    
    return Response(response_data, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAdminUser])
def dismiss_alert(request, alert_id):
    """
    Dismiss an alert.
    Requirements: 6.3
    """
    alert = get_object_or_404(ProctoringAlert, id=alert_id)
    
    if alert.status != 'pending':
        return Response(
            {'error': 'Only pending alerts can be dismissed'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    alert.dismiss(request.user)
    
    response_data = {
        'message': 'Alert dismissed successfully',
        'alert_id': alert.id,
        'acknowledged_at': alert.acknowledged_at.isoformat(),
        'acknowledged_by': alert.acknowledged_by.username,
    }
    
    return Response(response_data, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAdminUser])
def bulk_alert_action(request):
    """
    Perform bulk actions on multiple alerts.
    Requirements: 6.3
    """
    alert_ids = request.data.get('alert_ids', [])
    action = request.data.get('action')  # 'acknowledge', 'resolve', 'dismiss'
    
    if not alert_ids:
        return Response(
            {'error': 'No alert IDs provided'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    if action not in ['acknowledge', 'resolve', 'dismiss']:
        return Response(
            {'error': 'Invalid action. Must be acknowledge, resolve, or dismiss'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    # Get alerts
    alerts = ProctoringAlert.objects.filter(id__in=alert_ids)
    
    processed_count = 0
    errors = []
    
    for alert in alerts:
        try:
            if action == 'acknowledge' and alert.status == 'pending':
                alert.acknowledge(request.user)
                processed_count += 1
            elif action == 'resolve' and alert.status in ['pending', 'acknowledged']:
                alert.resolve(request.user)
                processed_count += 1
            elif action == 'dismiss' and alert.status == 'pending':
                alert.dismiss(request.user)
                processed_count += 1
            else:
                errors.append(f"Alert {alert.id} cannot be {action}d from status {alert.status}")
        except Exception as e:
            errors.append(f"Error processing alert {alert.id}: {str(e)}")
    
    response_data = {
        'message': f'Successfully {action}d {processed_count} alerts',
        'processed_count': processed_count,
        'errors': errors,
    }
    
    return Response(response_data, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAdminUser])
def incident_review_workflow(request):
    """
    Get incident review workflow statistics and pending items.
    Requirements: 6.3
    """
    now = timezone.now()
    
    # Pending review statistics
    pending_incidents = ProctoringIncident.objects.filter(is_reviewed=False)
    
    # Group by severity
    pending_by_severity = pending_incidents.values('severity').annotate(
        count=Count('id')
    ).order_by('severity')
    
    # Group by incident type
    pending_by_type = pending_incidents.values('incident_type').annotate(
        count=Count('id')
    ).order_by('-count')[:10]
    
    # Recent review activity (last 24 hours)
    recent_reviews = ProctoringIncident.objects.filter(
        is_reviewed=True,
        reviewed_at__gte=now - timedelta(hours=24)
    )
    
    # Reviewer statistics
    reviewer_stats = recent_reviews.values(
        'reviewed_by__username'
    ).annotate(
        reviews_count=Count('id'),
        false_positives=Count('id', filter=Q(is_false_positive=True))
    ).order_by('-reviews_count')
    
    # Average review time (for incidents reviewed in last 7 days)
    recent_reviewed = ProctoringIncident.objects.filter(
        is_reviewed=True,
        reviewed_at__gte=now - timedelta(days=7)
    )
    
    avg_review_time_seconds = 0
    if recent_reviewed.exists():
        total_time = sum([
            (incident.reviewed_at - incident.timestamp).total_seconds()
            for incident in recent_reviewed
            if incident.reviewed_at and incident.timestamp
        ])
        avg_review_time_seconds = total_time / recent_reviewed.count()
    
    # Critical incidents requiring immediate attention
    critical_pending = pending_incidents.filter(
        severity='critical',
        timestamp__gte=now - timedelta(hours=2)
    ).select_related(
        'proctoring_session__exam_session__candidate',
        'proctoring_session__exam_session__exam'
    ).order_by('-timestamp')[:10]
    
    critical_incidents_data = []
    for incident in critical_pending:
        session = incident.proctoring_session.exam_session
        critical_incidents_data.append({
            'id': incident.id,
            'incident_type': incident.incident_type,
            'description': incident.description,
            'timestamp': incident.timestamp.isoformat(),
            'candidate': session.candidate.username,
            'exam': session.exam.title,
            'confidence_score': incident.confidence_score,
        })
    
    workflow_data = {
        'pending_review': {
            'total_pending': pending_incidents.count(),
            'by_severity': list(pending_by_severity),
            'by_type': list(pending_by_type),
            'critical_pending': len(critical_incidents_data),
        },
        'review_activity': {
            'recent_reviews': recent_reviews.count(),
            'reviewer_stats': list(reviewer_stats),
            'avg_review_time_minutes': round(avg_review_time_seconds / 60, 2),
        },
        'critical_incidents': critical_incidents_data,
        'workflow_metrics': {
            'total_incidents_today': ProctoringIncident.objects.filter(
                timestamp__date=now.date()
            ).count(),
            'reviewed_today': ProctoringIncident.objects.filter(
                reviewed_at__date=now.date()
            ).count(),
            'false_positive_rate': round(
                (recent_reviews.filter(is_false_positive=True).count() / recent_reviews.count()) * 100, 2
            ) if recent_reviews.count() > 0 else 0,
        },
        'last_updated': now.isoformat(),
    }
    
    return Response(workflow_data, status=status.HTTP_200_OK)