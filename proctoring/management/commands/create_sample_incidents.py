"""
Management command to create sample proctoring incidents for testing.
"""

import random
from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from proctoring.models import ProctoringSession, ProctoringIncident


class Command(BaseCommand):
    help = 'Create sample proctoring incidents for testing'

    def add_arguments(self, parser):
        parser.add_argument(
            '--count',
            type=int,
            default=10,
            help='Number of incidents to create per session',
        )

    def handle(self, *args, **options):
        count = options['count']
        
        # Get all proctoring sessions
        sessions = ProctoringSession.objects.all()
        
        if not sessions.exists():
            self.stdout.write(
                self.style.ERROR('No proctoring sessions found. Create some exam sessions first.')
            )
            return
        
        incident_types = [
            'tab_switch',
            'window_blur',
            'face_not_detected',
            'multiple_faces',
            'copy_paste',
            'keyboard_activity',
            'mouse_activity',
            'audio_anomaly',
        ]
        
        severities = ['low', 'medium', 'high']
        
        created_count = 0
        
        for session in sessions:
            # Create random incidents for each session
            session_incidents = random.randint(1, count)
            
            for i in range(session_incidents):
                incident_type = random.choice(incident_types)
                severity = random.choice(severities)
                
                # Create incident at random time during session
                if session.started_at:
                    base_time = session.started_at
                    if session.ended_at:
                        max_offset = (session.ended_at - session.started_at).total_seconds()
                    else:
                        max_offset = 3600  # 1 hour default
                    
                    incident_time = base_time + timedelta(
                        seconds=random.randint(0, int(max_offset))
                    )
                else:
                    incident_time = timezone.now() - timedelta(
                        minutes=random.randint(1, 120)
                    )
                
                description = self._get_description_for_incident(incident_type)
                
                incident = ProctoringIncident.objects.create(
                    proctoring_session=session,
                    incident_type=incident_type,
                    severity=severity,
                    description=description,
                    timestamp=incident_time,
                    details={
                        'auto_generated': True,
                        'confidence_score': random.uniform(0.7, 0.95),
                        'additional_info': f'Sample incident for testing - {incident_type}'
                    },
                    auto_detected=True,
                    confidence_score=random.uniform(0.7, 0.95)
                )
                
                created_count += 1
        
        self.stdout.write(
            self.style.SUCCESS(f'Successfully created {created_count} sample incidents.')
        )
    
    def _get_description_for_incident(self, incident_type):
        """Get appropriate description for incident type."""
        descriptions = {
            'tab_switch': 'Candidate switched to another browser tab',
            'window_blur': 'Exam window lost focus',
            'face_not_detected': 'No face detected in camera feed',
            'multiple_faces': 'Multiple faces detected in camera feed',
            'copy_paste': 'Copy/paste activity detected',
            'keyboard_activity': 'Suspicious keyboard shortcuts detected',
            'mouse_activity': 'Unusual mouse activity pattern detected',
            'audio_anomaly': 'Unexpected audio detected in microphone',
        }
        return descriptions.get(incident_type, f'Incident of type: {incident_type}')