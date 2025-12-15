"""
Verification workflow integration and management.
"""

from typing import Dict, List, Any, Optional
from django.utils import timezone
from django.core.mail import send_mail
from django.conf import settings
from django.template.loader import render_to_string
from django.contrib.auth import get_user_model
import logging

from .models import CustomUser, IdentityVerification, LocationVerification
from .verification_services import VerificationService

logger = logging.getLogger(__name__)

User = get_user_model()


class VerificationWorkflowService:
    """Service for managing verification workflows and status tracking."""
    
    def __init__(self):
        """Initialize workflow service."""
        self.verification_service = VerificationService()
    
    def get_verification_status(self, user: CustomUser) -> Dict[str, Any]:
        """
        Get comprehensive verification status for a user.
        
        Args:
            user: User instance
            
        Returns:
            Dict containing complete verification status
        """
        try:
            # Get identity verification
            identity_verification = IdentityVerification.objects.filter(user=user).first()
            
            # Get latest location verification
            location_verification = LocationVerification.objects.filter(
                user=user
            ).order_by('-created_at').first()
            
            # Determine verification status
            identity_status = self._get_identity_status(identity_verification)
            location_status = self._get_location_status(location_verification)
            
            # Calculate overall status
            overall_status = self._calculate_overall_status(identity_status, location_status)
            
            # Get verification requirements
            requirements = self._get_verification_requirements(user)
            
            # Collect issues and recommendations
            issues = []
            recommendations = []
            
            if not identity_status['is_verified'] and requirements['identity_required']:
                issues.extend(identity_status['issues'])
                recommendations.extend(identity_status['recommendations'])
            
            if not location_status['is_verified'] and requirements['location_required']:
                issues.extend(location_status['issues'])
                recommendations.extend(location_status['recommendations'])
            
            return {
                'user_id': user.id,
                'overall_status': overall_status,
                'can_take_exam': overall_status['can_proceed'],
                'identity_verification': identity_status,
                'location_verification': location_status,
                'requirements': requirements,
                'issues': issues,
                'recommendations': recommendations,
                'last_updated': timezone.now(),
                'verification_progress': self._calculate_progress(identity_status, location_status, requirements)
            }
            
        except Exception as e:
            logger.error(f"Error getting verification status for user {user.id}: {str(e)}")
            return {
                'user_id': user.id,
                'error': str(e),
                'overall_status': {'status': 'error', 'can_proceed': False}
            }
    
    def _get_identity_status(self, identity_verification: Optional[IdentityVerification]) -> Dict[str, Any]:
        """Get identity verification status details."""
        if not identity_verification:
            return {
                'status': 'not_started',
                'is_verified': False,
                'verification_id': None,
                'attempts': 0,
                'can_retry': True,
                'issues': ['Identity verification not started'],
                'recommendations': ['Upload ID document and take live photo'],
                'last_attempt': None,
                'failure_reason': None
            }
        
        return {
            'status': identity_verification.status,
            'is_verified': identity_verification.is_verified,
            'verification_id': identity_verification.id,
            'attempts': identity_verification.verification_attempts,
            'can_retry': identity_verification.can_retry,
            'issues': [identity_verification.failure_reason] if identity_verification.failure_reason else [],
            'recommendations': self._get_identity_recommendations(identity_verification),
            'last_attempt': identity_verification.updated_at,
            'failure_reason': identity_verification.failure_reason,
            'match_score': identity_verification.face_match_score,
            'quality_score': identity_verification.document_quality_score
        }
    
    def _get_location_status(self, location_verification: Optional[LocationVerification]) -> Dict[str, Any]:
        """Get location verification status details."""
        if not location_verification:
            return {
                'status': 'not_started',
                'is_verified': False,
                'verification_id': None,
                'issues': ['Location verification not started'],
                'recommendations': ['Complete location verification'],
                'last_attempt': None,
                'failure_reason': None,
                'location_data': None
            }
        
        return {
            'status': location_verification.status,
            'is_verified': location_verification.is_verified,
            'verification_id': location_verification.id,
            'issues': [location_verification.failure_reason] if location_verification.failure_reason else [],
            'recommendations': self._get_location_recommendations(location_verification),
            'last_attempt': location_verification.updated_at,
            'failure_reason': location_verification.failure_reason,
            'location_data': {
                'country': location_verification.country_name,
                'city': location_verification.city,
                'ip_address': location_verification.ip_address
            },
            'is_location_valid': location_verification.is_location_valid,
            'has_secure_token': bool(location_verification.secure_token),
            'token_valid': location_verification.is_token_valid if location_verification.secure_token else False
        }
    
    def _get_identity_recommendations(self, identity_verification: IdentityVerification) -> List[str]:
        """Get recommendations for identity verification."""
        recommendations = []
        
        if identity_verification.status == 'failed':
            if identity_verification.can_retry:
                if 'quality' in (identity_verification.failure_reason or '').lower():
                    recommendations.extend([
                        'Ensure good lighting when taking photos',
                        'Use a high-resolution camera',
                        'Keep documents flat and unfolded'
                    ])
                elif 'face' in (identity_verification.failure_reason or '').lower():
                    recommendations.extend([
                        'Ensure your face is clearly visible in both photos',
                        'Look directly at the camera',
                        'Remove glasses or face coverings if possible'
                    ])
                else:
                    recommendations.append('Review failure reason and retry verification')
            else:
                recommendations.append('Contact support for manual verification')
        elif identity_verification.status == 'pending':
            recommendations.append('Complete identity verification by uploading documents')
        
        return recommendations
    
    def _get_location_recommendations(self, location_verification: LocationVerification) -> List[str]:
        """Get recommendations for location verification."""
        recommendations = []
        
        if location_verification.status == 'failed':
            if 'not in allowed' in (location_verification.failure_reason or '').lower():
                recommendations.extend([
                    'Request a secure access link for international access',
                    'Contact support if you believe this is an error'
                ])
            elif 'geolocation' in (location_verification.failure_reason or '').lower():
                recommendations.extend([
                    'Check your internet connection',
                    'Try again from a different network',
                    'Contact support if the issue persists'
                ])
            else:
                recommendations.append('Contact support for assistance')
        elif location_verification.status == 'pending':
            recommendations.append('Complete location verification')
        
        return recommendations
    
    def _calculate_overall_status(self, identity_status: Dict, location_status: Dict) -> Dict[str, Any]:
        """Calculate overall verification status."""
        identity_verified = identity_status['is_verified']
        location_verified = location_status['is_verified']
        
        if identity_verified and location_verified:
            return {
                'status': 'verified',
                'message': 'All verifications completed successfully',
                'can_proceed': True
            }
        elif identity_status['status'] == 'failed' or location_status['status'] == 'failed':
            return {
                'status': 'failed',
                'message': 'One or more verifications failed',
                'can_proceed': False
            }
        elif identity_status['status'] == 'in_progress' or location_status['status'] == 'in_progress':
            return {
                'status': 'in_progress',
                'message': 'Verification in progress',
                'can_proceed': False
            }
        else:
            return {
                'status': 'pending',
                'message': 'Verification not completed',
                'can_proceed': False
            }
    
    def _get_verification_requirements(self, user: CustomUser) -> Dict[str, Any]:
        """Get verification requirements for user."""
        # This could be configurable based on exam settings, user role, etc.
        return {
            'identity_required': user.role == 'candidate',
            'location_required': user.role == 'candidate',
            'both_required': user.role == 'candidate'
        }
    
    def _calculate_progress(self, identity_status: Dict, location_status: Dict, requirements: Dict) -> Dict[str, Any]:
        """Calculate verification progress percentage."""
        total_steps = 0
        completed_steps = 0
        
        if requirements['identity_required']:
            total_steps += 1
            if identity_status['is_verified']:
                completed_steps += 1
        
        if requirements['location_required']:
            total_steps += 1
            if location_status['is_verified']:
                completed_steps += 1
        
        progress_percentage = (completed_steps / total_steps * 100) if total_steps > 0 else 100
        
        return {
            'total_steps': total_steps,
            'completed_steps': completed_steps,
            'percentage': progress_percentage,
            'next_step': self._get_next_step(identity_status, location_status, requirements)
        }
    
    def _get_next_step(self, identity_status: Dict, location_status: Dict, requirements: Dict) -> Optional[str]:
        """Get the next step in verification process."""
        if requirements['identity_required'] and not identity_status['is_verified']:
            if identity_status['status'] == 'not_started':
                return 'Start identity verification'
            elif identity_status['status'] == 'failed' and identity_status['can_retry']:
                return 'Retry identity verification'
            else:
                return 'Complete identity verification'
        
        if requirements['location_required'] and not location_status['is_verified']:
            if location_status['status'] == 'not_started':
                return 'Start location verification'
            elif location_status['status'] == 'failed':
                return 'Resolve location verification issues'
            else:
                return 'Complete location verification'
        
        return None
    
    def handle_verification_failure(self, verification_type: str, verification_id: int, user: CustomUser) -> Dict[str, Any]:
        """
        Handle verification failure with appropriate actions.
        
        Args:
            verification_type: 'identity' or 'location'
            verification_id: Verification record ID
            user: User instance
            
        Returns:
            Dict containing failure handling results
        """
        try:
            if verification_type == 'identity':
                verification = IdentityVerification.objects.get(id=verification_id)
                return self._handle_identity_failure(verification, user)
            elif verification_type == 'location':
                verification = LocationVerification.objects.get(id=verification_id)
                return self._handle_location_failure(verification, user)
            else:
                return {
                    'success': False,
                    'error': 'Invalid verification type'
                }
                
        except (IdentityVerification.DoesNotExist, LocationVerification.DoesNotExist):
            return {
                'success': False,
                'error': 'Verification record not found'
            }
        except Exception as e:
            logger.error(f"Error handling verification failure: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def _handle_identity_failure(self, verification: IdentityVerification, user: CustomUser) -> Dict[str, Any]:
        """Handle identity verification failure."""
        actions_taken = []
        
        # Check if user can retry
        if verification.can_retry:
            actions_taken.append('User can retry verification')
        else:
            # Notify admins for manual review
            self._notify_admins_identity_failure(verification, user)
            actions_taken.append('Admin notification sent for manual review')
        
        # Log the failure
        logger.warning(f"Identity verification failed for user {user.id}: {verification.failure_reason}")
        
        return {
            'success': True,
            'actions_taken': actions_taken,
            'can_retry': verification.can_retry,
            'failure_reason': verification.failure_reason
        }
    
    def _handle_location_failure(self, verification: LocationVerification, user: CustomUser) -> Dict[str, Any]:
        """Handle location verification failure."""
        actions_taken = []
        
        # Check if it's a location restriction issue
        if 'not in allowed' in (verification.failure_reason or '').lower():
            # Suggest secure link for international candidates
            actions_taken.append('Secure link option available for international access')
        else:
            # Notify admins for technical issues
            self._notify_admins_location_failure(verification, user)
            actions_taken.append('Admin notification sent for technical review')
        
        # Log the failure
        logger.warning(f"Location verification failed for user {user.id}: {verification.failure_reason}")
        
        return {
            'success': True,
            'actions_taken': actions_taken,
            'failure_reason': verification.failure_reason,
            'can_request_secure_link': 'not in allowed' in (verification.failure_reason or '').lower()
        }
    
    def _notify_admins_identity_failure(self, verification: IdentityVerification, user: CustomUser):
        """Send notification to admins about identity verification failure."""
        try:
            # Get admin users
            admin_users = CustomUser.objects.filter(role='admin', is_active=True)
            admin_emails = [admin.email for admin in admin_users if admin.email]
            
            if not admin_emails:
                logger.warning("No admin emails found for identity verification failure notification")
                return
            
            # Prepare email context
            context = {
                'user': user,
                'verification': verification,
                'failure_reason': verification.failure_reason,
                'attempts': verification.verification_attempts,
                'admin_url': f"{settings.SITE_URL}/admin/users/identityverification/{verification.id}/change/"
            }
            
            # Send email
            subject = f"Identity Verification Failure - {user.username}"
            message = render_to_string('emails/identity_verification_failure.txt', context)
            
            send_mail(
                subject=subject,
                message=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=admin_emails,
                fail_silently=False
            )
            
            logger.info(f"Identity verification failure notification sent for user {user.id}")
            
        except Exception as e:
            logger.error(f"Error sending identity verification failure notification: {str(e)}")
    
    def _notify_admins_location_failure(self, verification: LocationVerification, user: CustomUser):
        """Send notification to admins about location verification failure."""
        try:
            # Get admin users
            admin_users = CustomUser.objects.filter(role='admin', is_active=True)
            admin_emails = [admin.email for admin in admin_users if admin.email]
            
            if not admin_emails:
                logger.warning("No admin emails found for location verification failure notification")
                return
            
            # Prepare email context
            context = {
                'user': user,
                'verification': verification,
                'failure_reason': verification.failure_reason,
                'ip_address': verification.ip_address,
                'location': f"{verification.city}, {verification.country_name}" if verification.city else verification.country_name,
                'admin_url': f"{settings.SITE_URL}/admin/users/locationverification/{verification.id}/change/"
            }
            
            # Send email
            subject = f"Location Verification Issue - {user.username}"
            message = render_to_string('emails/location_verification_failure.txt', context)
            
            send_mail(
                subject=subject,
                message=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=admin_emails,
                fail_silently=False
            )
            
            logger.info(f"Location verification failure notification sent for user {user.id}")
            
        except Exception as e:
            logger.error(f"Error sending location verification failure notification: {str(e)}")
    
    def bypass_verification(self, user: CustomUser, verification_type: str, reason: str, admin_user: CustomUser) -> Dict[str, Any]:
        """
        Bypass verification for a user (admin only).
        
        Args:
            user: Target user
            verification_type: 'identity', 'location', or 'both'
            reason: Reason for bypass
            admin_user: Admin user performing the bypass
            
        Returns:
            Dict containing bypass results
        """
        try:
            bypassed_verifications = []
            
            # Bypass identity verification
            if verification_type in ['identity', 'both']:
                identity_verification, created = IdentityVerification.objects.get_or_create(
                    user=user,
                    defaults={'status': 'bypassed'}
                )
                identity_verification.status = 'bypassed'
                identity_verification.verified_by = admin_user
                identity_verification.failure_reason = f"Bypassed by admin ({admin_user.username}): {reason}"
                identity_verification.verified_at = timezone.now()
                identity_verification.save()
                bypassed_verifications.append('identity')
            
            # Bypass location verification
            if verification_type in ['location', 'both']:
                location_verification, created = LocationVerification.objects.get_or_create(
                    user=user,
                    defaults={
                        'status': 'bypassed',
                        'ip_address': '0.0.0.0'
                    }
                )
                location_verification.status = 'bypassed'
                location_verification.is_location_valid = True
                location_verification.failure_reason = f"Bypassed by admin ({admin_user.username}): {reason}"
                location_verification.verified_at = timezone.now()
                location_verification.save()
                bypassed_verifications.append('location')
            
            # Log the bypass action
            logger.info(f"Verification bypass performed by {admin_user.username} for user {user.username}: {verification_type} - {reason}")
            
            # Send notification to user
            self._notify_user_verification_bypass(user, verification_type, reason)
            
            return {
                'success': True,
                'message': f'Verification bypass completed for {verification_type}',
                'bypassed_verifications': bypassed_verifications,
                'bypassed_by': admin_user.username,
                'reason': reason,
                'timestamp': timezone.now()
            }
            
        except Exception as e:
            logger.error(f"Error bypassing verification: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def _notify_user_verification_bypass(self, user: CustomUser, verification_type: str, reason: str):
        """Notify user about verification bypass."""
        try:
            if not user.email:
                return
            
            context = {
                'user': user,
                'verification_type': verification_type,
                'reason': reason
            }
            
            subject = "Verification Status Updated"
            message = render_to_string('emails/verification_bypass_notification.txt', context)
            
            send_mail(
                subject=subject,
                message=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=True
            )
            
        except Exception as e:
            logger.error(f"Error sending verification bypass notification: {str(e)}")
    
    def get_verification_analytics(self) -> Dict[str, Any]:
        """Get verification analytics for admin dashboard."""
        try:
            # Identity verification stats
            identity_stats = {
                'total': IdentityVerification.objects.count(),
                'verified': IdentityVerification.objects.filter(status__in=['verified', 'bypassed']).count(),
                'failed': IdentityVerification.objects.filter(status='failed').count(),
                'pending': IdentityVerification.objects.filter(status='pending').count(),
                'in_progress': IdentityVerification.objects.filter(status='in_progress').count()
            }
            
            # Location verification stats
            location_stats = {
                'total': LocationVerification.objects.count(),
                'verified': LocationVerification.objects.filter(status__in=['verified', 'bypassed']).count(),
                'failed': LocationVerification.objects.filter(status='failed').count(),
                'pending': LocationVerification.objects.filter(status='pending').count()
            }
            
            # Calculate success rates
            identity_stats['success_rate'] = (
                (identity_stats['verified'] / identity_stats['total'] * 100) 
                if identity_stats['total'] > 0 else 0
            )
            
            location_stats['success_rate'] = (
                (location_stats['verified'] / location_stats['total'] * 100) 
                if location_stats['total'] > 0 else 0
            )
            
            # Get recent failures
            recent_identity_failures = IdentityVerification.objects.filter(
                status='failed'
            ).order_by('-updated_at')[:5]
            
            recent_location_failures = LocationVerification.objects.filter(
                status='failed'
            ).order_by('-updated_at')[:5]
            
            return {
                'identity_verification': identity_stats,
                'location_verification': location_stats,
                'recent_failures': {
                    'identity': [
                        {
                            'user': v.user.username,
                            'reason': v.failure_reason,
                            'attempts': v.verification_attempts,
                            'timestamp': v.updated_at
                        } for v in recent_identity_failures
                    ],
                    'location': [
                        {
                            'user': v.user.username,
                            'reason': v.failure_reason,
                            'location': f"{v.city}, {v.country_name}" if v.city else v.country_name,
                            'timestamp': v.updated_at
                        } for v in recent_location_failures
                    ]
                },
                'generated_at': timezone.now()
            }
            
        except Exception as e:
            logger.error(f"Error generating verification analytics: {str(e)}")
            return {
                'error': str(e),
                'generated_at': timezone.now()
            }