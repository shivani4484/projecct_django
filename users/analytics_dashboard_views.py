"""
Analytics and reporting dashboard views for admin interface.
"""

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from django.contrib.auth import get_user_model
from django.db.models import Count, Q, Avg, Sum, F, Max, Min
from django.utils import timezone
from datetime import timedelta, datetime
from django.core.paginator import Paginator
from decimal import Decimal

from .permissions import IsAdminUser
from exams.models import ExamSession, Exam, Answer
from proctoring.models import ProctoringSession, ProctoringIncident
from evaluation.models import ExamResult, AnswerEvaluation

User = get_user_model()


@api_view(['GET'])
@permission_classes([IsAdminUser])
def performance_analytics(request):
    """
    Get performance analytics with charts and graphs.
    Requirements: 6.4, 6.5
    """
    # Get query parameters
    exam_id = request.GET.get('exam_id')
    time_range = request.GET.get('time_range', '30d')  # 7d, 30d, 90d, 1y
    
    # Calculate time filter
    now = timezone.now()
    if time_range == '7d':
        time_filter = now - timedelta(days=7)
    elif time_range == '30d':
        time_filter = now - timedelta(days=30)
    elif time_range == '90d':
        time_filter = now - timedelta(days=90)
    elif time_range == '1y':
        time_filter = now - timedelta(days=365)
    else:
        time_filter = now - timedelta(days=30)
    
    # Base queryset
    sessions_query = ExamSession.objects.filter(created_at__gte=time_filter)
    if exam_id:
        sessions_query = sessions_query.filter(exam_id=exam_id)
    
    # Completion rate analytics
    total_sessions = sessions_query.count()
    completed_sessions = sessions_query.filter(
        status__in=['submitted', 'auto_submitted']
    ).count()
    completion_rate = (completed_sessions / total_sessions) * 100 if total_sessions > 0 else 0
    
    # Score distribution analytics
    results_query = ExamResult.objects.filter(
        exam_session__in=sessions_query.filter(status__in=['submitted', 'auto_submitted'])
    )
    
    score_stats = results_query.aggregate(
        avg_score=Avg('percentage'),
        min_score=Min('percentage'),
        max_score=Max('percentage'),
        total_results=Count('id')
    )
    
    # Score distribution by ranges
    score_ranges = [
        ('90-100%', Q(percentage__gte=90)),
        ('80-89%', Q(percentage__gte=80, percentage__lt=90)),
        ('70-79%', Q(percentage__gte=70, percentage__lt=80)),
        ('60-69%', Q(percentage__gte=60, percentage__lt=70)),
        ('50-59%', Q(percentage__gte=50, percentage__lt=60)),
        ('Below 50%', Q(percentage__lt=50)),
    ]
    
    score_distribution = []
    for range_label, range_filter in score_ranges:
        count = results_query.filter(range_filter).count()
        percentage = (count / score_stats['total_results']) * 100 if score_stats['total_results'] > 0 else 0
        score_distribution.append({
            'range': range_label,
            'count': count,
            'percentage': round(percentage, 2)
        })
    
    # Grade distribution
    grade_distribution = results_query.values('grade').annotate(
        count=Count('id')
    ).order_by('grade')
    
    # Time-based performance trends
    daily_performance = []
    for i in range(30):  # Last 30 days
        date = (now - timedelta(days=i)).date()
        day_sessions = sessions_query.filter(created_at__date=date)
        day_results = results_query.filter(exam_session__created_at__date=date)
        
        avg_score = day_results.aggregate(avg=Avg('percentage'))['avg'] or 0
        completion_count = day_sessions.filter(
            status__in=['submitted', 'auto_submitted']
        ).count()
        
        daily_performance.append({
            'date': date.isoformat(),
            'avg_score': round(avg_score, 2),
            'completions': completion_count,
        })
    
    daily_performance.reverse()  # Chronological order
    
    # Question type performance
    question_performance = []
    if results_query.exists():
        mcq_avg = results_query.aggregate(avg=Avg('mcq_score'))['avg'] or 0
        descriptive_avg = results_query.aggregate(avg=Avg('descriptive_score'))['avg'] or 0
        coding_avg = results_query.aggregate(avg=Avg('coding_score'))['avg'] or 0
        
        question_performance = [
            {'type': 'MCQ', 'avg_score': round(mcq_avg, 2)},
            {'type': 'Descriptive', 'avg_score': round(descriptive_avg, 2)},
            {'type': 'Coding', 'avg_score': round(coding_avg, 2)},
        ]
    
    # Exam duration analytics
    duration_stats = sessions_query.filter(
        status__in=['submitted', 'auto_submitted'],
        start_time__isnull=False,
        end_time__isnull=False
    ).aggregate(
        avg_duration=Avg(F('end_time') - F('start_time')),
        min_duration=Min(F('end_time') - F('start_time')),
        max_duration=Max(F('end_time') - F('start_time'))
    )
    
    # Convert durations to minutes
    avg_duration_minutes = 0
    min_duration_minutes = 0
    max_duration_minutes = 0
    
    if duration_stats['avg_duration']:
        avg_duration_minutes = duration_stats['avg_duration'].total_seconds() / 60
    if duration_stats['min_duration']:
        min_duration_minutes = duration_stats['min_duration'].total_seconds() / 60
    if duration_stats['max_duration']:
        max_duration_minutes = duration_stats['max_duration'].total_seconds() / 60
    
    analytics_data = {
        'summary': {
            'total_sessions': total_sessions,
            'completed_sessions': completed_sessions,
            'completion_rate': round(completion_rate, 2),
            'avg_score': round(score_stats['avg_score'] or 0, 2),
            'min_score': round(score_stats['min_score'] or 0, 2),
            'max_score': round(score_stats['max_score'] or 0, 2),
            'time_range': time_range,
        },
        'score_analytics': {
            'distribution': score_distribution,
            'grade_distribution': list(grade_distribution),
            'question_type_performance': question_performance,
        },
        'time_trends': {
            'daily_performance': daily_performance,
        },
        'duration_analytics': {
            'avg_duration_minutes': round(avg_duration_minutes, 2),
            'min_duration_minutes': round(min_duration_minutes, 2),
            'max_duration_minutes': round(max_duration_minutes, 2),
        },
        'last_updated': now.isoformat(),
    }
    
    return Response(analytics_data, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAdminUser])
def candidate_breakdowns(request):
    """
    Get country-wise and category-wise candidate breakdowns.
    Requirements: 6.4, 6.5
    """
    # Get query parameters
    exam_id = request.GET.get('exam_id')
    time_range = request.GET.get('time_range', '30d')
    
    # Calculate time filter
    now = timezone.now()
    if time_range == '7d':
        time_filter = now - timedelta(days=7)
    elif time_range == '30d':
        time_filter = now - timedelta(days=30)
    elif time_range == '90d':
        time_filter = now - timedelta(days=90)
    else:
        time_filter = now - timedelta(days=30)
    
    # Base queryset
    sessions_query = ExamSession.objects.filter(created_at__gte=time_filter)
    if exam_id:
        sessions_query = sessions_query.filter(exam_id=exam_id)
    
    # Country-wise breakdown
    country_stats = sessions_query.values(
        country=F('candidate__country')
    ).annotate(
        total_candidates=Count('candidate', distinct=True),
        total_sessions=Count('id'),
        completed_sessions=Count('id', filter=Q(status__in=['submitted', 'auto_submitted'])),
        avg_score=Avg('result__percentage', filter=Q(result__isnull=False))
    ).order_by('-total_sessions')
    
    # Calculate completion rates and format data
    country_breakdown = []
    for country_stat in country_stats:
        country = country_stat['country'] or 'Unknown'
        completion_rate = 0
        if country_stat['total_sessions'] > 0:
            completion_rate = (country_stat['completed_sessions'] / country_stat['total_sessions']) * 100
        
        country_breakdown.append({
            'country': country,
            'total_candidates': country_stat['total_candidates'],
            'total_sessions': country_stat['total_sessions'],
            'completed_sessions': country_stat['completed_sessions'],
            'completion_rate': round(completion_rate, 2),
            'avg_score': round(country_stat['avg_score'] or 0, 2),
        })
    
    # Exam-wise breakdown
    exam_stats = ExamSession.objects.filter(
        created_at__gte=time_filter
    ).values(
        'exam__title',
        'exam__id'
    ).annotate(
        total_sessions=Count('id'),
        unique_candidates=Count('candidate', distinct=True),
        completed_sessions=Count('id', filter=Q(status__in=['submitted', 'auto_submitted'])),
        avg_score=Avg('result__percentage', filter=Q(result__isnull=False)),
        incidents_count=Sum('proctoring_session__incidents_count')
    ).order_by('-total_sessions')
    
    exam_breakdown = []
    for exam_stat in exam_stats:
        completion_rate = 0
        if exam_stat['total_sessions'] > 0:
            completion_rate = (exam_stat['completed_sessions'] / exam_stat['total_sessions']) * 100
        
        exam_breakdown.append({
            'exam_id': exam_stat['exam__id'],
            'exam_title': exam_stat['exam__title'],
            'total_sessions': exam_stat['total_sessions'],
            'unique_candidates': exam_stat['unique_candidates'],
            'completed_sessions': exam_stat['completed_sessions'],
            'completion_rate': round(completion_rate, 2),
            'avg_score': round(exam_stat['avg_score'] or 0, 2),
            'total_incidents': exam_stat['incidents_count'] or 0,
        })
    
    # User role breakdown
    role_stats = User.objects.values('role').annotate(
        count=Count('id'),
        verified_count=Count('id', filter=Q(is_verified=True)),
        recent_logins=Count('id', filter=Q(last_login__gte=time_filter))
    ).order_by('role')
    
    role_breakdown = []
    for role_stat in role_stats:
        verification_rate = 0
        if role_stat['count'] > 0:
            verification_rate = (role_stat['verified_count'] / role_stat['count']) * 100
        
        role_breakdown.append({
            'role': role_stat['role'],
            'total_users': role_stat['count'],
            'verified_users': role_stat['verified_count'],
            'verification_rate': round(verification_rate, 2),
            'recent_logins': role_stat['recent_logins'],
        })
    
    # Time zone distribution (based on candidate location data)
    timezone_stats = sessions_query.exclude(
        location_data={}
    ).values(
        'location_data__timezone'
    ).annotate(
        count=Count('id')
    ).order_by('-count')[:10]  # Top 10 timezones
    
    breakdown_data = {
        'country_breakdown': country_breakdown,
        'exam_breakdown': exam_breakdown,
        'role_breakdown': role_breakdown,
        'timezone_distribution': list(timezone_stats),
        'summary': {
            'total_countries': len([c for c in country_breakdown if c['country'] != 'Unknown']),
            'total_exams': len(exam_breakdown),
            'most_active_country': country_breakdown[0]['country'] if country_breakdown else None,
            'most_popular_exam': exam_breakdown[0]['exam_title'] if exam_breakdown else None,
        },
        'time_range': time_range,
        'last_updated': now.isoformat(),
    }
    
    return Response(breakdown_data, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAdminUser])
def completion_rate_analytics(request):
    """
    Get detailed completion rate and score distribution analytics.
    Requirements: 6.4, 6.5
    """
    # Get query parameters
    exam_id = request.GET.get('exam_id')
    time_range = request.GET.get('time_range', '30d')
    group_by = request.GET.get('group_by', 'day')  # day, week, month
    
    # Calculate time filter
    now = timezone.now()
    if time_range == '7d':
        time_filter = now - timedelta(days=7)
        periods = 7
        period_delta = timedelta(days=1)
    elif time_range == '30d':
        time_filter = now - timedelta(days=30)
        periods = 30
        period_delta = timedelta(days=1)
    elif time_range == '90d':
        time_filter = now - timedelta(days=90)
        periods = 13  # ~13 weeks
        period_delta = timedelta(weeks=1)
    else:
        time_filter = now - timedelta(days=30)
        periods = 30
        period_delta = timedelta(days=1)
    
    # Base queryset
    sessions_query = ExamSession.objects.filter(created_at__gte=time_filter)
    if exam_id:
        sessions_query = sessions_query.filter(exam_id=exam_id)
    
    # Time-based completion rate trends
    completion_trends = []
    for i in range(periods):
        period_start = time_filter + (period_delta * i)
        period_end = period_start + period_delta
        
        period_sessions = sessions_query.filter(
            created_at__gte=period_start,
            created_at__lt=period_end
        )
        
        total_sessions = period_sessions.count()
        completed_sessions = period_sessions.filter(
            status__in=['submitted', 'auto_submitted']
        ).count()
        
        completion_rate = (completed_sessions / total_sessions) * 100 if total_sessions > 0 else 0
        
        # Average score for completed sessions
        avg_score = ExamResult.objects.filter(
            exam_session__in=period_sessions.filter(status__in=['submitted', 'auto_submitted'])
        ).aggregate(avg=Avg('percentage'))['avg'] or 0
        
        completion_trends.append({
            'period': period_start.strftime('%Y-%m-%d' if group_by == 'day' else '%Y-W%U'),
            'total_sessions': total_sessions,
            'completed_sessions': completed_sessions,
            'completion_rate': round(completion_rate, 2),
            'avg_score': round(avg_score, 2),
        })
    
    # Completion rate by exam duration
    duration_ranges = [
        ('0-30 min', Q(exam__duration_minutes__lte=30)),
        ('31-60 min', Q(exam__duration_minutes__gt=30, exam__duration_minutes__lte=60)),
        ('61-120 min', Q(exam__duration_minutes__gt=60, exam__duration_minutes__lte=120)),
        ('120+ min', Q(exam__duration_minutes__gt=120)),
    ]
    
    duration_completion = []
    for range_label, range_filter in duration_ranges:
        range_sessions = sessions_query.filter(range_filter)
        total = range_sessions.count()
        completed = range_sessions.filter(status__in=['submitted', 'auto_submitted']).count()
        rate = (completed / total) * 100 if total > 0 else 0
        
        duration_completion.append({
            'duration_range': range_label,
            'total_sessions': total,
            'completed_sessions': completed,
            'completion_rate': round(rate, 2),
        })
    
    # Completion rate by proctoring incidents
    incident_ranges = [
        ('No incidents', Q(proctoring_session__incidents_count=0)),
        ('1-3 incidents', Q(proctoring_session__incidents_count__gte=1, proctoring_session__incidents_count__lte=3)),
        ('4-10 incidents', Q(proctoring_session__incidents_count__gte=4, proctoring_session__incidents_count__lte=10)),
        ('10+ incidents', Q(proctoring_session__incidents_count__gt=10)),
    ]
    
    incident_completion = []
    for range_label, range_filter in incident_ranges:
        range_sessions = sessions_query.filter(range_filter)
        total = range_sessions.count()
        completed = range_sessions.filter(status__in=['submitted', 'auto_submitted']).count()
        rate = (completed / total) * 100 if total > 0 else 0
        
        incident_completion.append({
            'incident_range': range_label,
            'total_sessions': total,
            'completed_sessions': completed,
            'completion_rate': round(rate, 2),
        })
    
    # Score distribution over time
    score_trends = []
    for grade in ['A+', 'A', 'B+', 'B', 'C+', 'C', 'D', 'F']:
        grade_count = ExamResult.objects.filter(
            exam_session__in=sessions_query,
            grade=grade
        ).count()
        
        score_trends.append({
            'grade': grade,
            'count': grade_count,
        })
    
    analytics_data = {
        'completion_trends': completion_trends,
        'duration_analysis': duration_completion,
        'incident_impact': incident_completion,
        'score_distribution': score_trends,
        'summary': {
            'overall_completion_rate': round(
                (sessions_query.filter(status__in=['submitted', 'auto_submitted']).count() / 
                 sessions_query.count()) * 100, 2
            ) if sessions_query.count() > 0 else 0,
            'total_sessions_analyzed': sessions_query.count(),
            'time_range': time_range,
            'group_by': group_by,
        },
        'last_updated': now.isoformat(),
    }
    
    return Response(analytics_data, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAdminUser])
def generate_custom_report(request):
    """
    Generate custom reports with date ranges and filters.
    Requirements: 6.4, 6.5
    """
    # Get request parameters
    report_type = request.data.get('report_type', 'summary')  # summary, detailed, analytics
    start_date = request.data.get('start_date')
    end_date = request.data.get('end_date')
    exam_ids = request.data.get('exam_ids', [])
    include_incidents = request.data.get('include_incidents', False)
    include_scores = request.data.get('include_scores', True)
    format_type = request.data.get('format', 'json')  # json, csv
    
    # Validate dates
    try:
        if start_date:
            start_date = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
        if end_date:
            end_date = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
    except ValueError:
        return Response(
            {'error': 'Invalid date format. Use ISO format (YYYY-MM-DDTHH:MM:SS)'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    # Default to last 30 days if no dates provided
    if not start_date:
        start_date = timezone.now() - timedelta(days=30)
    if not end_date:
        end_date = timezone.now()
    
    # Build queryset
    sessions_query = ExamSession.objects.filter(
        created_at__gte=start_date,
        created_at__lte=end_date
    )
    
    if exam_ids:
        sessions_query = sessions_query.filter(exam_id__in=exam_ids)
    
    # Generate report data based on type
    if report_type == 'summary':
        report_data = generate_summary_report(sessions_query, include_incidents, include_scores)
    elif report_type == 'detailed':
        report_data = generate_detailed_report(sessions_query, include_incidents, include_scores)
    elif report_type == 'analytics':
        report_data = generate_analytics_report(sessions_query, include_incidents, include_scores)
    else:
        return Response(
            {'error': 'Invalid report type. Must be summary, detailed, or analytics'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    # Add metadata
    report_data['metadata'] = {
        'report_type': report_type,
        'start_date': start_date.isoformat(),
        'end_date': end_date.isoformat(),
        'exam_ids': exam_ids,
        'include_incidents': include_incidents,
        'include_scores': include_scores,
        'generated_at': timezone.now().isoformat(),
        'generated_by': request.user.username,
        'total_sessions': sessions_query.count(),
    }
    
    return Response(report_data, status=status.HTTP_200_OK)


def generate_summary_report(sessions_query, include_incidents, include_scores):
    """Generate summary report data."""
    total_sessions = sessions_query.count()
    completed_sessions = sessions_query.filter(status__in=['submitted', 'auto_submitted']).count()
    
    data = {
        'summary': {
            'total_sessions': total_sessions,
            'completed_sessions': completed_sessions,
            'completion_rate': round((completed_sessions / total_sessions) * 100, 2) if total_sessions > 0 else 0,
        },
        'by_exam': list(sessions_query.values('exam__title').annotate(
            sessions=Count('id'),
            completed=Count('id', filter=Q(status__in=['submitted', 'auto_submitted']))
        )),
        'by_country': list(sessions_query.values('candidate__country').annotate(
            sessions=Count('id'),
            candidates=Count('candidate', distinct=True)
        ).order_by('-sessions')[:10]),
    }
    
    if include_scores:
        results = ExamResult.objects.filter(exam_session__in=sessions_query)
        data['score_summary'] = {
            'avg_score': round(results.aggregate(avg=Avg('percentage'))['avg'] or 0, 2),
            'grade_distribution': list(results.values('grade').annotate(count=Count('id'))),
        }
    
    if include_incidents:
        incidents = ProctoringIncident.objects.filter(
            proctoring_session__exam_session__in=sessions_query
        )
        data['incident_summary'] = {
            'total_incidents': incidents.count(),
            'by_severity': list(incidents.values('severity').annotate(count=Count('id'))),
        }
    
    return data


def generate_detailed_report(sessions_query, include_incidents, include_scores):
    """Generate detailed report data."""
    sessions_data = []
    
    for session in sessions_query.select_related('candidate', 'exam', 'result'):
        session_data = {
            'session_id': session.id,
            'candidate': {
                'username': session.candidate.username,
                'country': getattr(session.candidate, 'country', ''),
            },
            'exam': {
                'title': session.exam.title,
                'duration_minutes': session.exam.duration_minutes,
            },
            'status': session.status,
            'start_time': session.start_time.isoformat() if session.start_time else None,
            'end_time': session.end_time.isoformat() if session.end_time else None,
        }
        
        if include_scores and hasattr(session, 'result'):
            session_data['result'] = {
                'total_score': float(session.result.total_score),
                'percentage': float(session.result.percentage),
                'grade': session.result.grade,
            }
        
        if include_incidents and hasattr(session, 'proctoring_session'):
            session_data['incidents'] = session.proctoring_session.incidents_count
        
        sessions_data.append(session_data)
    
    return {'sessions': sessions_data}


def generate_analytics_report(sessions_query, include_incidents, include_scores):
    """Generate analytics report data."""
    data = {
        'time_analysis': {},
        'performance_analysis': {},
    }
    
    # Time-based analysis
    daily_stats = []
    start_date = sessions_query.aggregate(min_date=Min('created_at'))['min_date']
    if start_date:
        current_date = start_date.date()
        end_date = timezone.now().date()
        
        while current_date <= end_date:
            day_sessions = sessions_query.filter(created_at__date=current_date)
            daily_stats.append({
                'date': current_date.isoformat(),
                'sessions': day_sessions.count(),
                'completed': day_sessions.filter(status__in=['submitted', 'auto_submitted']).count(),
            })
            current_date += timedelta(days=1)
    
    data['time_analysis']['daily_trends'] = daily_stats
    
    if include_scores:
        results = ExamResult.objects.filter(exam_session__in=sessions_query)
        data['performance_analysis'] = {
            'score_statistics': {
                'mean': round(results.aggregate(avg=Avg('percentage'))['avg'] or 0, 2),
                'median': calculate_median_score(results),
                'std_dev': calculate_score_std_dev(results),
            },
            'grade_trends': list(results.values('grade').annotate(count=Count('id'))),
        }
    
    return data


def calculate_median_score(results_queryset):
    """Calculate median score from results."""
    scores = list(results_queryset.values_list('percentage', flat=True).order_by('percentage'))
    if not scores:
        return 0
    
    n = len(scores)
    if n % 2 == 0:
        return round((scores[n//2 - 1] + scores[n//2]) / 2, 2)
    else:
        return round(scores[n//2], 2)


def calculate_score_std_dev(results_queryset):
    """Calculate standard deviation of scores."""
    scores = list(results_queryset.values_list('percentage', flat=True))
    if len(scores) < 2:
        return 0
    
    mean = sum(scores) / len(scores)
    variance = sum((score - mean) ** 2 for score in scores) / len(scores)
    return round(variance ** 0.5, 2)