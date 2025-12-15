"""
Video processing module for proctoring with face detection using OpenCV.
"""

import cv2
import numpy as np
import base64
import logging
import os
from typing import Dict, List, Tuple, Optional, Any
from datetime import datetime, timedelta
from django.conf import settings
from django.utils import timezone
from .models import ProctoringSession, ProctoringIncident
from .services import IncidentManager

logger = logging.getLogger('proctoring')


class FaceDetector:
    """
    Face detection class using OpenCV Haar Cascades and DNN models.
    """
    
    def __init__(self):
        """Initialize face detection models."""
        self.face_cascade = None
        self.dnn_net = None
        self.confidence_threshold = 0.5
        self.face_absence_threshold = 5  # seconds
        self.multiple_faces_threshold = 2
        self.last_face_detected = None
        self.face_absence_start = None
        
        self._load_models()
    
    def _load_models(self):
        """Load OpenCV face detection models."""
        try:
            # Load Haar Cascade classifier
            cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
            if os.path.exists(cascade_path):
                self.face_cascade = cv2.CascadeClassifier(cascade_path)
                logger.info("Haar Cascade face detector loaded successfully")
            else:
                logger.warning("Haar Cascade file not found")
            
            # Try to load DNN model for better accuracy (optional)
            try:
                model_path = getattr(settings, 'FACE_DETECTION_MODEL_PATH', None)
                config_path = getattr(settings, 'FACE_DETECTION_CONFIG_PATH', None)
                
                if model_path and config_path and os.path.exists(model_path):
                    self.dnn_net = cv2.dnn.readNetFromTensorflow(model_path, config_path)
                    logger.info("DNN face detection model loaded successfully")
            except Exception as e:
                logger.info(f"DNN model not available, using Haar Cascade only: {str(e)}")
                
        except Exception as e:
            logger.error(f"Error loading face detection models: {str(e)}")
    
    def detect_faces_haar(self, frame: np.ndarray) -> List[Tuple[int, int, int, int]]:
        """
        Detect faces using Haar Cascade classifier.
        
        Args:
            frame: Input image frame
            
        Returns:
            List of face bounding boxes (x, y, w, h)
        """
        if self.face_cascade is None:
            return []
        
        try:
            # Convert to grayscale for Haar Cascade
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            
            # Detect faces
            faces = self.face_cascade.detectMultiScale(
                gray,
                scaleFactor=1.1,
                minNeighbors=5,
                minSize=(30, 30),
                flags=cv2.CASCADE_SCALE_IMAGE
            )
            
            return [(int(x), int(y), int(w), int(h)) for x, y, w, h in faces]
            
        except Exception as e:
            logger.error(f"Error in Haar Cascade face detection: {str(e)}")
            return []
    
    def detect_faces_dnn(self, frame: np.ndarray) -> List[Tuple[int, int, int, int, float]]:
        """
        Detect faces using DNN model.
        
        Args:
            frame: Input image frame
            
        Returns:
            List of face bounding boxes with confidence (x, y, w, h, confidence)
        """
        if self.dnn_net is None:
            return []
        
        try:
            h, w = frame.shape[:2]
            
            # Create blob from image
            blob = cv2.dnn.blobFromImage(
                frame, 1.0, (300, 300), [104, 117, 123]
            )
            
            # Set input to the network
            self.dnn_net.setInput(blob)
            
            # Run forward pass
            detections = self.dnn_net.forward()
            
            faces = []
            for i in range(detections.shape[2]):
                confidence = detections[0, 0, i, 2]
                
                if confidence > self.confidence_threshold:
                    x1 = int(detections[0, 0, i, 3] * w)
                    y1 = int(detections[0, 0, i, 4] * h)
                    x2 = int(detections[0, 0, i, 5] * w)
                    y2 = int(detections[0, 0, i, 6] * h)
                    
                    faces.append((x1, y1, x2 - x1, y2 - y1, float(confidence)))
            
            return faces
            
        except Exception as e:
            logger.error(f"Error in DNN face detection: {str(e)}")
            return []
    
    def detect_faces(self, frame: np.ndarray) -> Dict[str, Any]:
        """
        Detect faces using available models.
        
        Args:
            frame: Input image frame
            
        Returns:
            Dictionary with detection results
        """
        result = {
            'faces_detected': 0,
            'faces': [],
            'confidence_scores': [],
            'detection_method': 'none',
            'timestamp': timezone.now()
        }
        
        try:
            # Try DNN first if available
            if self.dnn_net is not None:
                dnn_faces = self.detect_faces_dnn(frame)
                if dnn_faces:
                    result['faces'] = [(x, y, w, h) for x, y, w, h, _ in dnn_faces]
                    result['confidence_scores'] = [conf for _, _, _, _, conf in dnn_faces]
                    result['faces_detected'] = len(dnn_faces)
                    result['detection_method'] = 'dnn'
                    return result
            
            # Fallback to Haar Cascade
            haar_faces = self.detect_faces_haar(frame)
            if haar_faces:
                result['faces'] = haar_faces
                result['faces_detected'] = len(haar_faces)
                result['detection_method'] = 'haar'
                # Haar cascade doesn't provide confidence scores
                result['confidence_scores'] = [0.8] * len(haar_faces)  # Default confidence
            
            return result
            
        except Exception as e:
            logger.error(f"Error in face detection: {str(e)}")
            return result
    
    def analyze_face_detection(self, detection_result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Analyze face detection results for incidents.
        
        Args:
            detection_result: Face detection results
            
        Returns:
            Analysis results with incidents
        """
        analysis = {
            'incidents': [],
            'status': 'normal',
            'face_count': detection_result['faces_detected'],
            'timestamp': detection_result['timestamp']
        }
        
        current_time = timezone.now()
        face_count = detection_result['faces_detected']
        
        # Check for no face detected
        if face_count == 0:
            if self.face_absence_start is None:
                self.face_absence_start = current_time
            
            # Check if face has been absent for too long
            absence_duration = (current_time - self.face_absence_start).total_seconds()
            if absence_duration >= self.face_absence_threshold:
                analysis['incidents'].append({
                    'type': 'face_not_detected',
                    'severity': 'medium',
                    'description': f'No face detected for {absence_duration:.1f} seconds',
                    'confidence': 0.9,
                    'details': {
                        'absence_duration': absence_duration,
                        'threshold': self.face_absence_threshold
                    }
                })
                analysis['status'] = 'incident'
        else:
            # Face detected, reset absence timer
            self.face_absence_start = None
            self.last_face_detected = current_time
            
            # Check for multiple faces
            if face_count >= self.multiple_faces_threshold:
                analysis['incidents'].append({
                    'type': 'multiple_faces',
                    'severity': 'high',
                    'description': f'Multiple faces detected: {face_count} faces',
                    'confidence': 0.95,
                    'details': {
                        'face_count': face_count,
                        'faces': detection_result['faces'],
                        'confidence_scores': detection_result['confidence_scores']
                    }
                })
                analysis['status'] = 'incident'
        
        return analysis


class VideoProcessor:
    """
    Main video processing class for proctoring sessions.
    """
    
    def __init__(self, proctoring_session: ProctoringSession):
        """
        Initialize video processor for a proctoring session.
        
        Args:
            proctoring_session: ProctoringSession instance
        """
        self.proctoring_session = proctoring_session
        self.face_detector = FaceDetector()
        self.recording_enabled = proctoring_session.monitoring_config.get('recording_enabled', True)
        self.video_writer = None
        self.frame_count = 0
        self.last_incident_time = {}
        self.incident_cooldown = 10  # seconds between similar incidents
        
        # Video recording settings
        self.fps = 10  # Frames per second for recording
        self.frame_width = 640
        self.frame_height = 480
        
        if self.recording_enabled:
            self._setup_video_recording()
    
    def _setup_video_recording(self):
        """Setup video recording for the session."""
        try:
            # Create recordings directory if it doesn't exist
            recordings_dir = os.path.join(settings.MEDIA_ROOT, 'proctoring_recordings')
            os.makedirs(recordings_dir, exist_ok=True)
            
            # Generate video filename
            timestamp = timezone.now().strftime('%Y%m%d_%H%M%S')
            filename = f"session_{self.proctoring_session.id}_{timestamp}.mp4"
            video_path = os.path.join(recordings_dir, filename)
            
            # Initialize video writer
            fourcc = cv2.VideoWriter_fourcc(*'mp4v')
            self.video_writer = cv2.VideoWriter(
                video_path, fourcc, self.fps, (self.frame_width, self.frame_height)
            )
            
            # Update proctoring session with video path
            self.proctoring_session.video_recording_path = os.path.join('proctoring_recordings', filename)
            self.proctoring_session.save()
            
            logger.info(f"Video recording setup for session {self.proctoring_session.id}: {video_path}")
            
        except Exception as e:
            logger.error(f"Error setting up video recording: {str(e)}")
            self.recording_enabled = False
    
    def decode_frame(self, frame_data: str) -> Optional[np.ndarray]:
        """
        Decode base64 frame data to OpenCV format.
        
        Args:
            frame_data: Base64 encoded frame data
            
        Returns:
            OpenCV frame or None if decoding fails
        """
        try:
            # Remove data URL prefix if present
            if frame_data.startswith('data:image'):
                frame_data = frame_data.split(',')[1]
            
            # Decode base64
            img_data = base64.b64decode(frame_data)
            
            # Convert to numpy array
            nparr = np.frombuffer(img_data, np.uint8)
            
            # Decode image
            frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            
            if frame is not None:
                # Resize frame to standard size
                frame = cv2.resize(frame, (self.frame_width, self.frame_height))
            
            return frame
            
        except Exception as e:
            logger.error(f"Error decoding frame: {str(e)}")
            return None
    
    def process_frame(self, frame_data: str, timestamp: Optional[str] = None) -> Dict[str, Any]:
        """
        Process a video frame for face detection and incident analysis.
        
        Args:
            frame_data: Base64 encoded frame data
            timestamp: Frame timestamp
            
        Returns:
            Processing results
        """
        result = {
            'success': False,
            'frame_processed': False,
            'face_detection': None,
            'incidents': [],
            'timestamp': timestamp or timezone.now().isoformat()
        }
        
        try:
            # Decode frame
            frame = self.decode_frame(frame_data)
            if frame is None:
                result['error'] = 'Failed to decode frame'
                return result
            
            # Record frame if recording is enabled
            if self.recording_enabled and self.video_writer is not None:
                self.video_writer.write(frame)
            
            self.frame_count += 1
            
            # Perform face detection (process every nth frame to reduce load)
            if self.frame_count % 3 == 0:  # Process every 3rd frame
                detection_result = self.face_detector.detect_faces(frame)
                analysis = self.face_detector.analyze_face_detection(detection_result)
                
                result['face_detection'] = {
                    'faces_detected': detection_result['faces_detected'],
                    'faces': detection_result['faces'],
                    'method': detection_result['detection_method']
                }
                
                # Process incidents
                for incident_data in analysis['incidents']:
                    incident_logged = self._log_incident_if_needed(incident_data, frame)
                    if incident_logged:
                        result['incidents'].append(incident_data)
            
            result['success'] = True
            result['frame_processed'] = True
            
        except Exception as e:
            logger.error(f"Error processing frame: {str(e)}")
            result['error'] = str(e)
        
        return result
    
    def _log_incident_if_needed(self, incident_data: Dict[str, Any], frame: Optional[Any] = None) -> bool:
        """
        Log incident if cooldown period has passed.
        
        Args:
            incident_data: Incident information
            frame: Optional OpenCV frame for screenshot
            
        Returns:
            True if incident was logged, False otherwise
        """
        incident_type = incident_data['type']
        current_time = timezone.now()
        
        # Check cooldown
        if incident_type in self.last_incident_time:
            time_diff = (current_time - self.last_incident_time[incident_type]).total_seconds()
            if time_diff < self.incident_cooldown:
                return False
        
        # Process incident through detection system
        try:
            from .incident_processor import incident_processor
            
            # Add video timestamp to incident data
            incident_data['details'] = incident_data.get('details', {})
            incident_data['details']['video_timestamp'] = self.frame_count // self.fps
            
            # Process incident with screenshot capture
            result = incident_processor.process_incident(
                proctoring_session=self.proctoring_session,
                incident_data=incident_data,
                cv_frame=frame
            )
            
            if result.get('success'):
                self.last_incident_time[incident_type] = current_time
                return True
            
        except Exception as e:
            logger.error(f"Error processing incident: {str(e)}")
            
            # Fallback to basic logging
            try:
                IncidentManager.log_incident(
                    proctoring_session=self.proctoring_session,
                    incident_type=incident_data['type'],
                    severity=incident_data['severity'],
                    description=incident_data['description'],
                    details=incident_data.get('details', {}),
                    confidence_score=incident_data.get('confidence'),
                    video_timestamp=self.frame_count // self.fps
                )
                
                self.last_incident_time[incident_type] = current_time
                return True
                
            except Exception as e2:
                logger.error(f"Error in fallback incident logging: {str(e2)}")
        
        return False
    
    def save_screenshot(self, frame_data: str, incident_type: str) -> Optional[str]:
        """
        Save screenshot for incident documentation.
        
        Args:
            frame_data: Base64 encoded frame data
            incident_type: Type of incident
            
        Returns:
            Screenshot file path or None
        """
        try:
            frame = self.decode_frame(frame_data)
            if frame is None:
                return None
            
            # Create screenshots directory
            screenshots_dir = os.path.join(settings.MEDIA_ROOT, 'proctoring_screenshots')
            os.makedirs(screenshots_dir, exist_ok=True)
            
            # Generate filename
            timestamp = timezone.now().strftime('%Y%m%d_%H%M%S_%f')
            filename = f"session_{self.proctoring_session.id}_{incident_type}_{timestamp}.jpg"
            screenshot_path = os.path.join(screenshots_dir, filename)
            
            # Save screenshot
            cv2.imwrite(screenshot_path, frame)
            
            # Return relative path
            return os.path.join('proctoring_screenshots', filename)
            
        except Exception as e:
            logger.error(f"Error saving screenshot: {str(e)}")
            return None
    
    def stop_recording(self):
        """Stop video recording and cleanup resources."""
        try:
            if self.video_writer is not None:
                self.video_writer.release()
                self.video_writer = None
                logger.info(f"Video recording stopped for session {self.proctoring_session.id}")
        except Exception as e:
            logger.error(f"Error stopping video recording: {str(e)}")
    
    def get_recording_stats(self) -> Dict[str, Any]:
        """
        Get video recording statistics.
        
        Returns:
            Recording statistics
        """
        return {
            'frames_processed': self.frame_count,
            'recording_enabled': self.recording_enabled,
            'video_path': self.proctoring_session.video_recording_path,
            'estimated_duration': self.frame_count / self.fps if self.fps > 0 else 0
        }


class VideoProcessingManager:
    """
    Manager class for handling multiple video processing sessions.
    """
    
    def __init__(self):
        """Initialize video processing manager."""
        self.active_processors = {}
    
    def get_processor(self, proctoring_session: ProctoringSession) -> VideoProcessor:
        """
        Get or create video processor for a session.
        
        Args:
            proctoring_session: ProctoringSession instance
            
        Returns:
            VideoProcessor instance
        """
        session_id = proctoring_session.id
        
        if session_id not in self.active_processors:
            self.active_processors[session_id] = VideoProcessor(proctoring_session)
        
        return self.active_processors[session_id]
    
    def remove_processor(self, session_id: int):
        """
        Remove and cleanup video processor for a session.
        
        Args:
            session_id: Proctoring session ID
        """
        if session_id in self.active_processors:
            processor = self.active_processors[session_id]
            processor.stop_recording()
            del self.active_processors[session_id]
    
    def cleanup_all(self):
        """Cleanup all active processors."""
        for session_id in list(self.active_processors.keys()):
            self.remove_processor(session_id)


# Global video processing manager instance
video_manager = VideoProcessingManager()