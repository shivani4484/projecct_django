"""
Admin monitoring views for real-time exam monitoring interface.
"""

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from django.contrib.auth import get_user_model
from django.db.models import Count, Q, Avg, Sum, F
from django.utils import timezone
from datetime import timedelta
from django.core.paginator import Paginator

from .permissions import IsAdminUser
from exams.models import ExamSession, Exam
from proctoring.models import ProctoringSession, ProctoringIncident, ProctoringAlert
from evaluation.models import ExamResult

User = get_user_model()


@api_view(['GET'])
@permission_classes([IsAdminUser])
def active_exam_sessions(request):
    """
    Get all currently active exam sessions with real-time statistics.
    Requirements: 6.1, 6.2
    """
    # Get active exam sessions
    active_sessions = ExamSession.objects.filter(
        status='in_progress'
    ).select_related(
        'candidate', 'exam', 'proctoring_session'
    ).prefetch_related(
        'proctoring_session__incidents',
        'proctoring_session__alerts'
    )
    
    session_data = []
    for session in active_sessions:
        proctoring = getattr(session, 'proctoring_session', None)
        
        # Calculate session statistics
        elapsed_time = session.elapsed_seconds
        remaining_time = session.remaining_seconds
        progress_percentage = (elapsed_time / session.duration_seconds) * 100 if session.duration_seconds > 0 else 0
        
        # Get incident counts
        incident_counts = {}
        if proctoring:
            incident_counts = proctoring.incidents.values('incident_type').annotate(
                count=Count('id')
            )
            incident_counts = {item['incident_type']: item['count'] for item in incident_counts}
        
        # Get latest incidents
        latest_incidents = []
        if proctoring:
            latest_incidents = list(proctoring.incidents.order_by('-timestamp')[:3].values(
                'incident_type', 'severity', 'timestamp', 'description'
            ))
        
        # Get active alerts
        active_alerts = []
        if proctoring:
            active_alerts = list(proctoring.alerts.filter(
                status='pending'
            ).values('alert_type', 'title', 'created_at'))
        
        session_info = {
            'session_id': session.id,
            'candidate': {
                'id': session.candidate.id,
                'username': session.candidate.username,
                'first_name': session.candidate.first_name,
                'last_name': session.candidate.last_name,
                'country': getattr(session.candidate, 'country', ''),
            },
            'exam': {
                'id': session.exam.id,
                'title': session.exam.title,
                'duration_minutes': session.exam.duration_minutes,
            },
            'timing': {
                'start_time': session.start_time.isoformat() if session.start_time else None,
                'elapsed_seconds': elapsed_time,
                'remaining_seconds': remaining_time,
                'progress_percentage': round(progress_percentage, 2),
            },
            'proctoring': {
                'is_active': proctoring.is_active if proctoring else False,
                'connection_count': proctoring.connection_count if proctoring else 0,
                'last_heartbeat': proctoring.last_heartbeat.isoformat() if proctoring and proctoring.last_heartbeat else None,
                'incidents_count': proctoring.incidents_count if proctoring else 0,
                'incident_breakdown': incident_counts,
                'latest_incidents': latest_incidents,
                'active_alerts_count': len(active_alerts),
                'active_alerts': active_alerts,
            },
            'location': {
                'ip_address': session.ip_address,
                'location_data': session.location_data,
            },
            'verification': {
                'identity_verified': session.identity_verified,
                'location_verified': session.location_verified,
            },
            'current_question_index': session.current_question_index,
            'total_questions': len(session.questions_order) if session.questions_order else 0,
        }
        
        session_data.append(session_info)
    
    # Get summary statistics
    total_active_sessions = len(session_data)
    total_incidents = sum(s['proctoring']['incidents_count'] for s in session_data)
    total_alerts = sum(s['proctoring']['active_alerts_count'] for s in session_data)
    
    # Get sessions by country
    country_breakdown = {}
    for session in session_data:
        country = session['candidate']['country'] or 'Unknown'
        country_breakdown[country] = country_breakdown.get(country, 0) + 1
    
    response_data = {
        'summary': {
            'total_active_sessions': total_active_sessions,
            'total_incidents': total_incidents,
            'total_active_alerts': total_alerts,
            'country_breakdown': country_breakdown,
            'last_updated': timezone.now().isoformat(),
        },
        'sessions': session_data,
    }
    
    return Response(response_data, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAdminUser])
def exam_monitoring_dashboard(request):
    """
    Get comprehensive exam monitoring dashboard data.
    Requirements: 6.1, 6.2
    """
    # Get query parameters for filtering
    exam_id = request.GET.get('exam_id')
    time_range = request.GET.get('time_range', '24h')  # 1h, 6h, 24h, 7d
    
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
    else:
        time_filter = now - timedelta(hours=24)
    
    # Base queryset
    sessions_query = ExamSession.objects.filter(created_at__gte=time_filter)
    if exam_id:
        sessions_query = sessions_query.filter(exam_id=exam_id)
    
    # Active sessions statistics
    active_sessions = sessions_query.filter(status='in_progress')
    active_count = active_sessions.count()
    
    # Completed sessions statistics
    completed_sessions = sessions_query.filter(status__in=['submitted', 'auto_submitted'])
    completed_count = completed_sessions.count()
    
    # Proctoring statistics
    proctoring_sessions = ProctoringSession.objects.filter(
        exam_session__in=sessions_query
    )
    
    total_incidents = ProctoringIncident.objects.filter(
        proctoring_session__in=proctoring_sessions,
        timestamp__gte=time_filter
    ).count()
    
    # Incident breakdown by type
    incident_breakdown = ProctoringIncident.objects.filter(
        proctoring_session__in=proctoring_sessions,
        timestamp__gte=time_filter
    ).values('incident_type').annotate(
        count=Count('id')
    ).order_by('-count')
    
    # Incident breakdown by severity
    severity_breakdown = ProctoringIncident.objects.filter(
        proctoring_session__in=proctoring_sessions,
        timestamp__gte=time_filter
    ).values('severity').annotate(
        count=Count('id')
    ).order_by('-count')
    
    # Active alerts
    active_alerts = ProctoringAlert.objects.filter(
        proctoring_session__in=proctoring_sessions,
        status='pending'
    ).count()
    
    # Exam performance statistics
    exam_results = ExamResult.objects.filter(
        exam_session__in=completed_sessions
    )
    
    avg_score = exam_results.aggregate(avg_score=Avg('percentage'))['avg_score'] or 0
    completion_rate = (completed_count / (active_count + completed_count)) * 100 if (active_count + completed_count) > 0 else 0
    
    # Country-wise statistics
    country_stats = sessions_query.values(
        country=F('candidate__country')
    ).annotate(
        total_sessions=Count('id'),
        active_sessions=Count('id', filter=Q(status='in_progress')),
        completed_sessions=Count('id', filter=Q(status__in=['submitted', 'auto_submitted']))
    ).order_by('-total_sessions')
    
    # Hourly session distribution (last 24 hours)
    hourly_stats = []
    for i in range(24):
        hour_start = now - timedelta(hours=i+1)
        hour_end = now - timedelta(hours=i)
        
        hour_sessions = sessions_query.filter(
            start_time__gte=hour_start,
            start_time__lt=hour_end
        ).count()
        
        hourly_stats.append({
            'hour': hour_start.strftime('%H:00'),
            'sessions': hour_sessions,
        })
    
    hourly_stats.reverse()  # Show chronologically
    
    # Recent critical incidents
    critical_incidents = ProctoringIncident.objects.filter(
        proctoring_session__in=proctoring_sessions,
        severity='critical',
        timestamp__gte=time_filter
    ).select_related(
        'proctoring_session__exam_session__candidate',
        'proctoring_session__exam_session__exam'
    ).order_by('-timestamp')[:10]
    
    critical_incidents_data = []
    for incident in critical_incidents:
        session = incident.proctoring_session.exam_session
        critical_incidents_data.append({
            'id': incident.id,
            'incident_type': incident.incident_type,
            'description': incident.description,
            'timestamp': incident.timestamp.isoformat(),
            'candidate': session.candidate.username,
            'exam': session.exam.title,
            'session_id': session.id,
        })
    
    dashboard_data = {
        'summary': {
            'active_sessions': active_count,
            'completed_sessions': completed_count,
            'total_incidents': total_incidents,
            'active_alerts': active_alerts,
            'average_score': round(avg_score, 2),
            'completion_rate': round(completion_rate, 2),
            'time_range': time_range,
            'last_updated': now.isoformat(),
        },
        'incident_analytics': {
            'by_type': list(incident_breakdown),
            'by_severity': list(severity_breakdown),
        },
        'country_statistics': list(country_stats),
        'hourly_distribution': hourly_stats,
        'critical_incidents': critical_incidents_data,
    }
    
    return Response(dashboard_data, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAdminUser])
def live_proctoring_feeds(request):
    """
    Get live proctoring feeds for multi-session monitoring view.
    Requirements: 6.1, 6.2
    """
    # Get query parameters
    page = int(request.GET.get('page', 1))
    page_size = int(request.GET.get('page_size', 12))
    exam_id = request.GET.get('exam_id')
    severity_filter = request.GET.get('severity')  # low, medium, high, critical
    
    # Get active proctoring sessions
    proctoring_sessions = ProctoringSession.objects.filter(
        status='active'
    ).select_related(
        'exam_session__candidate',
        'exam_session__exam'
    ).prefetch_related(
        'incidents',
        'alerts'
    )
    
    if exam_id:
        proctoring_sessions = proctoring_sessions.filter(exam_session__exam_id=exam_id)
    
    # Apply severity filter based on recent incidents
    if severity_filter:
        proctoring_sessions = proctoring_sessions.filter(
            incidents__severity=severity_filter,
            incidents__timestamp__gte=timezone.now() - timedelta(minutes=30)
        ).distinct()
    
    # Paginate results
    paginator = Paginator(proctoring_sessions, page_size)
    page_obj = paginator.get_page(page)
    
    feeds_data = []
    for proctoring in page_obj:
        session = proctoring.exam_session
        
        # Get recent incidents (last 10 minutes)
        recent_incidents = proctoring.incidents.filter(
            timestamp__gte=timezone.now() - timedelta(minutes=10)
        ).order_by('-timestamp')[:5]
        
        # Get current alerts
        current_alerts = proctoring.alerts.filter(
            status='pending'
        ).order_by('-created_at')[:3]
        
        # Calculate risk score based on recent activity
        risk_score = calculate_risk_score(proctoring)
        
        feed_info = {
            'proctoring_session_id': proctoring.id,
            'exam_session_id': session.id,
            'candidate': {
                'id': session.candidate.id,
                'username': session.candidate.username,
                'full_name': f"{session.candidate.first_name} {session.candidate.last_name}".strip(),
            },
            'exam': {
                'id': session.exam.id,
                'title': session.exam.title,
            },
            'connection_status': {
                'is_connected': proctoring.connection_count > 0,
                'connection_count': proctoring.connection_count,
                'last_heartbeat': proctoring.last_heartbeat.isoformat() if proctoring.last_heartbeat else None,
                'heartbeat_age_seconds': (timezone.now() - proctoring.last_heartbeat).total_seconds() if proctoring.last_heartbeat else None,
            },
            'monitoring_stats': {
                'total_incidents': proctoring.incidents_count,
                'face_detection_failures': proctoring.face_detection_failures,
                'audio_anomalies': proctoring.audio_anomalies_count,
                'browser_violations': proctoring.browser_violations_count,
                'risk_score': risk_score,
            },
            'recent_incidents': [
                {
                    'id': incident.id,
                    'type': incident.incident_type,
                    'severity': incident.severity,
                    'timestamp': incident.timestamp.isoformat(),
                    'description': incident.description[:100],
                }
                for incident in recent_incidents
            ],
            'current_alerts': [
                {
                    'id': alert.id,
                    'type': alert.alert_type,
                    'title': alert.title,
                    'created_at': alert.created_at.isoformat(),
                }
                for alert in current_alerts
            ],
            'session_progress': {
                'elapsed_seconds': session.elapsed_seconds,
                'remaining_seconds': session.remaining_seconds,
                'current_question': session.current_question_index + 1,
                'total_questions': len(session.questions_order) if session.questions_order else 0,
            },
        }
        
        feeds_data.append(feed_info)
    
    response_data = {
        'feeds': feeds_data,
        'pagination': {
            'current_page': page,
            'total_pages': paginator.num_pages,
            'total_items': paginator.count,
            'page_size': page_size,
            'has_next': page_obj.has_next(),
            'has_previous': page_obj.has_previous(),
        },
        'last_updated': timezone.now().isoformat(),
    }
    
    return Response(response_data, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAdminUser])
def session_statistics(request):
    """
    Get real-time session statistics and updates.
    Requirements: 6.1, 6.2
    """
    # Get current statistics
    now = timezone.now()
    
    # Active sessions by status
    session_stats = ExamSession.objects.values('status').annotate(
        count=Count('id')
    )
    
    # Sessions started in the last hour
    recent_sessions = ExamSession.objects.filter(
        start_time__gte=now - timedelta(hours=1)
    ).count()
    
    # Proctoring connection statistics
    active_proctoring = ProctoringSession.objects.filter(status='active')
    connected_sessions = active_proctoring.filter(connection_count__gt=0).count()
    total_active_proctoring = active_proctoring.count()
    
    # Incident statistics (last hour)
    recent_incidents = ProctoringIncident.objects.filter(
        timestamp__gte=now - timedelta(hours=1)
    )
    
    incident_stats = recent_incidents.values('severity').annotate(
        count=Count('id')
    )
    
    # Alert statistics
    pending_alerts = ProctoringAlert.objects.filter(status='pending').count()
    acknowledged_alerts = ProctoringAlert.objects.filter(
        status='acknowledged',
        acknowledged_at__gte=now - timedelta(hours=1)
    ).count()
    
    # Performance metrics
    avg_session_duration = ExamSession.objects.filter(
        status__in=['submitted', 'auto_submitted'],
        end_time__gte=now - timedelta(hours=24)
    ).aggregate(
        avg_duration=Avg(
            F('end_time') - F('start_time')
        )
    )['avg_duration']
    
    avg_duration_minutes = 0
    if avg_session_duration:
        avg_duration_minutes = avg_session_duration.total_seconds() / 60
    
    statistics_data = {
        'session_statistics': {
            'by_status': {item['status']: item['count'] for item in session_stats},
            'recent_starts': recent_sessions,
            'average_duration_minutes': round(avg_duration_minutes, 2),
        },
        'proctoring_statistics': {
            'total_active_sessions': total_active_proctoring,
            'connected_sessions': connected_sessions,
            'connection_rate': round((connected_sessions / total_active_proctoring) * 100, 2) if total_active_proctoring > 0 else 0,
        },
        'incident_statistics': {
            'recent_incidents': recent_incidents.count(),
            'by_severity': {item['severity']: item['count'] for item in incident_stats},
        },
        'alert_statistics': {
            'pending_alerts': pending_alerts,
            'recent_acknowledged': acknowledged_alerts,
        },
        'timestamp': now.isoformat(),
    }
    
    return Response(statistics_data, status=status.HTTP_200_OK)


def calculate_risk_score(proctoring_session):
    """
    Calculate risk score for a proctoring session based on recent activity.
    """
    now = timezone.now()
    
    # Base score
    risk_score = 0
    
    # Recent incidents (last 30 minutes)
    recent_incidents = proctoring_session.incidents.filter(
        timestamp__gte=now - timedelta(minutes=30)
    )
    
    # Weight incidents by severity
    for incident in recent_incidents:
        if incident.severity == 'critical':
            risk_score += 25
        elif incident.severity == 'high':
            risk_score += 15
        elif incident.severity == 'medium':
            risk_score += 8
        elif incident.severity == 'low':
            risk_score += 3
    
    # Connection issues
    if proctoring_session.connection_count == 0:
        risk_score += 20
    elif proctoring_session.last_heartbeat:
        heartbeat_age = (now - proctoring_session.last_heartbeat).total_seconds()
        if heartbeat_age > 300:  # 5 minutes
            risk_score += 15
        elif heartbeat_age > 120:  # 2 minutes
            risk_score += 8
    
    # Face detection failures
    if proctoring_session.face_detection_failures > 5:
        risk_score += 10
    elif proctoring_session.face_detection_failures > 2:
        risk_score += 5
    
    # Browser violations
    if proctoring_session.browser_violations_count > 3:
        risk_score += 12
    elif proctoring_session.browser_violations_count > 1:
        risk_score += 6
    
    # Cap at 100
    return min(risk_score, 100)