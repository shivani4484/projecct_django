"""
Unit tests for users app.
"""

from django.test import TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APITestCase
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken
from datetime import timedelta
from unittest.mock import patch, MagicMock, mock_open
from PIL import Image
import io
import tempfile
import os

from .models import OTPVerification, IdentityVerification, LocationVerification
from .services import OTPService, AuthenticationService
from .verification_services import (
    ImageProcessingService, FaceDetectionService, GeolocationService,
    SecureLinkService, IPTrackingService, VerificationService
)
from .verification_workflow import VerificationWorkflowService

User = get_user_model()


class CustomUserModelTest(TestCase):
    """Test cases for CustomUser model."""
    
    def setUp(self):
        """Set up test data."""
        self.user_data = {
            'username': 'testuser',
            'email': 'test@example.com',
            'password': 'testpass123',
            'first_name': 'Test',
            'last_name': 'User',
            'role': 'candidate'
        }
    
    def test_create_user(self):
        """Test creating a regular user."""
        user = User.objects.create_user(**self.user_data)
        
        self.assertEqual(user.username, 'testuser')
        self.assertEqual(user.email, 'test@example.com')
        self.assertEqual(user.role, 'candidate')
        self.assertFalse(user.is_verified)
        self.assertTrue(user.check_password('testpass123'))
    
    def test_create_superuser(self):
        """Test creating a superuser."""
        user = User.objects.create_superuser(
            username='admin',
            email='admin@example.com',
            password='adminpass123'
        )
        
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)
        self.assertEqual(user.role, 'candidate')  # Default role
    
    def test_user_role_properties(self):
        """Test user role property methods."""
        # Test admin user
        admin = User.objects.create_user(
            username='admin',
            email='admin@example.com',
            password='pass123',
            role='admin'
        )
        self.assertTrue(admin.is_admin)
        self.assertFalse(admin.is_examiner)
        self.assertFalse(admin.is_candidate)
        
        # Test examiner user
        examiner = User.objects.create_user(
            username='examiner',
            email='examiner@example.com',
            password='pass123',
            role='examiner'
        )
        self.assertFalse(examiner.is_admin)
        self.assertTrue(examiner.is_examiner)
        self.assertFalse(examiner.is_candidate)
        
        # Test candidate user
        candidate = User.objects.create_user(
            username='candidate',
            email='candidate@example.com',
            password='pass123',
            role='candidate'
        )
        self.assertFalse(candidate.is_admin)
        self.assertFalse(candidate.is_examiner)
        self.assertTrue(candidate.is_candidate)
    
    def test_user_string_representation(self):
        """Test user string representation."""
        user = User.objects.create_user(**self.user_data)
        expected = f"{user.username} ({user.get_role_display()})"
        self.assertEqual(str(user), expected)


class OTPVerificationModelTest(TestCase):
    """Test cases for OTPVerification model."""
    
    def setUp(self):
        """Set up test data."""
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
    
    def test_create_otp(self):
        """Test creating OTP verification."""
        expires_at = timezone.now() + timedelta(minutes=10)
        otp = OTPVerification.objects.create(
            user=self.user,
            otp_code='123456',
            purpose='login',
            expires_at=expires_at
        )
        
        self.assertEqual(otp.user, self.user)
        self.assertEqual(otp.otp_code, '123456')
        self.assertEqual(otp.purpose, 'login')
        self.assertFalse(otp.is_used)
        self.assertFalse(otp.is_expired)
        self.assertTrue(otp.is_valid)
    
    def test_otp_expiry(self):
        """Test OTP expiry functionality."""
        # Create expired OTP
        expires_at = timezone.now() - timedelta(minutes=1)
        otp = OTPVerification.objects.create(
            user=self.user,
            otp_code='123456',
            purpose='login',
            expires_at=expires_at
        )
        
        self.assertTrue(otp.is_expired)
        self.assertFalse(otp.is_valid)
    
    def test_otp_used(self):
        """Test OTP used functionality."""
        expires_at = timezone.now() + timedelta(minutes=10)
        otp = OTPVerification.objects.create(
            user=self.user,
            otp_code='123456',
            purpose='login',
            expires_at=expires_at,
            is_used=True
        )
        
        self.assertTrue(otp.is_used)
        self.assertFalse(otp.is_valid)


class OTPServiceTest(TestCase):
    """Test cases for OTP service."""
    
    def setUp(self):
        """Set up test data."""
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
    
    def test_generate_otp(self):
        """Test OTP generation."""
        otp = OTPService.generate_otp()
        
        self.assertEqual(len(otp), 6)
        self.assertTrue(otp.isdigit())
    
    @patch('users.services.send_mail')
    def test_create_otp(self, mock_send_mail):
        """Test OTP creation and email sending."""
        mock_send_mail.return_value = True
        
        otp = OTPService.create_otp(self.user, 'login')
        
        self.assertEqual(otp.user, self.user)
        self.assertEqual(otp.purpose, 'login')
        self.assertEqual(len(otp.otp_code), 6)
        self.assertFalse(otp.is_used)
        mock_send_mail.assert_called_once()
    
    @patch('users.services.send_mail')
    def test_verify_otp_valid(self, mock_send_mail):
        """Test valid OTP verification."""
        mock_send_mail.return_value = True
        
        # Create OTP
        otp = OTPService.create_otp(self.user, 'login')
        
        # Verify OTP
        is_valid, message = OTPService.verify_otp(self.user, otp.otp_code, 'login')
        
        self.assertTrue(is_valid)
        self.assertEqual(message, "OTP verified successfully.")
        
        # Check OTP is marked as used
        otp.refresh_from_db()
        self.assertTrue(otp.is_used)
    
    def test_verify_otp_invalid(self):
        """Test invalid OTP verification."""
        is_valid, message = OTPService.verify_otp(self.user, '999999', 'login')
        
        self.assertFalse(is_valid)
        self.assertEqual(message, "Invalid OTP code.")
    
    @patch('users.services.send_mail')
    def test_verify_otp_expired(self, mock_send_mail):
        """Test expired OTP verification."""
        mock_send_mail.return_value = True
        
        # Create expired OTP
        expires_at = timezone.now() - timedelta(minutes=1)
        otp = OTPVerification.objects.create(
            user=self.user,
            otp_code='123456',
            purpose='login',
            expires_at=expires_at
        )
        
        is_valid, message = OTPService.verify_otp(self.user, '123456', 'login')
        
        self.assertFalse(is_valid)
        self.assertEqual(message, "OTP has expired. Please request a new one.")


class AuthenticationAPITest(APITestCase):
    """Test cases for authentication APIs."""
    
    def setUp(self):
        """Set up test data."""
        self.registration_data = {
            'username': 'testuser',
            'email': 'test@example.com',
            'password': 'TestPass123!',
            'password_confirm': 'TestPass123!',
            'first_name': 'Test',
            'last_name': 'User',
            'role': 'candidate'
        }
        
        self.user = User.objects.create_user(
            username='existinguser',
            email='existing@example.com',
            password='ExistingPass123!',
            is_verified=True
        )
    
    @patch('users.services.send_mail')
    def test_user_registration(self, mock_send_mail):
        """Test user registration API."""
        mock_send_mail.return_value = True
        
        url = reverse('users:register')
        response = self.client.post(url, self.registration_data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn('message', response.data)
        self.assertIn('user_id', response.data)
        
        # Check user was created
        user = User.objects.get(username='testuser')
        self.assertEqual(user.email, 'test@example.com')
        self.assertFalse(user.is_verified)
        
        # Check OTP was created
        otp = OTPVerification.objects.get(user=user, purpose='registration')
        self.assertIsNotNone(otp)
    
    def test_registration_password_mismatch(self):
        """Test registration with password mismatch."""
        data = self.registration_data.copy()
        data['password_confirm'] = 'DifferentPass123!'
        
        url = reverse('users:register')
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('non_field_errors', response.data)
    
    def test_registration_duplicate_email(self):
        """Test registration with duplicate email."""
        data = self.registration_data.copy()
        data['email'] = 'existing@example.com'
        
        url = reverse('users:register')
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', response.data)
    
    @patch('users.services.send_mail')
    def test_verify_registration(self, mock_send_mail):
        """Test registration verification API."""
        mock_send_mail.return_value = True
        
        # Create unverified user with OTP
        user = User.objects.create_user(
            username='unverified',
            email='unverified@example.com',
            password='TestPass123!'
        )
        otp = OTPService.create_otp(user, 'registration')
        
        url = reverse('users:verify-registration')
        data = {
            'user_id': user.id,
            'otp_code': otp.otp_code
        }
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access_token', response.data)
        self.assertIn('refresh_token', response.data)
        
        # Check user is verified
        user.refresh_from_db()
        self.assertTrue(user.is_verified)
    
    @patch('users.services.send_mail')
    def test_login_flow(self, mock_send_mail):
        """Test complete login flow."""
        mock_send_mail.return_value = True
        
        # Step 1: Login with credentials
        url = reverse('users:login')
        data = {
            'username': 'existinguser',
            'password': 'ExistingPass123!'
        }
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('user_id', response.data)
        
        # Step 2: Verify login OTP
        otp = OTPVerification.objects.get(user=self.user, purpose='login')
        
        url = reverse('users:verify-login')
        data = {
            'user_id': self.user.id,
            'otp_code': otp.otp_code
        }
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access_token', response.data)
        self.assertIn('refresh_token', response.data)
    
    def test_login_unverified_user(self):
        """Test login with unverified user."""
        unverified_user = User.objects.create_user(
            username='unverified',
            email='unverified@example.com',
            password='TestPass123!',
            is_verified=False
        )
        
        url = reverse('users:login')
        data = {
            'username': 'unverified',
            'password': 'TestPass123!'
        }
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)
    
    def test_profile_access_authenticated(self):
        """Test profile access for authenticated user."""
        # Authenticate user
        refresh = RefreshToken.for_user(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
        
        url = reverse('users:profile')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['username'], self.user.username)
    
    def test_profile_access_unauthenticated(self):
        """Test profile access for unauthenticated user."""
        url = reverse('users:profile')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class PermissionsTest(TestCase):
    """Test cases for custom permissions."""
    
    def setUp(self):
        """Set up test users with different roles."""
        self.admin_user = User.objects.create_user(
            username='admin',
            email='admin@example.com',
            password='AdminPass123!',
            role='admin',
            is_verified=True
        )
        
        self.examiner_user = User.objects.create_user(
            username='examiner',
            email='examiner@example.com',
            password='ExaminerPass123!',
            role='examiner',
            is_verified=True
        )
        
        self.candidate_user = User.objects.create_user(
            username='candidate',
            email='candidate@example.com',
            password='CandidatePass123!',
            role='candidate',
            is_verified=True
        )
    
    def test_admin_dashboard_access(self):
        """Test admin dashboard access permissions."""
        from rest_framework.test import APIClient
        
        client = APIClient()
        
        # Test admin access
        refresh = RefreshToken.for_user(self.admin_user)
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
        
        url = reverse('users:admin-dashboard')
        response = client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Test non-admin access
        refresh = RefreshToken.for_user(self.candidate_user)
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
        
        response = client.get(url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
    
    def test_examiner_dashboard_access(self):
        """Test examiner dashboard access permissions."""
        from rest_framework.test import APIClient
        
        client = APIClient()
        
        # Test examiner access
        refresh = RefreshToken.for_user(self.examiner_user)
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
        
        url = reverse('users:examiner-dashboard')
        response = client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Test non-examiner access
        refresh = RefreshToken.for_user(self.candidate_user)
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
        
        response = client.get(url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
    
    def test_candidate_dashboard_access(self):
        """Test candidate dashboard access permissions."""
        from rest_framework.test import APIClient
        
        client = APIClient()
        
        # Test candidate access
        refresh = RefreshToken.for_user(self.candidate_user)
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
        
        url = reverse('users:candidate-dashboard')
        response = client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Test non-candidate access
        refresh = RefreshToken.for_user(self.examiner_user)
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
        
        response = client.get(url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)