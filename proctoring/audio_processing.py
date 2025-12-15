"""
Audio processing module for proctoring with background noise detection.
"""

import numpy as np
import base64
import logging
import os
import wave
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timedelta
from django.conf import settings
from django.utils import timezone
from .models import ProctoringSession, ProctoringIncident
from .services import IncidentManager

logger = logging.getLogger('proctoring')


class AudioAnalyzer:
    """
    Audio analysis class for detecting background noise and anomalies.
    """
    
    def __init__(self):
        """Initialize audio analyzer."""
        self.sample_rate = 44100  # Standard sample rate
        self.chunk_size = 1024
        self.silence_threshold = 0.01  # Threshold for silence detection
        self.noise_threshold = 0.3  # Threshold for background noise
        self.voice_threshold = 0.15  # Threshold for voice detection
        self.anomaly_threshold = 0.5  # Threshold for audio anomalies
        
        # Analysis windows
        self.analysis_window = 5  # seconds
        self.audio_buffer = []
        self.buffer_max_size = self.sample_rate * self.analysis_window
        
        # Detection state
        self.last_voice_detected = None
        self.continuous_noise_start = None
        self.noise_duration_threshold = 10  # seconds
        self.voice_absence_threshold = 30  # seconds
    
    def decode_audio_data(self, audio_data: str) -> Optional[np.ndarray]:
        """
        Decode base64 audio data to numpy array.
        
        Args:
            audio_data: Base64 encoded audio data
            
        Returns:
            Audio samples as numpy array or None if decoding fails
        """
        try:
            # Remove data URL prefix if present
            if audio_data.startswith('data:audio'):
                audio_data = audio_data.split(',')[1]
            
            # Decode base64
            audio_bytes = base64.b64decode(audio_data)
            
            # Convert to numpy array (assuming 16-bit PCM)
            audio_samples = np.frombuffer(audio_bytes, dtype=np.int16)
            
            # Normalize to [-1, 1] range
            audio_samples = audio_samples.astype(np.float32) / 32768.0
            
            return audio_samples
            
        except Exception as e:
            logger.error(f"Error decoding audio data: {str(e)}")
            return None
    
    def calculate_audio_features(self, audio_samples: np.ndarray) -> Dict[str, float]:
        """
        Calculate audio features for analysis.
        
        Args:
            audio_samples: Audio samples array
            
        Returns:
            Dictionary of audio features
        """
        features = {}
        
        try:
            # Root Mean Square (RMS) - overall energy
            features['rms'] = np.sqrt(np.mean(audio_samples ** 2))
            
            # Zero Crossing Rate - indicates speech vs noise
            zero_crossings = np.sum(np.diff(np.sign(audio_samples)) != 0)
            features['zcr'] = zero_crossings / len(audio_samples)
            
            # Spectral features using FFT
            fft = np.fft.fft(audio_samples)
            magnitude = np.abs(fft[:len(fft)//2])
            
            # Spectral centroid - brightness of sound
            freqs = np.fft.fftfreq(len(audio_samples), 1/self.sample_rate)[:len(magnitude)]
            if np.sum(magnitude) > 0:
                features['spectral_centroid'] = np.sum(freqs * magnitude) / np.sum(magnitude)
            else:
                features['spectral_centroid'] = 0
            
            # Spectral rolloff - frequency below which 85% of energy is contained
            cumsum = np.cumsum(magnitude)
            rolloff_point = 0.85 * cumsum[-1]
            rolloff_idx = np.where(cumsum >= rolloff_point)[0]
            features['spectral_rolloff'] = freqs[rolloff_idx[0]] if len(rolloff_idx) > 0 else 0
            
            # Peak frequency
            peak_idx = np.argmax(magnitude)
            features['peak_frequency'] = freqs[peak_idx]
            
            # High frequency energy ratio (above 4kHz)
            high_freq_mask = freqs > 4000
            high_freq_energy = np.sum(magnitude[high_freq_mask])
            total_energy = np.sum(magnitude)
            features['high_freq_ratio'] = high_freq_energy / total_energy if total_energy > 0 else 0
            
        except Exception as e:
            logger.error(f"Error calculating audio features: {str(e)}")
            # Return default features
            features = {
                'rms': 0.0,
                'zcr': 0.0,
                'spectral_centroid': 0.0,
                'spectral_rolloff': 0.0,
                'peak_frequency': 0.0,
                'high_freq_ratio': 0.0
            }
        
        return features
    
    def classify_audio_content(self, features: Dict[str, float]) -> Dict[str, Any]:
        """
        Classify audio content based on features.
        
        Args:
            features: Audio features dictionary
            
        Returns:
            Classification results
        """
        classification = {
            'type': 'silence',
            'confidence': 0.0,
            'is_voice': False,
            'is_noise': False,
            'is_anomaly': False,
            'details': {}
        }
        
        rms = features['rms']
        zcr = features['zcr']
        spectral_centroid = features['spectral_centroid']
        high_freq_ratio = features['high_freq_ratio']
        
        # Silence detection
        if rms < self.silence_threshold:
            classification['type'] = 'silence'
            classification['confidence'] = 1.0 - (rms / self.silence_threshold)
            return classification
        
        # Voice detection (human speech characteristics)
        if (self.voice_threshold < rms < self.noise_threshold and
            0.05 < zcr < 0.15 and
            1000 < spectral_centroid < 4000 and
            high_freq_ratio < 0.3):
            
            classification['type'] = 'voice'
            classification['is_voice'] = True
            classification['confidence'] = min(1.0, rms / self.voice_threshold)
            classification['details'] = {
                'likely_speech': True,
                'spectral_characteristics': 'human_voice'
            }
            return classification
        
        # Background noise detection
        if (rms > self.noise_threshold or
            zcr > 0.2 or
            high_freq_ratio > 0.4):
            
            classification['type'] = 'background_noise'
            classification['is_noise'] = True
            classification['confidence'] = min(1.0, rms / self.noise_threshold)
            
            # Classify type of noise
            if high_freq_ratio > 0.6:
                classification['details']['noise_type'] = 'electronic_interference'
            elif spectral_centroid > 5000:
                classification['details']['noise_type'] = 'high_frequency_noise'
            elif zcr > 0.3:
                classification['details']['noise_type'] = 'mechanical_noise'
            else:
                classification['details']['noise_type'] = 'ambient_noise'
            
            return classification
        
        # Audio anomaly detection
        if (rms > self.anomaly_threshold or
            spectral_centroid > 8000 or
            features['peak_frequency'] > 10000):
            
            classification['type'] = 'anomaly'
            classification['is_anomaly'] = True
            classification['confidence'] = min(1.0, rms / self.anomaly_threshold)
            classification['details'] = {
                'anomaly_type': 'unusual_audio_pattern',
                'possible_causes': ['external_device', 'audio_manipulation', 'system_interference']
            }
        
        return classification
    
    def analyze_audio_chunk(self, audio_samples: np.ndarray) -> Dict[str, Any]:
        """
        Analyze a chunk of audio data.
        
        Args:
            audio_samples: Audio samples to analyze
            
        Returns:
            Analysis results
        """
        analysis = {
            'timestamp': timezone.now(),
            'features': {},
            'classification': {},
            'incidents': [],
            'status': 'normal'
        }
        
        try:
            # Calculate audio features
            features = self.calculate_audio_features(audio_samples)
            analysis['features'] = features
            
            # Classify audio content
            classification = self.classify_audio_content(features)
            analysis['classification'] = classification
            
            # Update audio buffer for temporal analysis
            self.audio_buffer.extend(audio_samples)
            if len(self.audio_buffer) > self.buffer_max_size:
                self.audio_buffer = self.audio_buffer[-self.buffer_max_size:]
            
            # Detect incidents based on classification
            incidents = self._detect_audio_incidents(classification, features)
            analysis['incidents'] = incidents
            
            if incidents:
                analysis['status'] = 'incident'
            
        except Exception as e:
            logger.error(f"Error analyzing audio chunk: {str(e)}")
            analysis['error'] = str(e)
        
        return analysis
    
    def _detect_audio_incidents(self, classification: Dict[str, Any], features: Dict[str, float]) -> List[Dict[str, Any]]:
        """
        Detect audio-related incidents.
        
        Args:
            classification: Audio classification results
            features: Audio features
            
        Returns:
            List of detected incidents
        """
        incidents = []
        current_time = timezone.now()
        
        # Voice detection tracking
        if classification['is_voice']:
            self.last_voice_detected = current_time
        
        # Continuous background noise detection
        if classification['is_noise']:
            if self.continuous_noise_start is None:
                self.continuous_noise_start = current_time
            else:
                noise_duration = (current_time - self.continuous_noise_start).total_seconds()
                if noise_duration >= self.noise_duration_threshold:
                    incidents.append({
                        'type': 'audio_anomaly',
                        'severity': 'medium',
                        'description': f'Continuous background noise detected for {noise_duration:.1f} seconds',
                        'confidence': classification['confidence'],
                        'details': {
                            'noise_duration': noise_duration,
                            'noise_type': classification['details'].get('noise_type', 'unknown'),
                            'rms_level': features['rms'],
                            'threshold': self.noise_threshold
                        }
                    })
        else:
            self.continuous_noise_start = None
        
        # Voice absence detection (suspicious silence)
        if self.last_voice_detected:
            voice_absence_duration = (current_time - self.last_voice_detected).total_seconds()
            if voice_absence_duration >= self.voice_absence_threshold:
                incidents.append({
                    'type': 'audio_anomaly',
                    'severity': 'low',
                    'description': f'No voice detected for {voice_absence_duration:.1f} seconds',
                    'confidence': 0.7,
                    'details': {
                        'voice_absence_duration': voice_absence_duration,
                        'threshold': self.voice_absence_threshold,
                        'current_audio_type': classification['type']
                    }
                })
        
        # Audio anomaly detection
        if classification['is_anomaly']:
            incidents.append({
                'type': 'audio_anomaly',
                'severity': 'high',
                'description': f'Audio anomaly detected: {classification["details"].get("anomaly_type", "unknown")}',
                'confidence': classification['confidence'],
                'details': {
                    'anomaly_type': classification['details'].get('anomaly_type'),
                    'possible_causes': classification['details'].get('possible_causes', []),
                    'audio_features': features
                }
            })
        
        return incidents


class AudioProcessor:
    """
    Main audio processing class for proctoring sessions.
    """
    
    def __init__(self, proctoring_session: ProctoringSession):
        """
        Initialize audio processor for a proctoring session.
        
        Args:
            proctoring_session: ProctoringSession instance
        """
        self.proctoring_session = proctoring_session
        self.audio_analyzer = AudioAnalyzer()
        self.recording_enabled = proctoring_session.monitoring_config.get('audio_recording_enabled', True)
        self.audio_writer = None
        self.chunk_count = 0
        self.last_incident_time = {}
        self.incident_cooldown = 15  # seconds between similar incidents
        
        if self.recording_enabled:
            self._setup_audio_recording()
    
    def _setup_audio_recording(self):
        """Setup audio recording for the session."""
        try:
            # Create recordings directory if it doesn't exist
            recordings_dir = os.path.join(settings.MEDIA_ROOT, 'proctoring_recordings')
            os.makedirs(recordings_dir, exist_ok=True)
            
            # Generate audio filename
            timestamp = timezone.now().strftime('%Y%m%d_%H%M%S')
            filename = f"session_{self.proctoring_session.id}_audio_{timestamp}.wav"
            audio_path = os.path.join(recordings_dir, filename)
            
            # Initialize audio writer
            self.audio_writer = wave.open(audio_path, 'wb')
            self.audio_writer.setnchannels(1)  # Mono
            self.audio_writer.setsampwidth(2)  # 16-bit
            self.audio_writer.setframerate(self.audio_analyzer.sample_rate)
            
            # Update proctoring session with audio path
            self.proctoring_session.audio_recording_path = os.path.join('proctoring_recordings', filename)
            self.proctoring_session.save()
            
            logger.info(f"Audio recording setup for session {self.proctoring_session.id}: {audio_path}")
            
        except Exception as e:
            logger.error(f"Error setting up audio recording: {str(e)}")
            self.recording_enabled = False
    
    def process_audio_chunk(self, audio_data: str, timestamp: Optional[str] = None) -> Dict[str, Any]:
        """
        Process an audio chunk for analysis and incident detection.
        
        Args:
            audio_data: Base64 encoded audio data
            timestamp: Audio chunk timestamp
            
        Returns:
            Processing results
        """
        result = {
            'success': False,
            'chunk_processed': False,
            'audio_analysis': None,
            'incidents': [],
            'timestamp': timestamp or timezone.now().isoformat()
        }
        
        try:
            # Decode audio data
            audio_samples = self.audio_analyzer.decode_audio_data(audio_data)
            if audio_samples is None:
                result['error'] = 'Failed to decode audio data'
                return result
            
            # Record audio if recording is enabled
            if self.recording_enabled and self.audio_writer is not None:
                # Convert back to 16-bit for recording
                audio_int16 = (audio_samples * 32767).astype(np.int16)
                self.audio_writer.writeframes(audio_int16.tobytes())
            
            self.chunk_count += 1
            
            # Analyze audio chunk
            analysis = self.audio_analyzer.analyze_audio_chunk(audio_samples)
            
            result['audio_analysis'] = {
                'classification': analysis['classification'],
                'features': analysis['features'],
                'status': analysis['status']
            }
            
            # Process incidents
            for incident_data in analysis['incidents']:
                incident_logged = self._log_incident_if_needed(incident_data)
                if incident_logged:
                    result['incidents'].append(incident_data)
            
            result['success'] = True
            result['chunk_processed'] = True
            
        except Exception as e:
            logger.error(f"Error processing audio chunk: {str(e)}")
            result['error'] = str(e)
        
        return result
    
    def _log_incident_if_needed(self, incident_data: Dict[str, Any]) -> bool:
        """
        Log incident if cooldown period has passed.
        
        Args:
            incident_data: Incident information
            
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
            
            # Add audio-specific details
            incident_data['details'] = incident_data.get('details', {})
            incident_data['details']['audio_chunk'] = self.chunk_count
            
            # Process incident
            result = incident_processor.process_incident(
                proctoring_session=self.proctoring_session,
                incident_data=incident_data
            )
            
            if result.get('success'):
                # Update session audio anomalies count
                self.proctoring_session.audio_anomalies_count += 1
                self.proctoring_session.save(update_fields=['audio_anomalies_count'])
                
                self.last_incident_time[incident_type] = current_time
                return True
            
        except Exception as e:
            logger.error(f"Error processing audio incident: {str(e)}")
            
            # Fallback to basic logging
            try:
                IncidentManager.log_incident(
                    proctoring_session=self.proctoring_session,
                    incident_type=incident_data['type'],
                    severity=incident_data['severity'],
                    description=incident_data['description'],
                    details=incident_data.get('details', {}),
                    confidence_score=incident_data.get('confidence')
                )
                
                # Update session audio anomalies count
                self.proctoring_session.audio_anomalies_count += 1
                self.proctoring_session.save(update_fields=['audio_anomalies_count'])
                
                self.last_incident_time[incident_type] = current_time
                return True
                
            except Exception as e2:
                logger.error(f"Error in fallback audio incident logging: {str(e2)}")
        
        return False
    
    def stop_recording(self):
        """Stop audio recording and cleanup resources."""
        try:
            if self.audio_writer is not None:
                self.audio_writer.close()
                self.audio_writer = None
                logger.info(f"Audio recording stopped for session {self.proctoring_session.id}")
        except Exception as e:
            logger.error(f"Error stopping audio recording: {str(e)}")
    
    def get_recording_stats(self) -> Dict[str, Any]:
        """
        Get audio recording statistics.
        
        Returns:
            Recording statistics
        """
        return {
            'chunks_processed': self.chunk_count,
            'recording_enabled': self.recording_enabled,
            'audio_path': self.proctoring_session.audio_recording_path,
            'estimated_duration': self.chunk_count * (self.audio_analyzer.chunk_size / self.audio_analyzer.sample_rate)
        }


class AudioProcessingManager:
    """
    Manager class for handling multiple audio processing sessions.
    """
    
    def __init__(self):
        """Initialize audio processing manager."""
        self.active_processors = {}
    
    def get_processor(self, proctoring_session: ProctoringSession) -> AudioProcessor:
        """
        Get or create audio processor for a session.
        
        Args:
            proctoring_session: ProctoringSession instance
            
        Returns:
            AudioProcessor instance
        """
        session_id = proctoring_session.id
        
        if session_id not in self.active_processors:
            self.active_processors[session_id] = AudioProcessor(proctoring_session)
        
        return self.active_processors[session_id]
    
    def remove_processor(self, session_id: int):
        """
        Remove and cleanup audio processor for a session.
        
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


# Global audio processing manager instance
audio_manager = AudioProcessingManager()