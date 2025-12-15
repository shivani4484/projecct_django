"""
Admin configuration for users app.
"""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.utils.translation import gettext_lazy as _
from .models import CustomUser, OTPVerification, IdentityVerification, LocationVerification


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    """
    Admin interface for CustomUser model.
    """
    
    list_display = (
        'username', 'email', 'first_name', 'last_name', 
        'role', 'is_verified', 'is_active', 'date_joined'
    )
    
    list_filter = (
        'role', 'is_verified', 'is_active', 'is_staff', 
        'is_superuser', 'date_joined', 'country'
    )
    
    search_fields = ('username', 'first_name', 'last_name', 'email', 'phone_number')
    
    ordering = ('-date_joined',)
    
    filter_horizontal = ('groups', 'user_permissions')
    
    fieldsets = (
        (None, {'fields': ('username', 'password')}),
        (_('Personal info'), {
            'fields': ('first_name', 'last_name', 'email', 'phone_number', 'country', 'timezone')
        }),
        (_('Role & Verification'), {
            'fields': ('role', 'is_verified')
        }),
        (_('Permissions'), {
            'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions'),
        }),
        (_('Important dates'), {'fields': ('last_login', 'date_joined')}),
    )
    
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('username', 'email', 'password1', 'password2', 'role'),
        }),
    )
    
    readonly_fields = ('date_joined', 'last_login')
    
    def get_queryset(self, request):
        """Optimize queryset for admin list view."""
        return super().get_queryset(request).select_related()


@admin.register(OTPVerification)
class OTPVerificationAdmin(admin.ModelAdmin):
    """
    Admin interface for OTP Verification model.
    """
    
    list_display = (
        'user', 'purpose', 'otp_code', 'is_used', 
        'is_expired', 'created_at', 'expires_at'
    )
    
    list_filter = ('purpose', 'is_used', 'created_at')
    
    search_fields = ('user__username', 'user__email', 'otp_code')
    
    ordering = ('-created_at',)
    
    readonly_fields = ('created_at', 'is_expired', 'is_valid')
    
    def is_expired(self, obj):
        """Display if OTP is expired."""
        return obj.is_expired
    is_expired.boolean = True
    is_expired.short_description = 'Expired'
    
    def get_queryset(self, request):
        """Optimize queryset for admin list view."""
        return super().get_queryset(request).select_related('user')


@admin.register(IdentityVerification)
class IdentityVerificationAdmin(admin.ModelAdmin):
    """
    Admin interface for Identity Verification model.
    """
    
    list_display = (
        'user', 'status', 'face_match_score', 'document_quality_score',
        'verification_attempts', 'verified_at', 'created_at'
    )
    
    list_filter = ('status', 'verified_at', 'created_at')
    
    search_fields = ('user__username', 'user__email', 'failure_reason')
    
    ordering = ('-created_at',)
    
    readonly_fields = (
        'face_match_score', 'document_quality_score', 'verification_attempts',
        'created_at', 'updated_at', 'is_verified', 'can_retry'
    )
    
    fieldsets = (
        ('User Information', {
            'fields': ('user', 'status', 'verified_by')
        }),
        ('Verification Results', {
            'fields': (
                'face_match_score', 'face_match_threshold', 'document_quality_score',
                'verification_attempts', 'is_verified', 'can_retry'
            )
        }),
        ('Documents', {
            'fields': ('id_document', 'live_photo')
        }),
        ('Failure Information', {
            'fields': ('failure_reason',)
        }),
        ('Timestamps', {
            'fields': ('verified_at', 'created_at', 'updated_at')
        }),
    )
    
    def is_verified(self, obj):
        """Display if identity is verified."""
        return obj.is_verified
    is_verified.boolean = True
    is_verified.short_description = 'Verified'
    
    def can_retry(self, obj):
        """Display if verification can be retried."""
        return obj.can_retry
    can_retry.boolean = True
    can_retry.short_description = 'Can Retry'
    
    def get_queryset(self, request):
        """Optimize queryset for admin list view."""
        return super().get_queryset(request).select_related('user', 'verified_by')


@admin.register(LocationVerification)
class LocationVerificationAdmin(admin.ModelAdmin):
    """
    Admin interface for Location Verification model.
    """
    
    list_display = (
        'user', 'status', 'country_name', 'city', 'ip_address',
        'is_location_valid', 'verified_at', 'created_at'
    )
    
    list_filter = ('status', 'is_location_valid', 'country_code', 'verified_at', 'created_at')
    
    search_fields = (
        'user__username', 'user__email', 'ip_address', 
        'country_name', 'city', 'failure_reason'
    )
    
    ordering = ('-created_at',)
    
    readonly_fields = (
        'ip_address', 'country_code', 'country_name', 'city',
        'latitude', 'longitude', 'created_at', 'updated_at',
        'is_verified', 'is_token_valid'
    )
    
    fieldsets = (
        ('User Information', {
            'fields': ('user', 'status', 'is_location_valid')
        }),
        ('Location Data', {
            'fields': (
                'ip_address', 'country_code', 'country_name', 'city',
                'latitude', 'longitude'
            )
        }),
        ('Validation', {
            'fields': ('expected_country_codes', 'is_verified')
        }),
        ('Secure Access', {
            'fields': ('secure_token', 'token_expires_at', 'is_token_valid')
        }),
        ('Failure Information', {
            'fields': ('failure_reason',)
        }),
        ('Timestamps', {
            'fields': ('verified_at', 'created_at', 'updated_at')
        }),
    )
    
    def is_verified(self, obj):
        """Display if location is verified."""
        return obj.is_verified
    is_verified.boolean = True
    is_verified.short_description = 'Verified'
    
    def is_token_valid(self, obj):
        """Display if secure token is valid."""
        return obj.is_token_valid
    is_token_valid.boolean = True
    is_token_valid.short_description = 'Token Valid'
    
    def get_queryset(self, request):
        """Optimize queryset for admin list view."""
        return super().get_queryset(request).select_related('user')