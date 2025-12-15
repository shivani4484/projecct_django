"""
Dashboard views for different user roles.
"""

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.utils import timezone
from datetime import timedelta

from .permissions import IsAdminUser, IsExaminerUser, IsCandidateUser

User = get_user_model()


@api_view(['GET'])
@permission_classes([IsAdminUser])
def admin_dashboard(request):
    """
    Dashboard view for admin users.
    """
    # Get basic statistics
    total_users = User.objects.count()
    total_admins = User.objects.filter(role='admin').count()
    total_examiners = User.objects.filter(role='examiner').count()
    total_candidates = User.objects.filter(role='candidate').count()
    verified_users = User.objects.filter(is_verified=True).count()
    
    # Recent registrations (last 7 days)
    week_ago = timezone.now() - timedelta(days=7)
    recent_registrations = User.objects.filter(date_joined__gte=week_ago).count()
    
    # TODO: Add exam statistics when exam models are created
    # total_exams = Exam.objects.count()
    # active_exams = Exam.objects.filter(status='active').count()
    # completed_exams = Exam.objects.filter(status='completed').count()
    
    dashboard_data = {
        'user_statistics': {
            'total_users': total_users,
            'total_admins': total_admins,
            'total_examiners': total_examiners,
            'total_candidates': total_candidates,
            'verified_users': verified_users,
            'recent_registrations': recent_registrations,
        },
        'exam_statistics': {
            'total_exams': 0,  # Will be updated when exam models are created
            'active_exams': 0,
            'completed_exams': 0,
            'scheduled_exams': 0,
        },
        'system_health': {
            'status': 'operational',
            'last_updated': timezone.now().isoformat(),
        }
    }
    
    return Response(dashboard_data, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsExaminerUser])
def examiner_dashboard(request):
    """
    Dashboard view for examiner users.
    """
    examiner = request.user
    
    # TODO: Add exam-related statistics when exam models are created
    # my_exams = Exam.objects.filter(created_by=examiner).count()
    # active_exams = Exam.objects.filter(created_by=examiner, status='active').count()
    # pending_evaluations = ExamSession.objects.filter(
    #     exam__created_by=examiner,
    #     status='completed',
    #     is_evaluated=False
    # ).count()
    
    dashboard_data = {
        'exam_statistics': {
            'my_exams': 0,  # Will be updated when exam models are created
            'active_exams': 0,
            'scheduled_exams': 0,
            'completed_exams': 0,
        },
        'evaluation_statistics': {
            'pending_evaluations': 0,
            'completed_evaluations': 0,
            'total_candidates': 0,
        },
        'recent_activity': {
            'last_exam_created': None,
            'last_evaluation_completed': None,
        }
    }
    
    return Response(dashboard_data, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsCandidateUser])
def candidate_dashboard(request):
    """
    Dashboard view for candidate users.
    """
    candidate = request.user
    
    # TODO: Add exam-related statistics when exam models are created
    # available_exams = Exam.objects.filter(
    #     status='active',
    #     start_time__lte=timezone.now(),
    #     end_time__gte=timezone.now()
    # ).count()
    # 
    # my_exam_sessions = ExamSession.objects.filter(candidate=candidate)
    # completed_exams = my_exam_sessions.filter(status='completed').count()
    # upcoming_exams = my_exam_sessions.filter(status='scheduled').count()
    # in_progress_exams = my_exam_sessions.filter(status='in_progress').count()
    
    dashboard_data = {
        'exam_statistics': {
            'available_exams': 0,  # Will be updated when exam models are created
            'completed_exams': 0,
            'upcoming_exams': 0,
            'in_progress_exams': 0,
        },
        'performance_statistics': {
            'average_score': 0,
            'best_score': 0,
            'total_attempts': 0,
            'pass_rate': 0,
        },
        'account_status': {
            'is_verified': candidate.is_verified,
            'profile_completion': calculate_profile_completion(candidate),
            'last_login': candidate.last_login.isoformat() if candidate.last_login else None,
        }
    }
    
    return Response(dashboard_data, status=status.HTTP_200_OK)


def calculate_profile_completion(user):
    """
    Calculate profile completion percentage.
    """
    fields_to_check = [
        'first_name', 'last_name', 'email', 'phone_number', 'country'
    ]
    
    completed_fields = 0
    total_fields = len(fields_to_check)
    
    for field in fields_to_check:
        if getattr(user, field, None):
            completed_fields += 1
    
    return round((completed_fields / total_fields) * 100, 2)


@api_view(['GET'])
@permission_classes([IsAdminUser])
def system_statistics(request):
    """
    Get detailed system statistics for admin users.
    """
    # User statistics by role
    user_stats = User.objects.values('role').annotate(count=Count('id'))
    
    # User registration trends (last 30 days)
    thirty_days_ago = timezone.now() - timedelta(days=30)
    daily_registrations = []
    
    for i in range(30):
        date = thirty_days_ago + timedelta(days=i)
        count = User.objects.filter(
            date_joined__date=date.date()
        ).count()
        daily_registrations.append({
            'date': date.date().isoformat(),
            'count': count
        })
    
    # Verification statistics
    verification_stats = {
        'verified_users': User.objects.filter(is_verified=True).count(),
        'unverified_users': User.objects.filter(is_verified=False).count(),
        'verification_rate': 0
    }
    
    total_users = User.objects.count()
    if total_users > 0:
        verification_stats['verification_rate'] = round(
            (verification_stats['verified_users'] / total_users) * 100, 2
        )
    
    statistics_data = {
        'user_statistics': {
            'by_role': list(user_stats),
            'daily_registrations': daily_registrations,
            'verification_stats': verification_stats,
        },
        'system_metrics': {
            'total_users': total_users,
            'active_users_today': User.objects.filter(
                last_login__date=timezone.now().date()
            ).count(),
            'new_users_today': User.objects.filter(
                date_joined__date=timezone.now().date()
            ).count(),
        }
    }
    
    return Response(statistics_data, status=status.HTTP_200_OK)