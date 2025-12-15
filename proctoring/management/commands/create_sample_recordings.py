"""
Management command to create sample proctoring recordings for testing.
"""

import random
import os
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.conf import settings
from datetime import timedelta
from proctoring.models import ProctoringSession, ProctoringRecording


class Command(BaseCommand):
    help = 'Create sample proctoring recordings for testing'

    def add_arguments(self, parser):
        parser.add_argument(
            '--count',
            type=int,
            default=3,
            help='Number of recordings to create per session',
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
        
        recording_types = ['video', 'audio', 'screenshot']
        resolutions = ['1920x1080', '1280x720', '640x480']
        
        created_count = 0
        
        for session in sessions:
            # Create random recordings for each session
            session_recordings = random.randint(1, count)
            
            for i in range(session_recordings):
                recording_type = random.choice(recording_types)
                
                # Generate realistic file paths
                if session.started_at:
                    date_str = session.started_at.strftime('%Y/%m/%d')
                else:
                    date_str = timezone.now().strftime('%Y/%m/%d')
                
                session_dir = f"recordings/{date_str}/session_{session.id}"
                
                if recording_type == 'video':
                    filename = f"video_{i+1}.webm"
                    duration = random.randint(300, 3600)  # 5 minutes to 1 hour
                    file_size = random.randint(50, 500) * 1024 * 1024  # 50MB to 500MB
                    resolution = random.choice(resolutions)
                    frame_rate = random.choice([24, 30, 60])
                elif recording_type == 'audio':
                    filename = f"audio_{i+1}.webm"
                    duration = random.randint(300, 3600)
                    file_size = random.randint(5, 50) * 1024 * 1024  # 5MB to 50MB
                    resolution = ""
                    frame_rate = None
                else:  # screenshot
                    filename = f"screenshot_{i+1}.png"
                    duration = 0
                    file_size = random.randint(100, 2000) * 1024  # 100KB to 2MB
                    resolution = random.choice(resolutions)
                    frame_rate = None
                
                file_path = f"{session_dir}/{filename}"
                
                # Create recording at random time during session
                if session.started_at:
                    base_time = session.started_at
                    if session.ended_at:
                        max_offset = (session.ended_at - session.started_at).total_seconds()
                    else:
                        max_offset = 3600  # 1 hour default
                    
                    recording_time = base_time + timedelta(
                        seconds=random.randint(0, int(max_offset))
                    )
                else:
                    recording_time = timezone.now() - timedelta(
                        minutes=random.randint(1, 120)
                    )
                
                # Generate checksum (fake for demo)
                import hashlib
                checksum = hashlib.sha256(f"{file_path}{recording_time}".encode()).hexdigest()
                
                recording = ProctoringRecording.objects.create(
                    session=session,
                    recording_type=recording_type,
                    file_path=file_path,
                    file_size=file_size,
                    duration=duration,
                    timestamp=recording_time,
                    checksum=checksum,
                    resolution=resolution,
                    frame_rate=frame_rate,
                    is_processed=random.choice([True, False]),
                    processing_status=random.choice(['completed', 'processing', 'pending']),
                    metadata={
                        'auto_generated': True,
                        'quality': random.choice(['high', 'medium', 'low']),
                        'codec': 'vp9' if recording_type == 'video' else 'opus' if recording_type == 'audio' else 'png',
                        'sample_data': True
                    }
                )
                
                created_count += 1
        
        self.stdout.write(
            self.style.SUCCESS(f'Successfully created {created_count} sample recordings.')
        )
        
        # Update session recording paths
        for session in sessions:
            video_recordings = session.recordings.filter(recording_type='video').first()
            audio_recordings = session.recordings.filter(recording_type='audio').first()
            
            if video_recordings:
                session.video_recording_path = video_recordings.file_path
            if audio_recordings:
                session.audio_recording_path = audio_recordings.file_path
            
            session.save()
        
        self.stdout.write(
            self.style.SUCCESS('Updated session recording paths.')
        )