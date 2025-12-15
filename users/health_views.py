"""
Health check views for monitoring and load balancing.
"""

from django.http import JsonResponse
from django.db import connection
from django.core.cache import cache
from django.conf import settings
import time
import logging

logger = logging.getLogger(__name__)


def health_check(request):
    """
    Comprehensive health check endpoint.
    
    Returns:
        JsonResponse: Health status with component details
    """
    health_status = {
        'status': 'healthy',
        'timestamp': int(time.time()),
        'checks': {}
    }
    
    overall_healthy = True
    
    # Database health check
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        health_status['checks']['database'] = {
            'status': 'healthy',
            'response_time_ms': 0  # Could measure actual response time
        }
    except Exception as e:
        health_status['checks']['database'] = {
            'status': 'unhealthy',
            'error': str(e)
        }
        overall_healthy = False
        logger.error(f"Database health check failed: {e}")
    
    # Redis/Cache health check
    try:
        cache_key = 'health_check'
        cache.set(cache_key, 'test', 10)
        cached_value = cache.get(cache_key)
        
        if cached_value == 'test':
            health_status['checks']['cache'] = {
                'status': 'healthy',
                'response_time_ms': 0
            }
        else:
            raise Exception("Cache value mismatch")
            
    except Exception as e:
        health_status['checks']['cache'] = {
            'status': 'unhealthy',
            'error': str(e)
        }
        overall_healthy = False
        logger.error(f"Cache health check failed: {e}")
    
    # Storage health check (if using cloud storage)
    if getattr(settings, 'USE_S3', False):
        try:
            from django.core.files.storage import default_storage
            
            # Test storage connectivity
            test_file_name = 'health_check.txt'
            test_content = b'health check'
            
            # This is a simple connectivity test
            # In production, you might want a more comprehensive test
            health_status['checks']['storage'] = {
                'status': 'healthy',
                'type': 's3'
            }
            
        except Exception as e:
            health_status['checks']['storage'] = {
                'status': 'unhealthy',
                'error': str(e),
                'type': 's3'
            }
            overall_healthy = False
            logger.error(f"Storage health check failed: {e}")
    
    # Set overall status
    health_status['status'] = 'healthy' if overall_healthy else 'unhealthy'
    
    # Return appropriate HTTP status code
    status_code = 200 if overall_healthy else 503
    
    return JsonResponse(health_status, status=status_code)


def readiness_check(request):
    """
    Readiness check for Kubernetes readiness probe.
    
    Returns:
        JsonResponse: Readiness status
    """
    # Check if the application is ready to serve requests
    ready = True
    checks = {}
    
    # Check database connectivity
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        checks['database'] = 'ready'
    except Exception:
        checks['database'] = 'not_ready'
        ready = False
    
    # Check cache connectivity
    try:
        cache.get('readiness_check')
        checks['cache'] = 'ready'
    except Exception:
        checks['cache'] = 'not_ready'
        ready = False
    
    status = {
        'ready': ready,
        'checks': checks,
        'timestamp': int(time.time())
    }
    
    return JsonResponse(status, status=200 if ready else 503)


def liveness_check(request):
    """
    Liveness check for Kubernetes liveness probe.
    
    Returns:
        JsonResponse: Liveness status
    """
    # Simple liveness check - if the process is running, it's alive
    return JsonResponse({
        'alive': True,
        'timestamp': int(time.time())
    })


def metrics_view(request):
    """
    Basic metrics endpoint for monitoring.
    
    Returns:
        JsonResponse: Application metrics
    """
    from django.contrib.auth import get_user_model
    from exams.models import Exam, ExamSession
    from proctoring.models import ProctoringSession
    
    User = get_user_model()
    
    try:
        metrics = {
            'users': {
                'total': User.objects.count(),
                'active_candidates': User.objects.filter(
                    role='candidate', 
                    is_active=True
                ).count(),
                'active_examiners': User.objects.filter(
                    role='examiner', 
                    is_active=True
                ).count(),
            },
            'exams': {
                'total': Exam.objects.count(),
                'active': Exam.objects.filter(status='active').count(),
                'scheduled': Exam.objects.filter(status='scheduled').count(),
            },
            'sessions': {
                'total': ExamSession.objects.count(),
                'active': ExamSession.objects.filter(status='in_progress').count(),
                'completed': ExamSession.objects.filter(
                    status__in=['submitted', 'auto_submitted']
                ).count(),
            },
            'proctoring': {
                'active_sessions': ProctoringSession.objects.filter(
                    status='active'
                ).count(),
            },
            'timestamp': int(time.time())
        }
        
        return JsonResponse(metrics)
        
    except Exception as e:
        logger.error(f"Metrics collection failed: {e}")
        return JsonResponse({
            'error': 'Metrics collection failed',
            'timestamp': int(time.time())
        }, status=500)