"""
URL configuration for users app.
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    UserRegistrationView,
    VerifyRegistrationView,
    LoginView,
    VerifyLoginView,
    ResendOTPView,
    UserProfileView,
    ChangePasswordView,
    PasswordResetView,
    PasswordResetConfirmView,
    logout_view
)
from .dashboard_views import (
    admin_dashboard,
    examiner_dashboard,
    candidate_dashboard,
    system_statistics
)
from .admin_monitoring_views import (
    active_exam_sessions,
    exam_monitoring_dashboard,
    live_proctoring_feeds,
    session_statistics
)
from .incident_management_views import (
    incident_dashboard,
    review_incident,
    bulk_review_incidents,
    alert_dashboard,
    acknowledge_alert,
    resolve_alert,
    dismiss_alert,
    bulk_alert_action,
    incident_review_workflow
)
from .analytics_dashboard_views import (
    performance_analytics,
    candidate_breakdowns,
    completion_rate_analytics,
    generate_custom_report
)
from .verification_views import (
    IdentityVerificationView,
    LocationVerificationView,
    SecureLinkView,
    VerificationStatusView,
    VerificationBypassView,
    validate_secure_link,
    verification_reports
)

app_name = 'users'

router = DefaultRouter()

urlpatterns = [
    path('', include(router.urls)),
    
    # Authentication endpoints
    path('register/', UserRegistrationView.as_view(), name='register'),
    path('verify-registration/', VerifyRegistrationView.as_view(), name='verify-registration'),
    path('login/', LoginView.as_view(), name='login'),
    path('verify-login/', VerifyLoginView.as_view(), name='verify-login'),
    path('logout/', logout_view, name='logout'),
    path('resend-otp/', ResendOTPView.as_view(), name='resend-otp'),
    
    # Profile management
    path('profile/', UserProfileView.as_view(), name='profile'),
    path('change-password/', ChangePasswordView.as_view(), name='change-password'),
    
    # Password reset
    path('password-reset/', PasswordResetView.as_view(), name='password-reset'),
    path('password-reset-confirm/', PasswordResetConfirmView.as_view(), name='password-reset-confirm'),
    
    # JWT token refresh
    path('token/refresh/', TokenRefreshView.as_view(), name='token-refresh'),
    
    # Dashboard endpoints
    path('dashboard/admin/', admin_dashboard, name='admin-dashboard'),
    path('dashboard/examiner/', examiner_dashboard, name='examiner-dashboard'),
    path('dashboard/candidate/', candidate_dashboard, name='candidate-dashboard'),
    path('dashboard/statistics/', system_statistics, name='system-statistics'),
    
    # Admin monitoring endpoints
    path('admin/monitoring/active-sessions/', active_exam_sessions, name='active-exam-sessions'),
    path('admin/monitoring/dashboard/', exam_monitoring_dashboard, name='exam-monitoring-dashboard'),
    path('admin/monitoring/live-feeds/', live_proctoring_feeds, name='live-proctoring-feeds'),
    path('admin/monitoring/session-stats/', session_statistics, name='session-statistics'),
    
    # Incident management endpoints
    path('admin/incidents/dashboard/', incident_dashboard, name='incident-dashboard'),
    path('admin/incidents/<int:incident_id>/review/', review_incident, name='review-incident'),
    path('admin/incidents/bulk-review/', bulk_review_incidents, name='bulk-review-incidents'),
    path('admin/incidents/workflow/', incident_review_workflow, name='incident-review-workflow'),
    
    # Alert management endpoints
    path('admin/alerts/dashboard/', alert_dashboard, name='alert-dashboard'),
    path('admin/alerts/<int:alert_id>/acknowledge/', acknowledge_alert, name='acknowledge-alert'),
    path('admin/alerts/<int:alert_id>/resolve/', resolve_alert, name='resolve-alert'),
    path('admin/alerts/<int:alert_id>/dismiss/', dismiss_alert, name='dismiss-alert'),
    path('admin/alerts/bulk-action/', bulk_alert_action, name='bulk-alert-action'),
    
    # Analytics and reporting endpoints
    path('admin/analytics/performance/', performance_analytics, name='performance-analytics'),
    path('admin/analytics/breakdowns/', candidate_breakdowns, name='candidate-breakdowns'),
    path('admin/analytics/completion-rates/', completion_rate_analytics, name='completion-rate-analytics'),
    path('admin/reports/generate/', generate_custom_report, name='generate-custom-report'),
    
    # Verification endpoints
    path('verification/identity/', IdentityVerificationView.as_view(), name='identity-verification'),
    path('verification/location/', LocationVerificationView.as_view(), name='location-verification'),
    path('verification/secure-link/', SecureLinkView.as_view(), name='secure-link'),
    path('verification/validate-link/', validate_secure_link, name='validate-secure-link'),
    path('verification/status/', VerificationStatusView.as_view(), name='verification-status'),
    path('verification/bypass/', VerificationBypassView.as_view(), name='verification-bypass'),
    path('verification/reports/', verification_reports, name='verification-reports'),
]