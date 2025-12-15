"""
Services for user authentication and OTP management.
"""

import random
import string
from datetime import timedelta
from django.utils import timezone
from django.core.mail import send_mail
from django.conf import settings
from django.contrib.auth import get_user_model
from .models import OTPVerification

User = get_user_model()


class OTPService:
    """
    Service for managing OTP generation and verification.
    """
    
    @staticmethod
    def generate_otp():
        """Generate a 6-digit OTP code."""
        return ''.join(random.choices(string.digits, k=6))
    
    @staticmethod
    def create_otp(user, purpose='login'):
        """
        Create and send OTP for user.
        
        Args:
            user: User instance
            purpose: Purpose of OTP (login, registration, password_reset)
        
        Returns:
            OTPVerification instance
        """
        # Invalidate existing OTPs for this user and purpose
        OTPVerification.objects.filter(
            user=user,
            purpose=purpose,
            is_used=False
        ).update(is_used=True)
        
        # Generate new OTP
        otp_code = OTPService.generate_otp()
        expires_at = timezone.now() + timedelta(minutes=10)  # 10 minutes expiry
        
        otp = OTPVerification.objects.create(
            user=user,
            otp_code=otp_code,
            purpose=purpose,
            expires_at=expires_at
        )
        
        # Send OTP via email
        OTPService.send_otp_email(user, otp_code, purpose)
        
        return otp
    
    @staticmethod
    def send_otp_email(user, otp_code, purpose):
        """
        Send OTP via email.
        
        Args:
            user: User instance
            otp_code: OTP code to send
            purpose: Purpose of OTP
        """
        subject_map = {
            'login': 'Login Verification Code',
            'registration': 'Account Verification Code',
            'password_reset': 'Password Reset Code'
        }
        
        message_map = {
            'login': f'Your login verification code is: {otp_code}. This code will expire in 10 minutes.',
            'registration': f'Welcome! Your account verification code is: {otp_code}. This code will expire in 10 minutes.',
            'password_reset': f'Your password reset code is: {otp_code}. This code will expire in 10 minutes.'
        }
        
        subject = subject_map.get(purpose, 'Verification Code')
        message = message_map.get(purpose, f'Your verification code is: {otp_code}')
        
        try:
            send_mail(
                subject=subject,
                message=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=False,
            )
        except Exception as e:
            # Log the error in production
            print(f"Failed to send OTP email: {e}")
    
    @staticmethod
    def verify_otp(user, otp_code, purpose='login'):
        """
        Verify OTP code for user.
        
        Args:
            user: User instance
            otp_code: OTP code to verify
            purpose: Purpose of OTP
        
        Returns:
            tuple: (is_valid, message)
        """
        try:
            otp = OTPVerification.objects.get(
                user=user,
                otp_code=otp_code,
                purpose=purpose,
                is_used=False
            )
            
            if otp.is_expired:
                return False, "OTP has expired. Please request a new one."
            
            # Mark OTP as used
            otp.is_used = True
            otp.save()
            
            # Mark user as verified if this is registration
            if purpose == 'registration' and not user.is_verified:
                user.is_verified = True
                user.save()
            
            return True, "OTP verified successfully."
            
        except OTPVerification.DoesNotExist:
            return False, "Invalid OTP code."


class AuthenticationService:
    """
    Service for user authentication operations.
    """
    
    @staticmethod
    def register_user(validated_data):
        """
        Register a new user and send verification OTP.
        
        Args:
            validated_data: Validated user data from serializer
        
        Returns:
            tuple: (user, otp_verification)
        """
        # Remove password_confirm from validated_data as it's not needed for user creation
        validated_data = validated_data.copy()
        validated_data.pop('password_confirm', None)
        
        # Create user (inactive until verified)
        user = User.objects.create_user(**validated_data)
        
        # Generate and send OTP for registration
        otp = OTPService.create_otp(user, purpose='registration')
        
        return user, otp
    
    @staticmethod
    def initiate_login(user):
        """
        Initiate login process by sending OTP.
        
        Args:
            user: User instance
        
        Returns:
            OTPVerification instance
        """
        return OTPService.create_otp(user, purpose='login')
    
    @staticmethod
    def complete_login(user, otp_code):
        """
        Complete login process by verifying OTP.
        
        Args:
            user: User instance
            otp_code: OTP code to verify
        
        Returns:
            tuple: (is_valid, message)
        """
        return OTPService.verify_otp(user, otp_code, purpose='login')
    
    @staticmethod
    def initiate_password_reset(email):
        """
        Initiate password reset by sending OTP.
        
        Args:
            email: User email address
        
        Returns:
            tuple: (user, otp_verification) or (None, None) if user not found
        """
        try:
            user = User.objects.get(email=email)
            otp = OTPService.create_otp(user, purpose='password_reset')
            return user, otp
        except User.DoesNotExist:
            return None, None
    
    @staticmethod
    def complete_password_reset(email, otp_code, new_password):
        """
        Complete password reset by verifying OTP and updating password.
        
        Args:
            email: User email address
            otp_code: OTP code to verify
            new_password: New password to set
        
        Returns:
            tuple: (is_valid, message)
        """
        try:
            user = User.objects.get(email=email)
            is_valid, message = OTPService.verify_otp(user, otp_code, purpose='password_reset')
            
            if is_valid:
                user.set_password(new_password)
                user.save()
                return True, "Password reset successfully."
            
            return is_valid, message
            
        except User.DoesNotExist:
            return False, "User not found."