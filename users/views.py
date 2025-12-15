"""
Views for user authentication and management.
"""

from rest_framework import status, generics, permissions
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password

from .serializers import (
    UserRegistrationSerializer,
    UserLoginSerializer,
    OTPVerificationSerializer,
    UserProfileSerializer,
    PasswordChangeSerializer,
    PasswordResetSerializer,
    PasswordResetConfirmSerializer
)
from .services import AuthenticationService, OTPService

User = get_user_model()


class UserRegistrationView(APIView):
    """
    API view for user registration.
    """
    permission_classes = [permissions.AllowAny]
    
    def post(self, request):
        """Register a new user and send verification OTP."""
        serializer = UserRegistrationSerializer(data=request.data)
        
        if serializer.is_valid():
            user, otp = AuthenticationService.register_user(serializer.validated_data)
            
            return Response({
                'message': 'Registration successful. Please check your email for verification code.',
                'user_id': user.id,
                'email': user.email
            }, status=status.HTTP_201_CREATED)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class VerifyRegistrationView(APIView):
    """
    API view for verifying user registration with OTP.
    """
    permission_classes = [permissions.AllowAny]
    
    def post(self, request):
        """Verify registration OTP and activate user account."""
        user_id = request.data.get('user_id')
        otp_serializer = OTPVerificationSerializer(data=request.data)
        
        if not user_id:
            return Response({
                'error': 'User ID is required.'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        if otp_serializer.is_valid():
            try:
                user = User.objects.get(id=user_id)
                otp_code = otp_serializer.validated_data['otp_code']
                
                is_valid, message = OTPService.verify_otp(user, otp_code, purpose='registration')
                
                if is_valid:
                    # Generate JWT tokens
                    refresh = RefreshToken.for_user(user)
                    
                    return Response({
                        'message': message,
                        'access_token': str(refresh.access_token),
                        'refresh_token': str(refresh),
                        'user': UserProfileSerializer(user).data
                    }, status=status.HTTP_200_OK)
                
                return Response({
                    'error': message
                }, status=status.HTTP_400_BAD_REQUEST)
                
            except User.DoesNotExist:
                return Response({
                    'error': 'Invalid user ID.'
                }, status=status.HTTP_400_BAD_REQUEST)
        
        return Response(otp_serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class LoginView(APIView):
    """
    API view for user login (step 1: credentials verification).
    """
    permission_classes = [permissions.AllowAny]
    
    def post(self, request):
        """Verify credentials and send login OTP."""
        serializer = UserLoginSerializer(data=request.data, context={'request': request})
        
        if serializer.is_valid():
            user = serializer.validated_data['user']
            
            if not user.is_verified:
                return Response({
                    'error': 'Account not verified. Please complete registration first.'
                }, status=status.HTTP_400_BAD_REQUEST)
            
            # Send OTP for login verification
            otp = AuthenticationService.initiate_login(user)
            
            return Response({
                'message': 'Credentials verified. Please check your email for login code.',
                'user_id': user.id,
                'email': user.email
            }, status=status.HTTP_200_OK)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class VerifyLoginView(APIView):
    """
    API view for verifying login with OTP (step 2: OTP verification).
    """
    permission_classes = [permissions.AllowAny]
    
    def post(self, request):
        """Verify login OTP and return JWT tokens."""
        user_id = request.data.get('user_id')
        otp_serializer = OTPVerificationSerializer(data=request.data)
        
        if not user_id:
            return Response({
                'error': 'User ID is required.'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        if otp_serializer.is_valid():
            try:
                user = User.objects.get(id=user_id)
                otp_code = otp_serializer.validated_data['otp_code']
                
                is_valid, message = AuthenticationService.complete_login(user, otp_code)
                
                if is_valid:
                    # Generate JWT tokens
                    refresh = RefreshToken.for_user(user)
                    
                    return Response({
                        'message': message,
                        'access_token': str(refresh.access_token),
                        'refresh_token': str(refresh),
                        'user': UserProfileSerializer(user).data
                    }, status=status.HTTP_200_OK)
                
                return Response({
                    'error': message
                }, status=status.HTTP_400_BAD_REQUEST)
                
            except User.DoesNotExist:
                return Response({
                    'error': 'Invalid user ID.'
                }, status=status.HTTP_400_BAD_REQUEST)
        
        return Response(otp_serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class ResendOTPView(APIView):
    """
    API view for resending OTP.
    """
    permission_classes = [permissions.AllowAny]
    
    def post(self, request):
        """Resend OTP for specified purpose."""
        user_id = request.data.get('user_id')
        purpose = request.data.get('purpose', 'login')
        
        if not user_id:
            return Response({
                'error': 'User ID is required.'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            user = User.objects.get(id=user_id)
            otp = OTPService.create_otp(user, purpose=purpose)
            
            return Response({
                'message': f'New {purpose} code sent to your email.'
            }, status=status.HTTP_200_OK)
            
        except User.DoesNotExist:
            return Response({
                'error': 'Invalid user ID.'
            }, status=status.HTTP_400_BAD_REQUEST)


class UserProfileView(generics.RetrieveUpdateAPIView):
    """
    API view for retrieving and updating user profile.
    """
    serializer_class = UserProfileSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_object(self):
        """Return the current user."""
        return self.request.user


class ChangePasswordView(APIView):
    """
    API view for changing user password.
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request):
        """Change user password."""
        serializer = PasswordChangeSerializer(data=request.data, context={'request': request})
        
        if serializer.is_valid():
            user = request.user
            new_password = serializer.validated_data['new_password']
            
            user.set_password(new_password)
            user.save()
            
            return Response({
                'message': 'Password changed successfully.'
            }, status=status.HTTP_200_OK)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class PasswordResetView(APIView):
    """
    API view for initiating password reset.
    """
    permission_classes = [permissions.AllowAny]
    
    def post(self, request):
        """Initiate password reset by sending OTP."""
        serializer = PasswordResetSerializer(data=request.data)
        
        if serializer.is_valid():
            email = serializer.validated_data['email']
            user, otp = AuthenticationService.initiate_password_reset(email)
            
            if user:
                return Response({
                    'message': 'Password reset code sent to your email.',
                    'user_id': user.id
                }, status=status.HTTP_200_OK)
            
            # Don't reveal if email exists for security
            return Response({
                'message': 'If an account with this email exists, a reset code has been sent.'
            }, status=status.HTTP_200_OK)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class PasswordResetConfirmView(APIView):
    """
    API view for confirming password reset with OTP.
    """
    permission_classes = [permissions.AllowAny]
    
    def post(self, request):
        """Confirm password reset with OTP and set new password."""
        user_id = request.data.get('user_id')
        serializer = PasswordResetConfirmSerializer(data=request.data)
        
        if not user_id:
            return Response({
                'error': 'User ID is required.'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        if serializer.is_valid():
            try:
                user = User.objects.get(id=user_id)
                otp_code = serializer.validated_data['otp_code']
                new_password = serializer.validated_data['new_password']
                
                is_valid, message = AuthenticationService.complete_password_reset(
                    user.email, otp_code, new_password
                )
                
                if is_valid:
                    return Response({
                        'message': message
                    }, status=status.HTTP_200_OK)
                
                return Response({
                    'error': message
                }, status=status.HTTP_400_BAD_REQUEST)
                
            except User.DoesNotExist:
                return Response({
                    'error': 'Invalid user ID.'
                }, status=status.HTTP_400_BAD_REQUEST)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def logout_view(request):
    """
    API view for user logout (blacklist refresh token).
    """
    try:
        refresh_token = request.data.get('refresh_token')
        if refresh_token:
            token = RefreshToken(refresh_token)
            token.blacklist()
        
        return Response({
            'message': 'Logged out successfully.'
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response({
            'error': 'Invalid token.'
        }, status=status.HTTP_400_BAD_REQUEST)


def ratelimited(request, exception):
    """
    View to handle rate limit exceeded responses.
    """
    from django.http import JsonResponse
    
    return JsonResponse({
        'error': 'Rate limit exceeded. Please try again later.',
        'code': 'RATE_LIMIT_EXCEEDED',
        'message': 'Too many requests from your IP address. Please wait before making more requests.'
    }, status=429)