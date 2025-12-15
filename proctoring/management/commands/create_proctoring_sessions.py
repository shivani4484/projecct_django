"""
Management command to create proctoring sessions for existing exam sessions.
"""

from django.core.management.base import BaseCommand
from django.utils import timezone
from exams.models import ExamSession
from proctoring.models import ProctoringSession


class Command(BaseCommand):
    help = 'Create proctoring sessions for existing exam sessions that need them'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Show what would be created without actually creating it',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        
        # Find exam sessions for proctored exams that don't have proctoring sessions
        exam_sessions_without_proctoring = ExamSession.objects.filter(
            exam__is_proctored=True
        ).exclude(
            proctoring_session__isnull=False
        ).select_related('exam', 'candidate')
        
        count = exam_sessions_without_proctoring.count()
        
        if count == 0:
            self.stdout.write(
                self.style.SUCCESS('No exam sessions need proctoring sessions.')
            )
            return
        
        if dry_run:
            self.stdout.write(
                self.style.WARNING(f'DRY RUN: Would create {count} proctoring sessions:')
            )
            for session in exam_sessions_without_proctoring:
                self.stdout.write(
                    f'  - {session.exam.title} for {session.candidate.username} '
                    f'(started: {session.start_time})'
                )
            return
        
        created_count = 0
        for exam_session in exam_sessions_without_proctoring:
            proctoring_session, created = ProctoringSession.objects.get_or_create(
                exam_session=exam_session,
                defaults={
                    'status': self._get_status_for_session(exam_session),
                    'started_at': exam_session.start_time,
                    'ended_at': exam_session.end_time,
                    'monitoring_config': {
                        'video_recording': True,
                        'audio_recording': exam_session.exam.require_microphone,
                        'screen_recording': True,
                        'browser_monitoring': True,
                        'face_detection': exam_session.exam.require_webcam,
                    }
                }
            )
            
            if created:
                created_count += 1
                self.stdout.write(
                    f'Created proctoring session for {exam_session.exam.title} '
                    f'- {exam_session.candidate.username}'
                )
        
        self.stdout.write(
            self.style.SUCCESS(f'Successfully created {created_count} proctoring sessions.')
        )
    
    def _get_status_for_session(self, exam_session):
        """Determine proctoring session status based on exam session status."""
        status_mapping = {
            'scheduled': 'not_started',
            'in_progress': 'active',
            'paused': 'paused',
            'submitted': 'completed',
            'auto_submitted': 'completed',
            'completed': 'completed',
        }
        return status_mapping.get(exam_session.status, 'not_started')