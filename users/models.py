"""
User models for the proctored exam platform.
"""

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.core.validators import RegexValidator


class CustomUser(AbstractUser):
    """
    Custom user model with role-based access control.
    """
    
    USER_ROLES = (
        ('admin', 'Admin'),
        ('examiner', 'Examiner'),
        ('candidate', 'Candidate'),
    )
    

    
    role = models.CharField(
        max_length=20,
        choices=USER_ROLES,
        default='candidate',
        help_text='User role in the system'
    )
    
    is_verified = models.BooleanField(
        default=False,
        help_text='Whether the user has completed email/OTP verification'
    )
    
    phone_number = models.CharField(
        max_length=15,
        blank=True,
        null=True,
        validators=[
            RegexValidator(
                regex=r'^\+?1?\d{9,15}$',
                message="Phone number must be entered in the format: '+999999999'. Up to 15 digits allowed."
            )
        ]
    )
    
    country = models.CharField(
        max_length=50,
        blank=True,
        null=True,
        help_text='Country of residence'
    )
    
    timezone = models.CharField(
        max_length=50,
        default='UTC',
        help_text='User timezone for scheduling'
    )
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'users_customuser'
        verbose_name = 'User'
        verbose_name_plural = 'Users'
    
    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"
    
    @property
    def is_admin(self):
        """Check if user is an admin."""
        return self.role == 'admin'
    
    @property
    def is_examiner(self):
        """Check if user is an examiner."""
        return self.role == 'examiner'
    
    @property
    def is_candidate(self):
        """Check if user is a candidate."""
        return self.role == 'candidate'


class OTPVerification(models.Model):
    """
    Model to store OTP verification codes.
    """
    
    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='otp_verifications'
    )
    
    otp_code = models.CharField(
        max_length=6,
        help_text='6-digit OTP code'
    )
    
    purpose = models.CharField(
        max_length=20,
        choices=[
            ('registration', 'Registration'),
            ('login', 'Login'),
            ('password_reset', 'Password Reset'),
        ],
        default='login'
    )
    
    is_used = models.BooleanField(
        default=False,
        help_text='Whether this OTP has been used'
    )
    
    expires_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text='When this OTP expires'
    )
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'users_otpverification'
        verbose_name = 'OTP Verification'
        verbose_name_plural = 'OTP Verifications'
        ordering = ['-created_at']
    
    def save(self, *args, **kwargs):
        """Override save to set default expiry if not provided."""
        if self.expires_at is None:
            from django.utils import timezone
            from datetime import timedelta
            # Default OTP expiry: 10 minutes from now
            self.expires_at = timezone.now() + timedelta(minutes=10)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"OTP for {self.user.username} - {self.purpose}"
    
    @property
    def is_expired(self):
        """Check if OTP is expired."""
        from django.utils import timezone
        if self.expires_at is None:
            return True  # Consider None expiry as expired
        return timezone.now() > self.expires_at
    
    @property
    def is_valid(self):
        """Check if OTP is valid (not used and not expired)."""
        return not self.is_used and not self.is_expired


class IdentityVerification(models.Model):
    """
    Model to store identity verification data for candidates.
    """
    
    VERIFICATION_STATUS = (
        ('pending', 'Pending'),
        ('in_progress', 'In Progress'),
        ('verified', 'Verified'),
        ('failed', 'Failed'),
        ('bypassed', 'Bypassed'),
    )
    
    user = models.OneToOneField(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='identity_verification'
    )
    
    # ID Document fields
    id_document = models.ImageField(
        upload_to='verification/id_documents/',
        null=True,
        blank=True,
        help_text='Uploaded ID document image'
    )
    
    # Live photo for face matching
    live_photo = models.ImageField(
        upload_to='verification/live_photos/',
        null=True,
        blank=True,
        help_text='Live photo taken during verification'
    )
    
    # Verification status and results
    status = models.CharField(
        max_length=20,
        choices=VERIFICATION_STATUS,
        default='pending'
    )
    
    face_match_score = models.FloatField(
        null=True,
        blank=True,
        help_text='Face matching confidence score (0-1)'
    )
    
    face_match_threshold = models.FloatField(
        default=0.7,
        help_text='Minimum threshold for face matching'
    )
    
    # Document quality metrics
    document_quality_score = models.FloatField(
        null=True,
        blank=True,
        help_text='Document image quality score (0-1)'
    )
    
    # Verification metadata
    verification_attempts = models.IntegerField(
        default=0,
        help_text='Number of verification attempts'
    )
    
    failure_reason = models.TextField(
        blank=True,
        null=True,
        help_text='Reason for verification failure'
    )
    
    verified_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text='When verification was completed'
    )
    
    verified_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='verified_identities',
        help_text='Admin who verified or bypassed verification'
    )
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'users_identityverification'
        verbose_name = 'Identity Verification'
        verbose_name_plural = 'Identity Verifications'
    
    def __str__(self):
        return f"Identity verification for {self.user.username} - {self.status}"
    
    @property
    def is_verified(self):
        """Check if identity is verified."""
        return self.status in ['verified', 'bypassed']
    
    @property
    def can_retry(self):
        """Check if verification can be retried."""
        return self.verification_attempts < 3 and self.status in ['pending', 'failed']


class LocationVerification(models.Model):
    """
    Model to store location verification data for candidates.
    """
    
    VERIFICATION_STATUS = (
        ('pending', 'Pending'),
        ('verified', 'Verified'),
        ('failed', 'Failed'),
        ('bypassed', 'Bypassed'),
    )
    
    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='location_verifications'
    )
    
    # IP and location data
    ip_address = models.GenericIPAddressField(
        help_text='IP address during verification'
    )
    
    country_code = models.CharField(
        max_length=2,
        blank=True,
        null=True,
        help_text='Country code from IP geolocation'
    )
    
    country_name = models.CharField(
        max_length=100,
        blank=True,
        null=True,
        help_text='Country name from IP geolocation'
    )
    
    city = models.CharField(
        max_length=100,
        blank=True,
        null=True,
        help_text='City from IP geolocation'
    )
    
    latitude = models.FloatField(
        null=True,
        blank=True,
        help_text='Latitude from IP geolocation'
    )
    
    longitude = models.FloatField(
        null=True,
        blank=True,
        help_text='Longitude from IP geolocation'
    )
    
    # Expected location for validation
    expected_country_codes = models.JSONField(
        default=list,
        help_text='List of allowed country codes for this user'
    )
    
    # Verification status
    status = models.CharField(
        max_length=20,
        choices=VERIFICATION_STATUS,
        default='pending'
    )
    
    is_location_valid = models.BooleanField(
        default=False,
        help_text='Whether location matches expected regions'
    )
    
    # Secure link for international candidates
    secure_token = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text='Secure token for international candidate access'
    )
    
    token_expires_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text='When the secure token expires'
    )
    
    # Verification metadata
    failure_reason = models.TextField(
        blank=True,
        null=True,
        help_text='Reason for location verification failure'
    )
    
    verified_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text='When location verification was completed'
    )
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'users_locationverification'
        verbose_name = 'Location Verification'
        verbose_name_plural = 'Location Verifications'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Location verification for {self.user.username} - {self.country_name or 'Unknown'}"
    
    @property
    def is_verified(self):
        """Check if location is verified."""
        return self.status in ['verified', 'bypassed']
    
    @property
    def is_token_valid(self):
        """Check if secure token is valid."""
        if not self.secure_token or not self.token_expires_at:
            return False
        from django.utils import timezone
        return timezone.now() < self.token_expires_at


# Import and apply optimized querysets
from .querysets import OptimizedUserQuerySet


class OptimizedUserManager(BaseUserManager):
    """Custom user manager with optimized querysets."""
    
    def get_queryset(self):
        return OptimizedUserQuerySet(self.model, using=self._db)
    
    def create_user(self, email, password=None, **extra_fields):
        """Create and return a regular user."""
        if not email:
            raise ValueError('The Email field must be set')
        
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user
    
    def create_superuser(self, username, email, password=None, **extra_fields):
        """Create and return a superuser."""
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('role', 'admin')
        extra_fields.setdefault('username', username)
        
        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')
        
        return self.create_user(email, password, **extra_fields)
    
    def with_profile_data(self):
        return self.get_queryset().with_profile_data()
    
    def with_verification_status(self):
        return self.get_queryset().with_verification_status()
    
    def active_candidates(self):
        return self.get_queryset().active_candidates()
    
    def active_examiners(self):
        return self.get_queryset().active_examiners()


# Apply optimized manager
CustomUser.add_to_class('objects', OptimizedUserManager())