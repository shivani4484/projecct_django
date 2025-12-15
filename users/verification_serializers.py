"""
Serializers for identity and location verification.
"""

from rest_framework import serializers
from django.core.files.uploadedfile import InMemoryUploadedFile
from .models import IdentityVerification, LocationVerification


class IdentityVerificationSerializer(serializers.ModelSerializer):
    """Serializer for identity verification."""
    
    id_document = serializers.ImageField(write_only=True, required=True)
    live_photo = serializers.ImageField(write_only=True, required=True)
    
    class Meta:
        model = IdentityVerification
        fields = [
            'id', 'status', 'face_match_score', 'face_match_threshold',
            'document_quality_score', 'verification_attempts', 'failure_reason',
            'verified_at', 'created_at', 'updated_at', 'id_document', 'live_photo'
        ]
        read_only_fields = [
            'id', 'status', 'face_match_score', 'document_quality_score',
            'verification_attempts', 'failure_reason', 'verified_at',
            'created_at', 'updated_at'
        ]
    
    def validate_id_document(self, value):
        """Validate ID document file."""
        if not value:
            raise serializers.ValidationError("ID document is required.")
        
        # Check file size (max 10MB)
        if value.size > 10 * 1024 * 1024:
            raise serializers.ValidationError("ID document file size must be less than 10MB.")
        
        # Check file type
        allowed_types = ['image/jpeg', 'image/jpg', 'image/png']
        if value.content_type not in allowed_types:
            raise serializers.ValidationError("ID document must be a JPEG or PNG image.")
        
        return value
    
    def validate_live_photo(self, value):
        """Validate live photo file."""
        if not value:
            raise serializers.ValidationError("Live photo is required.")
        
        # Check file size (max 10MB)
        if value.size > 10 * 1024 * 1024:
            raise serializers.ValidationError("Live photo file size must be less than 10MB.")
        
        # Check file type
        allowed_types = ['image/jpeg', 'image/jpg', 'image/png']
        if value.content_type not in allowed_types:
            raise serializers.ValidationError("Live photo must be a JPEG or PNG image.")
        
        return value


class LocationVerificationSerializer(serializers.ModelSerializer):
    """Serializer for location verification."""
    
    expected_countries = serializers.ListField(
        child=serializers.CharField(max_length=2),
        write_only=True,
        required=False,
        help_text="List of allowed country codes (e.g., ['US', 'CA', 'GB'])"
    )
    
    class Meta:
        model = LocationVerification
        fields = [
            'id', 'ip_address', 'country_code', 'country_name', 'city',
            'latitude', 'longitude', 'expected_country_codes', 'status',
            'is_location_valid', 'failure_reason', 'verified_at',
            'created_at', 'updated_at', 'expected_countries'
        ]
        read_only_fields = [
            'id', 'ip_address', 'country_code', 'country_name', 'city',
            'latitude', 'longitude', 'status', 'is_location_valid',
            'failure_reason', 'verified_at', 'created_at', 'updated_at'
        ]


class SecureLinkRequestSerializer(serializers.Serializer):
    """Serializer for secure link generation request."""
    
    exam_id = serializers.IntegerField(required=True)
    
    def validate_exam_id(self, value):
        """Validate exam ID exists."""
        from exams.models import Exam
        
        try:
            Exam.objects.get(id=value)
        except Exam.DoesNotExist:
            raise serializers.ValidationError("Exam does not exist.")
        
        return value


class SecureLinkResponseSerializer(serializers.Serializer):
    """Serializer for secure link generation response."""
    
    success = serializers.BooleanField()
    token = serializers.CharField(required=False)
    expires_at = serializers.DateTimeField(required=False)
    verification_id = serializers.IntegerField(required=False)
    error = serializers.CharField(required=False)


class SecureLinkValidationSerializer(serializers.Serializer):
    """Serializer for secure link validation."""
    
    token = serializers.CharField(required=True)
    exam_id = serializers.IntegerField(required=True)
    
    def validate_token(self, value):
        """Validate token format."""
        if not value or len(value) < 10:
            raise serializers.ValidationError("Invalid token format.")
        return value


class VerificationStatusSerializer(serializers.Serializer):
    """Serializer for verification status response."""
    
    identity_verified = serializers.BooleanField()
    location_verified = serializers.BooleanField()
    identity_verification = IdentityVerificationSerializer(required=False)
    location_verification = LocationVerificationSerializer(required=False)
    can_take_exam = serializers.BooleanField()
    verification_issues = serializers.ListField(
        child=serializers.CharField(),
        required=False
    )


class VerificationBypassSerializer(serializers.Serializer):
    """Serializer for verification bypass (admin only)."""
    
    user_id = serializers.IntegerField(required=True)
    verification_type = serializers.ChoiceField(
        choices=['identity', 'location', 'both'],
        required=True
    )
    reason = serializers.CharField(required=True, max_length=500)
    
    def validate_user_id(self, value):
        """Validate user exists."""
        from .models import CustomUser
        
        try:
            CustomUser.objects.get(id=value)
        except CustomUser.DoesNotExist:
            raise serializers.ValidationError("User does not exist.")
        
        return value