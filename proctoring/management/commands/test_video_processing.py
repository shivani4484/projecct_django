"""
Management command to test video processing functionality.
"""

import cv2
import numpy as np
import base64
from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.utils import timezone
from exams.models import Exam, ExamSession
from proctoring.models import ProctoringSession
from proctoring.video_processing import VideoProcessor, FaceDetector

User = get_user_model()


class Command(BaseCommand):
    """
    Test video processing functionality with sample data.
    """
    
    help = 'Test video processing and face detection functionality'
    
    def add_arguments(self, parser):
        """Add command arguments."""
        parser.add_argument(
            '--create-test-data',
            action='store_true',
            help='Create test exam session and proctoring session'
        )
        
        parser.add_argument(
            '--test-face-detection',
            action='store_true',
            help='Test face detection with sample images'
        )
        
        parser.add_argument(
            '--session-id',
            type=int,
            help='Proctoring session ID to test with'
        )
    
    def handle(self, *args, **options):
        """Handle command execution."""
        if options['create_test_data']:
            self.create_test_data()
        
        if options['test_face_detection']:
            self.test_face_detection()
        
        if options['session_id']:
            self.test_video_processor(options['session_id'])
    
    def create_test_data(self):
        """Create test exam session and proctoring session."""
        self.stdout.write("Creating test data...")
        
        try:
            # Create test users
            candidate, created = User.objects.get_or_create(
                username='test_candidate',
                defaults={
                    'email': 'candidate@test.com',
                    'role': 'candidate'
                }
            )
            
            examiner, created = User.objects.get_or_create(
                username='test_examiner',
                defaults={
                    'email': 'examiner@test.com',
                    'role': 'examiner'
                }
            )
            
            # Create test exam
            exam, created = Exam.objects.get_or_create(
                title='Test Video Processing Exam',
                defaults={
                    'description': 'Test exam for video processing',
                    'created_by': examiner,
                    'duration_minutes': 60,
                    'start_time': timezone.now(),
                    'end_time': timezone.now() + timezone.timedelta(hours=2),
                    'status': 'active',
                    'is_proctored': True
                }
            )
            
            # Create test exam session
            exam_session, created = ExamSession.objects.get_or_create(
                candidate=candidate,
                exam=exam,
                defaults={
                    'ip_address': '127.0.0.1',
                    'status': 'in_progress'
                }
            )
            
            # Create proctoring session
            proctoring_session, created = ProctoringSession.objects.get_or_create(
                exam_session=exam_session,
                defaults={
                    'status': 'active',
                    'monitoring_config': {
                        'face_detection_enabled': True,
                        'recording_enabled': True
                    }
                }
            )
            
            self.stdout.write(
                self.style.SUCCESS(
                    f'Test data created successfully. Proctoring Session ID: {proctoring_session.id}'
                )
            )
            
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f'Error creating test data: {str(e)}')
            )
    
    def test_face_detection(self):
        """Test face detection with sample images."""
        self.stdout.write("Testing face detection...")
        
        try:
            detector = FaceDetector()
            
            # Create sample images for testing
            test_images = self.create_sample_images()
            
            for i, (image, description) in enumerate(test_images):
                self.stdout.write(f"\nTesting image {i+1}: {description}")
                
                # Perform face detection
                detection_result = detector.detect_faces(image)
                
                self.stdout.write(f"  Faces detected: {detection_result['faces_detected']}")
                self.stdout.write(f"  Detection method: {detection_result['detection_method']}")
                
                if detection_result['faces']:
                    for j, face in enumerate(detection_result['faces']):
                        self.stdout.write(f"    Face {j+1}: {face}")
                
                # Analyze detection
                analysis = detector.analyze_face_detection(detection_result)
                self.stdout.write(f"  Analysis status: {analysis['status']}")
                
                if analysis['incidents']:
                    for incident in analysis['incidents']:
                        self.stdout.write(f"    Incident: {incident['type']} - {incident['severity']}")
            
            self.stdout.write(self.style.SUCCESS("Face detection test completed"))
            
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f'Error testing face detection: {str(e)}')
            )
    
    def test_video_processor(self, session_id):
        """Test video processor with a specific session."""
        self.stdout.write(f"Testing video processor with session {session_id}...")
        
        try:
            proctoring_session = ProctoringSession.objects.get(id=session_id)
            processor = VideoProcessor(proctoring_session)
            
            # Create sample frame data
            sample_frame = self.create_sample_frame()
            frame_data = self.encode_frame(sample_frame)
            
            # Process frame
            result = processor.process_frame(frame_data)
            
            self.stdout.write(f"Processing result:")
            self.stdout.write(f"  Success: {result['success']}")
            self.stdout.write(f"  Frame processed: {result.get('frame_processed', False)}")
            
            if result.get('face_detection'):
                face_detection = result['face_detection']
                self.stdout.write(f"  Faces detected: {face_detection['faces_detected']}")
                self.stdout.write(f"  Detection method: {face_detection['method']}")
            
            if result.get('incidents'):
                self.stdout.write(f"  Incidents detected: {len(result['incidents'])}")
                for incident in result['incidents']:
                    self.stdout.write(f"    {incident['type']}: {incident['description']}")
            
            # Get recording stats
            stats = processor.get_recording_stats()
            self.stdout.write(f"Recording stats:")
            self.stdout.write(f"  Frames processed: {stats['frames_processed']}")
            self.stdout.write(f"  Recording enabled: {stats['recording_enabled']}")
            self.stdout.write(f"  Estimated duration: {stats['estimated_duration']:.2f}s")
            
            self.stdout.write(self.style.SUCCESS("Video processor test completed"))
            
        except ProctoringSession.DoesNotExist:
            self.stdout.write(
                self.style.ERROR(f'Proctoring session {session_id} not found')
            )
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f'Error testing video processor: {str(e)}')
            )
    
    def create_sample_images(self):
        """Create sample images for testing."""
        images = []
        
        # Image with no faces (black image)
        no_face_image = np.zeros((480, 640, 3), dtype=np.uint8)
        images.append((no_face_image, "Black image (no faces)"))
        
        # Image with simulated face (white rectangle)
        single_face_image = np.zeros((480, 640, 3), dtype=np.uint8)
        cv2.rectangle(single_face_image, (200, 150), (400, 350), (255, 255, 255), -1)
        images.append((single_face_image, "White rectangle (simulated single face)"))
        
        # Image with multiple simulated faces
        multiple_faces_image = np.zeros((480, 640, 3), dtype=np.uint8)
        cv2.rectangle(multiple_faces_image, (100, 100), (200, 200), (255, 255, 255), -1)
        cv2.rectangle(multiple_faces_image, (300, 100), (400, 200), (255, 255, 255), -1)
        cv2.rectangle(multiple_faces_image, (500, 100), (600, 200), (255, 255, 255), -1)
        images.append((multiple_faces_image, "Multiple white rectangles (simulated multiple faces)"))
        
        return images
    
    def create_sample_frame(self):
        """Create a sample video frame."""
        # Create a simple test frame with a white rectangle (simulated face)
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        cv2.rectangle(frame, (250, 200), (390, 340), (255, 255, 255), -1)
        cv2.putText(frame, 'TEST FRAME', (270, 280), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2)
        return frame
    
    def encode_frame(self, frame):
        """Encode frame to base64 string."""
        try:
            # Encode frame as JPEG
            _, buffer = cv2.imencode('.jpg', frame)
            
            # Convert to base64
            frame_data = base64.b64encode(buffer).decode('utf-8')
            
            return frame_data
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f'Error encoding frame: {str(e)}')
            )
            return None