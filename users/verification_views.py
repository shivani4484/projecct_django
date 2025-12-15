"""
Views for identity and location verification.
"""

from rest_framework import status, permissions
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.views import APIView
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.utils import timezone
import logging

from .models import CustomUser, IdentityVerification, LocationVerification
from .verification_services import VerificationService
from .verification_workflow import VerificationWorkflowService
from .verification_serializers import (
    IdentityVerificationSerializer,
    LocationVerificationSerializer,
    SecureLinkRequestSerializer,
    SecureLinkResponseSerializer,
    SecureLinkValidationSerializer,
    VerificationStatusSerializer,
    VerificationBypassSerializer
)
from .permissions import IsAdminUser, IsExaminerUser

logger = logging.getLogger(__name__)


def get_client_ip(request):
    """Get client IP address from request."""
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        ip = x_forwarded_for.split(',')[0]
    else:
        ip = request.META.get('REMOTE_ADDR')
    return ip


class IdentityVerificationView(APIView):
    """API view for identity verification."""
    
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request):
        """Submit identity verification documents."""
        try:
            serializer = IdentityVerificationSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(
                    {'error': 'Invalid data', 'details': serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Get uploaded files
            id_document = serializer.validated_data['id_document']
            live_photo = serializer.validated_data['live_photo']
            
            # Initialize services
            verification_service = VerificationService()
            workflow_service = VerificationWorkflowService()
            
            # Perform identity verification
            result = verification_service.verify_identity(
                user=request.user,
                id_document_file=id_document,
                live_photo_file=live_photo
            )
            
            # Handle failure if needed
            if not result['success'] and result.get('verification_id'):
                workflow_service.handle_verification_failure(
                    'identity', result['verification_id'], request.user
                )
            
            if result['success']:
                return Response({
                    'success': True,
                    'message': 'Identity verification completed successfully',
                    'match_score': result['match_score'],
                    'verification_id': result['verification_id']
                }, status=status.HTTP_200_OK)
            else:
                return Response({
                    'success': False,
                    'error': result['error'],
                    'verification_id': result['verification_id']
                }, status=status.HTTP_400_BAD_REQUEST)
                
        except Exception as e:
            logger.error(f"Error in identity verification: {str(e)}")
            return Response(
                {'error': 'Identity verification failed', 'details': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    def get(self, request):
        """Get current identity verification status."""
        try:
            verification = IdentityVerification.objects.filter(user=request.user).first()
            
            if verification:
                serializer = IdentityVerificationSerializer(verification)
                return Response(serializer.data, status=status.HTTP_200_OK)
            else:
                return Response({
                    'message': 'No identity verification found',
                    'status': 'not_started'
                }, status=status.HTTP_200_OK)
                
        except Exception as e:
            logger.error(f"Error getting identity verification status: {str(e)}")
            return Response(
                {'error': 'Failed to get verification status'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class LocationVerificationView(APIView):
    """API view for location verification."""
    
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request):
        """Submit location verification request."""
        try:
            serializer = LocationVerificationSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(
                    {'error': 'Invalid data', 'details': serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Get client IP address
            ip_address = get_client_ip(request)
            
            # Get expected countries from request
            expected_countries = serializer.validated_data.get('expected_countries', [])
            
            # Initialize services
            verification_service = VerificationService()
            workflow_service = VerificationWorkflowService()
            
            # Perform location verification
            result = verification_service.verify_location(
                user=request.user,
                ip_address=ip_address,
                expected_countries=expected_countries,
                request=request
            )
            
            # Handle failure if needed
            if not result['success'] and result.get('verification_id'):
                workflow_service.handle_verification_failure(
                    'location', result['verification_id'], request.user
                )
            
            if result['success']:
                return Response({
                    'success': True,
                    'message': 'Location verification completed successfully',
                    'location_data': result['location_data'],
                    'is_valid': result['is_valid'],
                    'verification_id': result['verification_id'],
                    'ip_analysis': result.get('ip_analysis', {}),
                    'risk_factors': result.get('risk_factors', [])
                }, status=status.HTTP_200_OK)
            else:
                return Response({
                    'success': False,
                    'error': result['error'],
                    'verification_id': result['verification_id'],
                    'ip_analysis': result.get('ip_analysis', {}),
                    'risk_factors': result.get('risk_factors', []),
                    'failure_handling': workflow_service.handle_verification_failure(
                        'location', result['verification_id'], request.user
                    ) if result.get('verification_id') else None
                }, status=status.HTTP_400_BAD_REQUEST)
                
        except Exception as e:
            logger.error(f"Error in location verification: {str(e)}")
            return Response(
                {'error': 'Location verification failed', 'details': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    def get(self, request):
        """Get current location verification status."""
        try:
            verification = LocationVerification.objects.filter(
                user=request.user
            ).order_by('-created_at').first()
            
            if verification:
                serializer = LocationVerificationSerializer(verification)
                return Response(serializer.data, status=status.HTTP_200_OK)
            else:
                return Response({
                    'message': 'No location verification found',
                    'status': 'not_started'
                }, status=status.HTTP_200_OK)
                
        except Exception as e:
            logger.error(f"Error getting location verification status: {str(e)}")
            return Response(
                {'error': 'Failed to get verification status'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class SecureLinkView(APIView):
    """API view for secure link generation and validation."""
    
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request):
        """Generate secure access link for international candidates."""
        try:
            serializer = SecureLinkRequestSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(
                    {'error': 'Invalid data', 'details': serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            exam_id = serializer.validated_data['exam_id']
            
            # Initialize verification service
            verification_service = VerificationService()
            
            # Generate secure link
            result = verification_service.generate_secure_access_link(
                user=request.user,
                exam_id=exam_id
            )
            
            response_serializer = SecureLinkResponseSerializer(data=result)
            if response_serializer.is_valid():
                return Response(response_serializer.data, status=status.HTTP_200_OK)
            else:
                return Response(result, status=status.HTTP_200_OK)
                
        except Exception as e:
            logger.error(f"Error generating secure link: {str(e)}")
            return Response(
                {'error': 'Failed to generate secure link', 'details': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


@api_view(['POST'])
@permission_classes([permissions.AllowAny])
def validate_secure_link(request):
    """Validate secure access link."""
    try:
        serializer = SecureLinkValidationSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {'error': 'Invalid data', 'details': serializer.errors},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        token = serializer.validated_data['token']
        exam_id = serializer.validated_data['exam_id']
        
        # Find user by token
        location_verification = LocationVerification.objects.filter(
            secure_token=token
        ).first()
        
        if not location_verification:
            return Response({
                'is_valid': False,
                'error': 'Invalid token'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Initialize verification service
        verification_service = VerificationService()
        
        # Validate token
        result = verification_service.secure_link.validate_secure_token(
            token=token,
            user_id=location_verification.user.id,
            exam_id=exam_id
        )
        
        return Response(result, status=status.HTTP_200_OK)
        
    except Exception as e:
        logger.error(f"Error validating secure link: {str(e)}")
        return Response(
            {'error': 'Token validation failed', 'details': str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


class VerificationStatusView(APIView):
    """API view for getting complete verification status."""
    
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        """Get complete verification status for user."""
        try:
            # Initialize workflow service
            workflow_service = VerificationWorkflowService()
            
            # Get comprehensive verification status
            status_data = workflow_service.get_verification_status(request.user)
            
            return Response(status_data, status=status.HTTP_200_OK)
            
        except Exception as e:
            logger.error(f"Error getting verification status: {str(e)}")
            return Response(
                {'error': 'Failed to get verification status'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class VerificationBypassView(APIView):
    """API view for admin to bypass verification (admin only)."""
    
    permission_classes = [IsAdminUser]
    
    def post(self, request):
        """Bypass verification for a user."""
        try:
            serializer = VerificationBypassSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(
                    {'error': 'Invalid data', 'details': serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            user_id = serializer.validated_data['user_id']
            verification_type = serializer.validated_data['verification_type']
            reason = serializer.validated_data['reason']
            
            # Get target user
            try:
                target_user = CustomUser.objects.get(id=user_id)
            except CustomUser.DoesNotExist:
                return Response(
                    {'error': 'User not found'},
                    status=status.HTTP_404_NOT_FOUND
                )
            
            # Initialize workflow service
            workflow_service = VerificationWorkflowService()
            
            # Perform bypass
            result = workflow_service.bypass_verification(
                user=target_user,
                verification_type=verification_type,
                reason=reason,
                admin_user=request.user
            )
            
            if result['success']:
                return Response(result, status=status.HTTP_200_OK)
            else:
                return Response(result, status=status.HTTP_400_BAD_REQUEST)
            
        except Exception as e:
            logger.error(f"Error bypassing verification: {str(e)}")
            return Response(
                {'error': 'Failed to bypass verification', 'details': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


@api_view(['GET'])
@permission_classes([IsAdminUser])
def verification_reports(request):
    """Get verification reports for admin dashboard."""
    try:
        # Initialize workflow service
        workflow_service = VerificationWorkflowService()
        
        # Get comprehensive analytics
        analytics = workflow_service.get_verification_analytics()
        
        return Response(analytics, status=status.HTTP_200_OK)
        
    except Exception as e:
        logger.error(f"Error getting verification reports: {str(e)}")
        return Response(
            {'error': 'Failed to get verification reports'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )