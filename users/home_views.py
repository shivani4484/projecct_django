"""
Home page views for the Proctored Exam Platform.
"""

from django.http import JsonResponse
from django.shortcuts import render
from django.conf import settings
import time


def home_view(request):
    """
    Home page view that provides platform information and available endpoints.
    """
    platform_info = {
        'name': 'Proctored Exam Platform',
        'version': '1.0.0',
        'status': 'running',
        'timestamp': int(time.time()),
        'debug_mode': settings.DEBUG,
        'endpoints': {
            'admin': '/admin/',
            'health': '/health/',
            'metrics': '/metrics/',
            'api': {
                'base': '/api/v1/',
                'auth': '/api/v1/auth/',
                'exams': '/api/v1/exams/',
                'proctoring': '/api/v1/proctoring/',
                'evaluation': '/api/v1/evaluation/',
            }
        },
        'documentation': {
            'api_docs': '/api/v1/docs/',
            'admin_guide': '/admin/',
            'health_check': '/health/',
        }
    }
    
    # Return JSON response for API clients
    if request.headers.get('Accept') == 'application/json' or request.GET.get('format') == 'json':
        return JsonResponse(platform_info)
    
    # Return HTML response for browsers
    return render(request, 'home.html', {'platform_info': platform_info})


def api_root_view(request):
    """
    API root view that provides information about available API endpoints.
    """
    api_info = {
        'message': 'Welcome to the Proctored Exam Platform API',
        'version': 'v1',
        'endpoints': {
            'authentication': {
                'login': '/api/v1/auth/login/',
                'register': '/api/v1/auth/register/',
                'profile': '/api/v1/auth/profile/',
                'logout': '/api/v1/auth/logout/',
            },
            'exams': {
                'list': '/api/v1/exams/',
                'create': '/api/v1/exams/',
                'detail': '/api/v1/exams/{id}/',
                'start': '/api/v1/exams/{id}/start/',
                'submit': '/api/v1/exams/{id}/submit/',
            },
            'proctoring': {
                'sessions': '/api/v1/proctoring/sessions/',
                'incidents': '/api/v1/proctoring/incidents/',
                'monitoring': '/api/v1/proctoring/monitoring/',
            },
            'evaluation': {
                'results': '/api/v1/evaluation/results/',
                'grading': '/api/v1/evaluation/grading/',
                'reports': '/api/v1/evaluation/reports/',
            }
        },
        'documentation': {
            'health_check': '/health/',
            'metrics': '/metrics/',
            'admin': '/admin/',
        }
    }
    
    return JsonResponse(api_info)