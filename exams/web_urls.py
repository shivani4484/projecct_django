"""
URL patterns for exam web views.
"""

from django.urls import path
from . import web_views

app_name = 'exams_web'

urlpatterns = [
    # Exam management
    path('', web_views.exam_list_view, name='exam_list'),
    path('dashboard/', web_views.exam_dashboard_view, name='exam_dashboard'),
    path('create/', web_views.exam_create_view, name='exam_create'),
    path('<int:exam_id>/', web_views.exam_detail_view, name='exam_detail'),
    path('<int:exam_id>/take/', web_views.exam_take_view, name='exam_take'),
    path('session/<int:session_id>/', web_views.exam_session_view, name='exam_session'),
    path('results/<int:session_id>/', web_views.exam_results_view, name='exam_results'),
    
    # API endpoints
    path('api/list/', web_views.exam_list_api, name='exam_list_api'),
]