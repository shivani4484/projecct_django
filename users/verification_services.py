"""
Identity and location verification services.
"""

import cv2
import numpy as np
import requests
import secrets
import hashlib
from datetime import datetime, timedelta
from typing import Dict, Tuple, Optional, Any, List
from django.conf import settings
from django.utils import timezone
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from PIL import Image, ImageEnhance
import ipaddress
import json
import logging

from .models import IdentityVerification, LocationVerification, CustomUser

logger = logging.getLogger(__name__)


class ImageProcessingService:
    """Service for image processing and quality validation."""
    
    @staticmethod
    def validate_image_quality(image_path: str) -> Dict[str, Any]:
        """
        Validate image quality for verification purposes.
        
        Args:
            image_path: Path to the image file
            
        Returns:
            Dict containing quality metrics and validation result
        """
        try:
            # Load image using OpenCV
            image = cv2.imread(image_path)
            if image is None:
                return {
                    'is_valid': False,
                    'quality_score': 0.0,
                    'issues': ['Unable to load image']
                }
            
            # Convert to grayscale for analysis
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            
            # Check image dimensions
            height, width = gray.shape
            min_dimension = min(height, width)
            
            issues = []
            quality_metrics = {}
            
            # Dimension check
            if min_dimension < 300:
                issues.append('Image resolution too low (minimum 300px)')
            quality_metrics['resolution'] = min_dimension
            
            # Blur detection using Laplacian variance
            blur_score = cv2.Laplacian(gray, cv2.CV_64F).var()
            if blur_score < 100:
                issues.append('Image appears blurry')
            quality_metrics['blur_score'] = blur_score
            
            # Brightness check
            brightness = np.mean(gray)
            if brightness < 50:
                issues.append('Image too dark')
            elif brightness > 200:
                issues.append('Image too bright')
            quality_metrics['brightness'] = brightness
            
            # Contrast check
            contrast = np.std(gray)
            if contrast < 30:
                issues.append('Image has low contrast')
            quality_metrics['contrast'] = contrast
            
            # Calculate overall quality score (0-1)
            quality_score = min(1.0, (
                min(1.0, min_dimension / 500) * 0.3 +
                min(1.0, blur_score / 500) * 0.4 +
                min(1.0, abs(brightness - 128) / 128) * 0.15 +
                min(1.0, contrast / 100) * 0.15
            ))
            
            return {
                'is_valid': len(issues) == 0 and quality_score > 0.6,
                'quality_score': quality_score,
                'issues': issues,
                'metrics': quality_metrics
            }
            
        except Exception as e:
            logger.error(f"Error validating image quality: {str(e)}")
            return {
                'is_valid': False,
                'quality_score': 0.0,
                'issues': [f'Error processing image: {str(e)}']
            }
    
    @staticmethod
    def preprocess_image(image_path: str) -> str:
        """
        Preprocess image for better face detection.
        
        Args:
            image_path: Path to the original image
            
        Returns:
            Path to the preprocessed image
        """
        try:
            # Load image using PIL
            with Image.open(image_path) as img:
                # Convert to RGB if necessary
                if img.mode != 'RGB':
                    img = img.convert('RGB')
                
                # Enhance image
                enhancer = ImageEnhance.Contrast(img)
                img = enhancer.enhance(1.2)
                
                enhancer = ImageEnhance.Brightness(img)
                img = enhancer.enhance(1.1)
                
                # Resize if too large (max 1024px on longest side)
                max_size = 1024
                if max(img.size) > max_size:
                    ratio = max_size / max(img.size)
                    new_size = tuple(int(dim * ratio) for dim in img.size)
                    img = img.resize(new_size, Image.Resampling.LANCZOS)
                
                # Save preprocessed image
                processed_path = image_path.replace('.', '_processed.')
                img.save(processed_path, 'JPEG', quality=90)
                
                return processed_path
                
        except Exception as e:
            logger.error(f"Error preprocessing image: {str(e)}")
            return image_path  # Return original if preprocessing fails


class FaceDetectionService:
    """Service for face detection and matching."""
    
    def __init__(self):
        """Initialize face detection service with OpenCV cascades."""
        try:
            # Load face cascade classifier
            self.face_cascade = cv2.CascadeClassifier(
                cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
            )
            self.eye_cascade = cv2.CascadeClassifier(
                cv2.data.haarcascades + 'haarcascade_eye.xml'
            )
        except Exception as e:
            logger.error(f"Error loading face detection models: {str(e)}")
            self.face_cascade = None
            self.eye_cascade = None
    
    def detect_faces(self, image_path: str) -> Dict[str, Any]:
        """
        Detect faces in an image.
        
        Args:
            image_path: Path to the image file
            
        Returns:
            Dict containing detection results
        """
        try:
            if not self.face_cascade:
                return {
                    'faces_detected': 0,
                    'has_single_face': False,
                    'face_coordinates': [],
                    'error': 'Face detection model not loaded'
                }
            
            # Load and process image
            image = cv2.imread(image_path)
            if image is None:
                return {
                    'faces_detected': 0,
                    'has_single_face': False,
                    'face_coordinates': [],
                    'error': 'Unable to load image'
                }
            
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            
            # Detect faces
            faces = self.face_cascade.detectMultiScale(
                gray,
                scaleFactor=1.1,
                minNeighbors=5,
                minSize=(30, 30)
            )
            
            face_coordinates = []
            for (x, y, w, h) in faces:
                face_coordinates.append({
                    'x': int(x),
                    'y': int(y),
                    'width': int(w),
                    'height': int(h)
                })
            
            return {
                'faces_detected': len(faces),
                'has_single_face': len(faces) == 1,
                'face_coordinates': face_coordinates,
                'error': None
            }
            
        except Exception as e:
            logger.error(f"Error detecting faces: {str(e)}")
            return {
                'faces_detected': 0,
                'has_single_face': False,
                'face_coordinates': [],
                'error': str(e)
            }
    
    def compare_faces(self, image1_path: str, image2_path: str) -> Dict[str, Any]:
        """
        Compare two face images for similarity.
        
        Args:
            image1_path: Path to first image (ID document)
            image2_path: Path to second image (live photo)
            
        Returns:
            Dict containing comparison results
        """
        try:
            # Detect faces in both images
            face1_result = self.detect_faces(image1_path)
            face2_result = self.detect_faces(image2_path)
            
            if not face1_result['has_single_face']:
                return {
                    'match_score': 0.0,
                    'is_match': False,
                    'error': 'ID document must contain exactly one face'
                }
            
            if not face2_result['has_single_face']:
                return {
                    'match_score': 0.0,
                    'is_match': False,
                    'error': 'Live photo must contain exactly one face'
                }
            
            # Load images and extract face regions
            img1 = cv2.imread(image1_path)
            img2 = cv2.imread(image2_path)
            
            face1_coords = face1_result['face_coordinates'][0]
            face2_coords = face2_result['face_coordinates'][0]
            
            # Extract face regions
            face1 = img1[
                face1_coords['y']:face1_coords['y'] + face1_coords['height'],
                face1_coords['x']:face1_coords['x'] + face1_coords['width']
            ]
            face2 = img2[
                face2_coords['y']:face2_coords['y'] + face2_coords['height'],
                face2_coords['x']:face2_coords['x'] + face2_coords['width']
            ]
            
            # Resize faces to same size for comparison
            face1_resized = cv2.resize(face1, (100, 100))
            face2_resized = cv2.resize(face2, (100, 100))
            
            # Convert to grayscale
            face1_gray = cv2.cvtColor(face1_resized, cv2.COLOR_BGR2GRAY)
            face2_gray = cv2.cvtColor(face2_resized, cv2.COLOR_BGR2GRAY)
            
            # Calculate histogram correlation
            hist1 = cv2.calcHist([face1_gray], [0], None, [256], [0, 256])
            hist2 = cv2.calcHist([face2_gray], [0], None, [256], [0, 256])
            
            correlation = cv2.compareHist(hist1, hist2, cv2.HISTCMP_CORREL)
            
            # Calculate structural similarity (simplified)
            # This is a basic implementation - in production, use more sophisticated methods
            diff = cv2.absdiff(face1_gray, face2_gray)
            similarity = 1.0 - (np.mean(diff) / 255.0)
            
            # Combine metrics for final score
            match_score = (correlation * 0.6 + similarity * 0.4)
            match_score = max(0.0, min(1.0, match_score))  # Clamp to 0-1
            
            return {
                'match_score': match_score,
                'is_match': match_score > 0.7,  # Default threshold
                'error': None,
                'details': {
                    'correlation': correlation,
                    'similarity': similarity
                }
            }
            
        except Exception as e:
            logger.error(f"Error comparing faces: {str(e)}")
            return {
                'match_score': 0.0,
                'is_match': False,
                'error': str(e)
            }


class GeolocationService:
    """Service for IP geolocation and location validation."""
    
    # List of geolocation providers for fallback
    GEOLOCATION_PROVIDERS = [
        {
            'name': 'ip-api',
            'url': 'http://ip-api.com/json/{ip}',
            'fields': {
                'country_code': 'countryCode',
                'country_name': 'country',
                'city': 'city',
                'latitude': 'lat',
                'longitude': 'lon'
            },
            'success_field': 'status',
            'success_value': 'success'
        },
        {
            'name': 'ipapi',
            'url': 'https://ipapi.co/{ip}/json/',
            'fields': {
                'country_code': 'country_code',
                'country_name': 'country_name',
                'city': 'city',
                'latitude': 'latitude',
                'longitude': 'longitude'
            },
            'success_field': 'error',
            'success_value': False  # Success when error is False
        }
    ]
    
    @classmethod
    def get_location_from_ip(cls, ip_address: str) -> Dict[str, Any]:
        """
        Get location information from IP address using multiple providers.
        
        Args:
            ip_address: IP address to lookup
            
        Returns:
            Dict containing location information
        """
        try:
            # Skip localhost/private IPs
            if cls._is_private_ip(ip_address):
                return {
                    'country_code': 'XX',
                    'country_name': 'Local/Private',
                    'city': 'Local',
                    'latitude': None,
                    'longitude': None,
                    'provider': 'local',
                    'error': None
                }
            
            # Try each provider until one succeeds
            for provider in cls.GEOLOCATION_PROVIDERS:
                try:
                    result = cls._query_provider(ip_address, provider)
                    if result and not result.get('error'):
                        result['provider'] = provider['name']
                        return result
                except Exception as e:
                    logger.warning(f"Provider {provider['name']} failed: {str(e)}")
                    continue
            
            # If all providers fail
            return {
                'country_code': None,
                'country_name': None,
                'city': None,
                'latitude': None,
                'longitude': None,
                'provider': None,
                'error': 'All geolocation providers failed'
            }
                
        except Exception as e:
            logger.error(f"Unexpected error in geolocation: {str(e)}")
            return {
                'country_code': None,
                'country_name': None,
                'city': None,
                'latitude': None,
                'longitude': None,
                'provider': None,
                'error': str(e)
            }
    
    @staticmethod
    def _is_private_ip(ip_address: str) -> bool:
        """Check if IP address is private/local."""
        if ip_address in ['127.0.0.1', 'localhost', '::1']:
            return True
        
        # Check private IP ranges
        private_ranges = [
            '192.168.',
            '10.',
            '172.16.', '172.17.', '172.18.', '172.19.',
            '172.20.', '172.21.', '172.22.', '172.23.',
            '172.24.', '172.25.', '172.26.', '172.27.',
            '172.28.', '172.29.', '172.30.', '172.31.'
        ]
        
        return any(ip_address.startswith(prefix) for prefix in private_ranges)
    
    @staticmethod
    def _query_provider(ip_address: str, provider: dict) -> Dict[str, Any]:
        """Query a specific geolocation provider."""
        url = provider['url'].format(ip=ip_address)
        
        response = requests.get(url, timeout=5)
        
        if response.status_code != 200:
            return {
                'error': f'HTTP {response.status_code} from {provider["name"]}'
            }
        
        data = response.json()
        
        # Check if request was successful
        success_field = provider.get('success_field')
        success_value = provider.get('success_value')
        
        if success_field:
            actual_value = data.get(success_field)
            if success_value is False:
                # Success when field is False (like error field)
                if actual_value:
                    return {
                        'error': f'{provider["name"]}: {actual_value}'
                    }
            else:
                # Success when field matches value
                if actual_value != success_value:
                    return {
                        'error': f'{provider["name"]}: {data.get("message", "Request failed")}'
                    }
        
        # Extract location data
        fields = provider['fields']
        result = {}
        
        for our_field, provider_field in fields.items():
            result[our_field] = data.get(provider_field)
        
        result['error'] = None
        return result
    
    @staticmethod
    def validate_location(country_code: str, expected_countries: list) -> Dict[str, Any]:
        """
        Validate if location is in expected countries with detailed results.
        
        Args:
            country_code: Country code from geolocation
            expected_countries: List of allowed country codes
            
        Returns:
            Dict with validation results and details
        """
        if not country_code:
            return {
                'is_valid': False,
                'reason': 'No country code available',
                'country_code': country_code,
                'expected_countries': expected_countries
            }
        
        if not expected_countries:
            return {
                'is_valid': True,
                'reason': 'No location restrictions',
                'country_code': country_code,
                'expected_countries': expected_countries
            }
        
        # Normalize country codes for comparison
        normalized_country = country_code.upper()
        normalized_expected = [c.upper() for c in expected_countries]
        
        is_valid = normalized_country in normalized_expected
        
        return {
            'is_valid': is_valid,
            'reason': 'Location allowed' if is_valid else f'Country {country_code} not in allowed list',
            'country_code': country_code,
            'expected_countries': expected_countries
        }
    
    @staticmethod
    def get_country_info(country_code: str) -> Dict[str, Any]:
        """
        Get additional country information.
        
        Args:
            country_code: ISO country code
            
        Returns:
            Dict with country information
        """
        # Basic country information mapping
        country_info = {
            'US': {'name': 'United States', 'timezone': 'America/New_York'},
            'CA': {'name': 'Canada', 'timezone': 'America/Toronto'},
            'GB': {'name': 'United Kingdom', 'timezone': 'Europe/London'},
            'IN': {'name': 'India', 'timezone': 'Asia/Kolkata'},
            'AU': {'name': 'Australia', 'timezone': 'Australia/Sydney'},
            'DE': {'name': 'Germany', 'timezone': 'Europe/Berlin'},
            'FR': {'name': 'France', 'timezone': 'Europe/Paris'},
            'JP': {'name': 'Japan', 'timezone': 'Asia/Tokyo'},
            'CN': {'name': 'China', 'timezone': 'Asia/Shanghai'},
            'BR': {'name': 'Brazil', 'timezone': 'America/Sao_Paulo'},
        }
        
        return country_info.get(country_code.upper(), {
            'name': 'Unknown',
            'timezone': 'UTC'
        })


class IPTrackingService:
    """Service for IP address tracking and analysis."""
    
    @staticmethod
    def analyze_ip_address(ip_address: str) -> Dict[str, Any]:
        """
        Analyze IP address for security and location information.
        
        Args:
            ip_address: IP address to analyze
            
        Returns:
            Dict containing IP analysis results
        """
        try:
            # Parse IP address
            ip_obj = ipaddress.ip_address(ip_address)
            
            analysis = {
                'ip_address': ip_address,
                'ip_version': ip_obj.version,
                'is_private': ip_obj.is_private,
                'is_loopback': ip_obj.is_loopback,
                'is_multicast': ip_obj.is_multicast,
                'is_reserved': ip_obj.is_reserved,
                'is_global': ip_obj.is_global,
                'risk_level': 'low',
                'risk_factors': [],
                'recommendations': []
            }
            
            # Analyze risk factors
            if ip_obj.is_private:
                analysis['risk_factors'].append('Private IP address')
                analysis['recommendations'].append('Verify user is accessing from expected network')
            
            if ip_obj.is_loopback:
                analysis['risk_factors'].append('Loopback address')
                analysis['risk_level'] = 'high'
                analysis['recommendations'].append('User appears to be testing locally')
            
            # Check for common VPN/Proxy IP ranges (simplified)
            vpn_indicators = IPTrackingService._check_vpn_indicators(ip_address)
            if vpn_indicators['is_likely_vpn']:
                analysis['risk_factors'].extend(vpn_indicators['indicators'])
                analysis['risk_level'] = 'medium'
                analysis['recommendations'].append('Possible VPN/Proxy usage detected')
            
            return analysis
            
        except ValueError as e:
            return {
                'ip_address': ip_address,
                'error': f'Invalid IP address: {str(e)}',
                'risk_level': 'high',
                'risk_factors': ['Invalid IP format'],
                'recommendations': ['Verify IP address format']
            }
        except Exception as e:
            logger.error(f"Error analyzing IP address {ip_address}: {str(e)}")
            return {
                'ip_address': ip_address,
                'error': str(e),
                'risk_level': 'unknown',
                'risk_factors': ['Analysis failed'],
                'recommendations': ['Manual review required']
            }
    
    @staticmethod
    def _check_vpn_indicators(ip_address: str) -> Dict[str, Any]:
        """
        Check for VPN/Proxy indicators (simplified implementation).
        
        Args:
            ip_address: IP address to check
            
        Returns:
            Dict containing VPN detection results
        """
        # This is a simplified implementation
        # In production, use specialized VPN detection services
        
        indicators = []
        is_likely_vpn = False
        
        # Check against known VPN/Proxy ranges (simplified)
        # In production, maintain a comprehensive database
        known_vpn_ranges = [
            '185.220.',  # Tor exit nodes (example)
            '198.98.',   # Common VPN provider range (example)
        ]
        
        for vpn_range in known_vpn_ranges:
            if ip_address.startswith(vpn_range):
                indicators.append(f'IP in known VPN range: {vpn_range}')
                is_likely_vpn = True
        
        # Additional checks could include:
        # - ASN (Autonomous System Number) analysis
        # - Reverse DNS lookup patterns
        # - Port scanning detection
        # - Connection timing analysis
        
        return {
            'is_likely_vpn': is_likely_vpn,
            'indicators': indicators,
            'confidence': 0.7 if is_likely_vpn else 0.1
        }
    
    @staticmethod
    def track_ip_history(user_id: int, ip_address: str) -> Dict[str, Any]:
        """
        Track IP address history for a user.
        
        Args:
            user_id: User ID
            ip_address: IP address to track
            
        Returns:
            Dict containing tracking results
        """
        try:
            from .models import LocationVerification
            
            # Get recent IP addresses for this user
            recent_verifications = LocationVerification.objects.filter(
                user_id=user_id
            ).order_by('-created_at')[:10]
            
            ip_history = []
            for verification in recent_verifications:
                ip_history.append({
                    'ip_address': verification.ip_address,
                    'country': verification.country_name,
                    'city': verification.city,
                    'timestamp': verification.created_at,
                    'status': verification.status
                })
            
            # Analyze patterns
            unique_ips = set(v.ip_address for v in recent_verifications)
            unique_countries = set(v.country_code for v in recent_verifications if v.country_code)
            
            # Check for suspicious patterns
            suspicious_patterns = []
            
            if len(unique_countries) > 3:
                suspicious_patterns.append('Multiple countries in recent history')
            
            if len(unique_ips) > 5:
                suspicious_patterns.append('Multiple IP addresses in recent history')
            
            # Check for rapid location changes
            if len(recent_verifications) >= 2:
                latest = recent_verifications[0]
                previous = recent_verifications[1]
                
                if (latest.country_code != previous.country_code and 
                    latest.country_code and previous.country_code):
                    time_diff = (latest.created_at - previous.created_at).total_seconds()
                    if time_diff < 3600:  # Less than 1 hour
                        suspicious_patterns.append('Rapid location change detected')
            
            return {
                'current_ip': ip_address,
                'ip_history': ip_history,
                'unique_ips_count': len(unique_ips),
                'unique_countries_count': len(unique_countries),
                'suspicious_patterns': suspicious_patterns,
                'risk_score': len(suspicious_patterns) * 0.3  # Simple risk scoring
            }
            
        except Exception as e:
            logger.error(f"Error tracking IP history: {str(e)}")
            return {
                'current_ip': ip_address,
                'error': str(e),
                'risk_score': 0.5  # Medium risk when analysis fails
            }
    
    @staticmethod
    def get_connection_metadata(request) -> Dict[str, Any]:
        """
        Extract connection metadata from request.
        
        Args:
            request: Django request object
            
        Returns:
            Dict containing connection metadata
        """
        try:
            # Extract various headers and metadata
            metadata = {
                'user_agent': request.META.get('HTTP_USER_AGENT', ''),
                'accept_language': request.META.get('HTTP_ACCEPT_LANGUAGE', ''),
                'accept_encoding': request.META.get('HTTP_ACCEPT_ENCODING', ''),
                'connection': request.META.get('HTTP_CONNECTION', ''),
                'host': request.META.get('HTTP_HOST', ''),
                'referer': request.META.get('HTTP_REFERER', ''),
                'x_forwarded_for': request.META.get('HTTP_X_FORWARDED_FOR', ''),
                'x_real_ip': request.META.get('HTTP_X_REAL_IP', ''),
                'remote_addr': request.META.get('REMOTE_ADDR', ''),
                'server_name': request.META.get('SERVER_NAME', ''),
                'server_port': request.META.get('SERVER_PORT', ''),
                'request_method': request.method,
                'is_secure': request.is_secure(),
                'timestamp': timezone.now().isoformat()
            }
            
            # Analyze user agent for suspicious patterns
            user_agent = metadata['user_agent'].lower()
            suspicious_ua_patterns = [
                'bot', 'crawler', 'spider', 'scraper', 'automated',
                'curl', 'wget', 'python', 'requests', 'urllib'
            ]
            
            metadata['suspicious_user_agent'] = any(
                pattern in user_agent for pattern in suspicious_ua_patterns
            )
            
            return metadata
            
        except Exception as e:
            logger.error(f"Error extracting connection metadata: {str(e)}")
            return {
                'error': str(e),
                'timestamp': timezone.now().isoformat()
            }
    
    @staticmethod
    def validate_location(country_code: str, expected_countries: list) -> bool:
        """
        Validate if location is in expected countries.
        
        Args:
            country_code: Country code from geolocation
            expected_countries: List of allowed country codes
            
        Returns:
            True if location is valid, False otherwise
        """
        if not country_code or not expected_countries:
            return False
        
        return country_code.upper() in [c.upper() for c in expected_countries]


class SecureLinkService:
    """Service for generating secure access links for international candidates."""
    
    # Token configuration
    DEFAULT_VALIDITY_HOURS = 24
    MAX_VALIDITY_HOURS = 168  # 7 days
    TOKEN_VERSION = 'v1'
    
    @classmethod
    def generate_secure_token(cls, user_id: int, exam_id: int, valid_hours: int = None) -> Dict[str, Any]:
        """
        Generate a secure token for international candidate access.
        
        Args:
            user_id: User ID
            exam_id: Exam ID
            valid_hours: Token validity in hours (default: 24)
            
        Returns:
            Dict containing token and metadata
        """
        try:
            # Validate inputs
            if valid_hours is None:
                valid_hours = cls.DEFAULT_VALIDITY_HOURS
            
            if valid_hours > cls.MAX_VALIDITY_HOURS:
                valid_hours = cls.MAX_VALIDITY_HOURS
            
            # Create timestamp and expiry
            now = timezone.now()
            timestamp = int(now.timestamp())
            expiry_timestamp = int((now + timedelta(hours=valid_hours)).timestamp())
            
            # Generate random data for uniqueness
            random_data = secrets.token_hex(16)
            
            # Create token payload with version
            payload = f"{cls.TOKEN_VERSION}:{user_id}:{exam_id}:{timestamp}:{expiry_timestamp}:{random_data}"
            
            # Hash the payload with secret key
            secret_key = getattr(settings, 'SECRET_KEY', 'default-secret')
            token_hash = hashlib.sha256(f"{payload}:{secret_key}".encode()).hexdigest()
            
            # Combine payload and hash
            token = f"{payload}:{token_hash}"
            
            return {
                'success': True,
                'token': token,
                'created_at': now,
                'expires_at': now + timedelta(hours=valid_hours),
                'valid_hours': valid_hours,
                'error': None
            }
            
        except Exception as e:
            logger.error(f"Error generating secure token: {str(e)}")
            return {
                'success': False,
                'token': None,
                'error': str(e)
            }
    
    @classmethod
    def validate_secure_token(cls, token: str, user_id: int = None, exam_id: int = None) -> Dict[str, Any]:
        """
        Validate a secure token with enhanced security checks.
        
        Args:
            token: Token to validate
            user_id: Expected user ID (optional for initial validation)
            exam_id: Expected exam ID (optional for initial validation)
            
        Returns:
            Dict containing validation result and token data
        """
        try:
            # Split token into parts
            parts = token.split(':')
            if len(parts) != 7:
                return {
                    'is_valid': False,
                    'error': 'Invalid token format',
                    'token_data': None
                }
            
            version, token_user_id, token_exam_id, timestamp, expiry_timestamp, random_data, token_hash = parts
            
            # Check token version
            if version != cls.TOKEN_VERSION:
                return {
                    'is_valid': False,
                    'error': f'Unsupported token version: {version}',
                    'token_data': None
                }
            
            # Verify user and exam IDs if provided
            if user_id is not None and int(token_user_id) != user_id:
                return {
                    'is_valid': False,
                    'error': 'Token does not match expected user',
                    'token_data': None
                }
            
            if exam_id is not None and int(token_exam_id) != exam_id:
                return {
                    'is_valid': False,
                    'error': 'Token does not match expected exam',
                    'token_data': None
                }
            
            # Recreate payload and verify hash
            payload = f"{version}:{token_user_id}:{token_exam_id}:{timestamp}:{expiry_timestamp}:{random_data}"
            secret_key = getattr(settings, 'SECRET_KEY', 'default-secret')
            expected_hash = hashlib.sha256(f"{payload}:{secret_key}".encode()).hexdigest()
            
            if token_hash != expected_hash:
                return {
                    'is_valid': False,
                    'error': 'Token signature invalid',
                    'token_data': None
                }
            
            # Check if token is expired
            current_timestamp = int(timezone.now().timestamp())
            if current_timestamp > int(expiry_timestamp):
                return {
                    'is_valid': False,
                    'error': 'Token has expired',
                    'token_data': {
                        'user_id': int(token_user_id),
                        'exam_id': int(token_exam_id),
                        'created_at': datetime.fromtimestamp(int(timestamp), tz=timezone.utc),
                        'expires_at': datetime.fromtimestamp(int(expiry_timestamp), tz=timezone.utc),
                        'is_expired': True
                    }
                }
            
            # Token is valid
            token_data = {
                'user_id': int(token_user_id),
                'exam_id': int(token_exam_id),
                'created_at': datetime.fromtimestamp(int(timestamp), tz=timezone.utc),
                'expires_at': datetime.fromtimestamp(int(expiry_timestamp), tz=timezone.utc),
                'is_expired': False,
                'time_remaining': int(expiry_timestamp) - current_timestamp
            }
            
            return {
                'is_valid': True,
                'error': None,
                'token_data': token_data
            }
            
        except (ValueError, TypeError) as e:
            return {
                'is_valid': False,
                'error': f'Token validation error: {str(e)}',
                'token_data': None
            }
        except Exception as e:
            logger.error(f"Error validating secure token: {str(e)}")
            return {
                'is_valid': False,
                'error': 'Token validation failed',
                'token_data': None
            }
    
    @staticmethod
    def generate_access_url(base_url: str, token: str, exam_id: int) -> str:
        """
        Generate a complete access URL with the secure token.
        
        Args:
            base_url: Base URL of the application
            token: Secure token
            exam_id: Exam ID
            
        Returns:
            Complete access URL
        """
        # Remove trailing slash from base URL
        base_url = base_url.rstrip('/')
        
        # Create the access URL
        access_url = f"{base_url}/exam/{exam_id}/access?token={token}"
        
        return access_url
    
    @classmethod
    def revoke_token(cls, token: str) -> Dict[str, Any]:
        """
        Revoke a secure token (mark as invalid).
        
        Args:
            token: Token to revoke
            
        Returns:
            Dict containing revocation result
        """
        try:
            # Validate token first to get token data
            validation_result = cls.validate_secure_token(token)
            
            if not validation_result['is_valid']:
                return {
                    'success': False,
                    'error': 'Cannot revoke invalid token'
                }
            
            token_data = validation_result['token_data']
            
            # Find and update the location verification record
            from .models import LocationVerification
            
            location_verification = LocationVerification.objects.filter(
                user_id=token_data['user_id'],
                secure_token=token
            ).first()
            
            if location_verification:
                # Clear the token to revoke it
                location_verification.secure_token = None
                location_verification.token_expires_at = timezone.now()
                location_verification.save()
                
                return {
                    'success': True,
                    'message': 'Token revoked successfully',
                    'revoked_at': timezone.now()
                }
            else:
                return {
                    'success': False,
                    'error': 'Token record not found'
                }
                
        except Exception as e:
            logger.error(f"Error revoking token: {str(e)}")
            return {
                'success': False,
                'error': f'Token revocation failed: {str(e)}'
            }


class VerificationService:
    """Main verification service that orchestrates identity and location verification."""
    
    def __init__(self):
        """Initialize verification service with required components."""
        self.image_processor = ImageProcessingService()
        self.face_detector = FaceDetectionService()
        self.geolocation = GeolocationService()
        self.secure_link = SecureLinkService()
        self.ip_tracker = IPTrackingService()
    
    def verify_identity(self, user: CustomUser, id_document_file, live_photo_file) -> Dict[str, Any]:
        """
        Perform complete identity verification.
        
        Args:
            user: User instance
            id_document_file: Uploaded ID document file
            live_photo_file: Live photo file
            
        Returns:
            Dict containing verification results
        """
        try:
            # Get or create identity verification record
            identity_verification, created = IdentityVerification.objects.get_or_create(
                user=user,
                defaults={'status': 'pending'}
            )
            
            # Update attempt count
            identity_verification.verification_attempts += 1
            identity_verification.status = 'in_progress'
            identity_verification.save()
            
            # Save uploaded files
            if id_document_file:
                identity_verification.id_document.save(
                    f'id_doc_{user.id}_{timezone.now().timestamp()}.jpg',
                    id_document_file,
                    save=True
                )
            
            if live_photo_file:
                identity_verification.live_photo.save(
                    f'live_photo_{user.id}_{timezone.now().timestamp()}.jpg',
                    live_photo_file,
                    save=True
                )
            
            # Validate image quality
            id_doc_path = identity_verification.id_document.path
            live_photo_path = identity_verification.live_photo.path
            
            id_quality = self.image_processor.validate_image_quality(id_doc_path)
            live_quality = self.image_processor.validate_image_quality(live_photo_path)
            
            if not id_quality['is_valid']:
                identity_verification.status = 'failed'
                identity_verification.failure_reason = f"ID document quality issues: {', '.join(id_quality['issues'])}"
                identity_verification.save()
                
                return {
                    'success': False,
                    'error': identity_verification.failure_reason,
                    'verification_id': identity_verification.id
                }
            
            if not live_quality['is_valid']:
                identity_verification.status = 'failed'
                identity_verification.failure_reason = f"Live photo quality issues: {', '.join(live_quality['issues'])}"
                identity_verification.save()
                
                return {
                    'success': False,
                    'error': identity_verification.failure_reason,
                    'verification_id': identity_verification.id
                }
            
            # Store quality scores
            identity_verification.document_quality_score = id_quality['quality_score']
            
            # Preprocess images
            processed_id_path = self.image_processor.preprocess_image(id_doc_path)
            processed_live_path = self.image_processor.preprocess_image(live_photo_path)
            
            # Perform face matching
            face_match_result = self.face_detector.compare_faces(
                processed_id_path, processed_live_path
            )
            
            if face_match_result['error']:
                identity_verification.status = 'failed'
                identity_verification.failure_reason = face_match_result['error']
                identity_verification.save()
                
                return {
                    'success': False,
                    'error': face_match_result['error'],
                    'verification_id': identity_verification.id
                }
            
            # Store face match score
            identity_verification.face_match_score = face_match_result['match_score']
            
            # Determine verification result
            if face_match_result['match_score'] >= identity_verification.face_match_threshold:
                identity_verification.status = 'verified'
                identity_verification.verified_at = timezone.now()
                identity_verification.failure_reason = None
            else:
                identity_verification.status = 'failed'
                identity_verification.failure_reason = (
                    f"Face match score {face_match_result['match_score']:.2f} "
                    f"below threshold {identity_verification.face_match_threshold}"
                )
            
            identity_verification.save()
            
            return {
                'success': identity_verification.status == 'verified',
                'match_score': face_match_result['match_score'],
                'threshold': identity_verification.face_match_threshold,
                'verification_id': identity_verification.id,
                'error': identity_verification.failure_reason
            }
            
        except Exception as e:
            logger.error(f"Error in identity verification: {str(e)}")
            return {
                'success': False,
                'error': f'Verification failed: {str(e)}',
                'verification_id': None
            }
    
    def verify_location(self, user: CustomUser, ip_address: str, expected_countries: list = None, request=None) -> Dict[str, Any]:
        """
        Perform comprehensive location verification with IP analysis.
        
        Args:
            user: User instance
            ip_address: User's IP address
            expected_countries: List of allowed country codes
            request: Django request object for additional metadata
            
        Returns:
            Dict containing verification results
        """
        try:
            # Analyze IP address for security risks
            ip_analysis = self.ip_tracker.analyze_ip_address(ip_address)
            
            # Track IP history for patterns
            ip_history = self.ip_tracker.track_ip_history(user.id, ip_address)
            
            # Get connection metadata if request is provided
            connection_metadata = {}
            if request:
                connection_metadata = self.ip_tracker.get_connection_metadata(request)
            
            # Get location from IP
            location_data = self.geolocation.get_location_from_ip(ip_address)
            
            # Create location verification record
            location_verification = LocationVerification.objects.create(
                user=user,
                ip_address=ip_address,
                country_code=location_data.get('country_code'),
                country_name=location_data.get('country_name'),
                city=location_data.get('city'),
                latitude=location_data.get('latitude'),
                longitude=location_data.get('longitude'),
                expected_country_codes=expected_countries or []
            )
            
            # Check for geolocation errors
            if location_data.get('error'):
                location_verification.status = 'failed'
                location_verification.failure_reason = f"Geolocation error: {location_data['error']}"
                location_verification.save()
                
                return {
                    'success': False,
                    'error': location_verification.failure_reason,
                    'verification_id': location_verification.id,
                    'ip_analysis': ip_analysis,
                    'ip_history': ip_history
                }
            
            # Validate location if expected countries are provided
            validation_result = {'is_valid': True, 'reason': 'No restrictions'}
            
            if expected_countries:
                validation_result = self.geolocation.validate_location(
                    location_data.get('country_code'),
                    expected_countries
                )
                location_verification.is_location_valid = validation_result['is_valid']
                
                if validation_result['is_valid']:
                    location_verification.status = 'verified'
                    location_verification.verified_at = timezone.now()
                else:
                    location_verification.status = 'failed'
                    location_verification.failure_reason = validation_result['reason']
            else:
                # No location restrictions
                location_verification.status = 'verified'
                location_verification.is_location_valid = True
                location_verification.verified_at = timezone.now()
            
            # Check for high-risk IP patterns
            risk_factors = []
            
            if ip_analysis.get('risk_level') == 'high':
                risk_factors.extend(ip_analysis.get('risk_factors', []))
            
            if ip_history.get('risk_score', 0) > 0.5:
                risk_factors.extend(ip_history.get('suspicious_patterns', []))
            
            if connection_metadata.get('suspicious_user_agent'):
                risk_factors.append('Suspicious user agent detected')
            
            # Add risk factors to failure reason if verification failed
            if risk_factors and location_verification.status == 'failed':
                existing_reason = location_verification.failure_reason or ''
                location_verification.failure_reason = f"{existing_reason}. Risk factors: {'; '.join(risk_factors)}"
            
            location_verification.save()
            
            return {
                'success': location_verification.status == 'verified',
                'location_data': location_data,
                'is_valid': location_verification.is_location_valid,
                'verification_id': location_verification.id,
                'error': location_verification.failure_reason,
                'ip_analysis': ip_analysis,
                'ip_history': ip_history,
                'connection_metadata': connection_metadata,
                'risk_factors': risk_factors,
                'validation_details': validation_result
            }
            
        except Exception as e:
            logger.error(f"Error in location verification: {str(e)}")
            return {
                'success': False,
                'error': f'Location verification failed: {str(e)}',
                'verification_id': None
            }
    
    def generate_secure_access_link(self, user: CustomUser, exam_id: int, valid_hours: int = None, base_url: str = None) -> Dict[str, Any]:
        """
        Generate secure access link for international candidates.
        
        Args:
            user: User instance
            exam_id: Exam ID
            valid_hours: Token validity in hours
            base_url: Base URL for generating complete access URL
            
        Returns:
            Dict containing secure link information
        """
        try:
            # Generate secure token
            token_result = self.secure_link.generate_secure_token(
                user.id, exam_id, valid_hours
            )
            
            if not token_result['success']:
                return token_result
            
            token = token_result['token']
            expires_at = token_result['expires_at']
            
            # Create or update location verification with secure token
            location_verification, created = LocationVerification.objects.get_or_create(
                user=user,
                defaults={
                    'ip_address': '0.0.0.0',  # Will be updated when used
                    'status': 'pending'
                }
            )
            
            location_verification.secure_token = token
            location_verification.token_expires_at = expires_at
            location_verification.save()
            
            # Generate complete access URL if base_url provided
            access_url = None
            if base_url:
                access_url = self.secure_link.generate_access_url(base_url, token, exam_id)
            
            return {
                'success': True,
                'token': token,
                'expires_at': expires_at,
                'valid_hours': token_result['valid_hours'],
                'verification_id': location_verification.id,
                'access_url': access_url,
                'instructions': {
                    'message': 'Use this secure link to access the exam from your international location',
                    'validity': f"Link expires in {token_result['valid_hours']} hours",
                    'security': 'This link is unique to you and cannot be shared'
                }
            }
            
        except Exception as e:
            logger.error(f"Error generating secure access link: {str(e)}")
            return {
                'success': False,
                'error': f'Failed to generate secure link: {str(e)}'
            }