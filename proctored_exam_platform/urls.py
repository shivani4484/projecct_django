"""
URL configuration for proctored_exam_platform project.
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.shortcuts import render
from rest_framework.routers import DefaultRouter
from users.health_views import health_check, readiness_check, liveness_check, metrics_view
from users.home_views import home_view, api_root_view
from users.web_views import register_view, login_view, logout_view, dashboard_view, profile_view, admin_dashboard_view

# API Router
router = DefaultRouter()

urlpatterns = [
    # Home page
    path('', home_view, name='home'),
    path('guide/', lambda request: render(request, 'navigation_guide.html'), name='navigation_guide'),
    path('links/', lambda request: render(request, 'quick_links.html'), name='quick_links'),
    path('welcome/', lambda request: render(request, 'welcome.html'), name='welcome'),
    path('start/', lambda request: render(request, 'getting_started.html'), name='getting_started'),
    
    # Web-based authentication
    path('register/', register_view, name='register'),
    path('login/', login_view, name='login'),
    path('logout/', logout_view, name='logout'),
    path('dashboard/', dashboard_view, name='dashboard'),
    path('profile/', profile_view, name='profile'),
    path('admin-dashboard/', admin_dashboard_view, name='admin_dashboard'),
    
    # Admin
    path('admin/', admin.site.urls),
    
    # Health check endpoints
    path('health/', health_check, name='health_check'),
    path('ready/', readiness_check, name='readiness_check'),
    path('alive/', liveness_check, name='liveness_check'),
    path('metrics/', metrics_view, name='metrics'),
    
    # Web-based exam management
    path('exams/', include('exams.web_urls')),
    
    # Web-based proctoring management
    path('proctoring/', include('proctoring.urls')),
    
    # API endpoints
    path('api/v1/', api_root_view, name='api_root'),
    path('api/v1/auth/', include('users.urls')),
    path('api/v1/exams/', include('exams.urls')),
    path('api/v1/proctoring/', include('proctoring.urls')),
    path('api/v1/evaluation/', include('evaluation.urls')),
    
    # API Authentication
    path('api-auth/', include('rest_framework.urls')),
]

# Serve media files in development
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
