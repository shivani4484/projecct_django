"""
Optimized querysets for better database performance.
"""

from django.db import models
from django.db.models import Prefetch, Q, Count, Avg, Max, Min
from django.utils import timezone


class OptimizedUserQuerySet(models.QuerySet):
    """Optimized queryset for User model."""
    
    def with_profile_data(self):
        """Include related profile data."""
        return self.select_related()
    
    def with_verification_status(self):
        """Include verification status."""
        return self.select_related(
            'identity_verification',
        ).prefetch_related(
            'location_verifications'
        )
    
    def active_candidates(self):
        """Get active candidates."""
        return self.filter(
            role='candidate',
            is_active=True,
            is_verified=True
        )
    
    def active_examiners(self):
        """Get active examiners."""
        return self.filter(
            role='examiner',
            is_active=True
        )
    
    def with_exam_stats(self):
        """Include exam statistics."""
        return self.annotate(
            total_exams_created=Count('created_exams', distinct=True),
            total_exams_taken=Count('exam_sessions', distinct=True),
            avg_score=Avg('exam_sessions__result__percentage')
        )


class OptimizedExamQuerySet(models.QuerySet):
    """Optimized queryset for Exam model."""
    
    def with_creator(self):
        """Include exam creator information."""
        return self.select_related('created_by')
    
    def with_questions(self):
        """Include questions with optimized loading."""
        return self.prefetch_related(
            Prefetch(
                'questions',
                queryset=models.Q(is_active=True)
            ),
            'questions__mcq_details__options',
            'questions__descriptive_details',
            'questions__coding_details'
        )
    
    def with_sessions(self):
        """Include exam sessions."""
        return self.prefetch_related(
            'sessions__candidate',
            'sessions__result'
        )
    
    def with_statistics(self):
        """Include exam statistics."""
        return self.annotate(
            total_sessions=Count('sessions', distinct=True),
            completed_sessions=Count(
                'sessions',
                filter=Q(sessions__status__in=['submitted', 'auto_submitted']),
                distinct=True
            ),
            avg_score=Avg('sessions__result__percentage'),
            max_score=Max('sessions__result__percentage'),
            min_score=Min('sessions__result__percentage')
        )
    
    def active_exams(self):
        """Get currently active exams."""
        now = timezone.now()
        return self.filter(
            status='active',
            start_time__lte=now,
            end_time__gte=now
        )
    
    def upcoming_exams(self):
        """Get upcoming exams."""
        return self.filter(
            status='scheduled',
            start_time__gt=timezone.now()
        )
    
    def completed_exams(self):
        """Get completed exams."""
        return self.filter(
            status='completed'
        )


class OptimizedExamSessionQuerySet(models.QuerySet):
    """Optimized queryset for ExamSession model."""
    
    def with_candidate_and_exam(self):
        """Include candidate and exam information."""
        return self.select_related(
            'candidate',
            'exam',
            'exam__created_by'
        )
    
    def with_answers(self):
        """Include answers with questions."""
        return self.prefetch_related(
            'answers__question',
            'answers__evaluation'
        )
    
    def with_proctoring(self):
        """Include proctoring session data."""
        return self.select_related(
            'proctoring_session'
        ).prefetch_related(
            'proctoring_session__incidents',
            'proctoring_session__alerts'
        )
    
    def with_results(self):
        """Include exam results."""
        return self.select_related('result')
    
    def active_sessions(self):
        """Get active exam sessions."""
        return self.filter(status='in_progress')
    
    def completed_sessions(self):
        """Get completed exam sessions."""
        return self.filter(status__in=['submitted', 'auto_submitted'])
    
    def with_full_data(self):
        """Include all related data for detailed views."""
        return self.select_related(
            'candidate',
            'exam',
            'exam__created_by',
            'result',
            'proctoring_session'
        ).prefetch_related(
            'answers__question',
            'answers__evaluation',
            'proctoring_session__incidents'
        )


class OptimizedProctoringSessionQuerySet(models.QuerySet):
    """Optimized queryset for ProctoringSession model."""
    
    def with_exam_session(self):
        """Include exam session data."""
        return self.select_related(
            'exam_session__candidate',
            'exam_session__exam'
        )
    
    def with_incidents(self):
        """Include incidents data."""
        return self.prefetch_related(
            'incidents',
            'incidents__reviewed_by'
        )
    
    def with_alerts(self):
        """Include alerts data."""
        return self.prefetch_related(
            'alerts',
            'alerts__acknowledged_by',
            'alerts__resolved_by'
        )
    
    def active_sessions(self):
        """Get active proctoring sessions."""
        return self.filter(status='active')
    
    def with_statistics(self):
        """Include proctoring statistics."""
        return self.annotate(
            total_incidents=Count('incidents', distinct=True),
            critical_incidents=Count(
                'incidents',
                filter=Q(incidents__severity='critical'),
                distinct=True
            ),
            unreviewed_incidents=Count(
                'incidents',
                filter=Q(incidents__is_reviewed=False),
                distinct=True
            )
        )


class OptimizedAnswerEvaluationQuerySet(models.QuerySet):
    """Optimized queryset for AnswerEvaluation model."""
    
    def with_answer_data(self):
        """Include answer and question data."""
        return self.select_related(
            'answer__session__candidate',
            'answer__question',
            'manually_graded_by'
        )
    
    def pending_grading(self):
        """Get evaluations pending manual grading."""
        return self.filter(evaluation_status='pending')
    
    def auto_graded(self):
        """Get auto-graded evaluations."""
        return self.filter(evaluation_status='auto_graded')
    
    def manually_graded(self):
        """Get manually graded evaluations."""
        return self.filter(evaluation_status='manually_graded')
    
    def for_exam(self, exam_id):
        """Get evaluations for a specific exam."""
        return self.filter(answer__session__exam_id=exam_id)


class OptimizedGradingQueueQuerySet(models.QuerySet):
    """Optimized queryset for GradingQueue model."""
    
    def with_evaluation_data(self):
        """Include evaluation and answer data."""
        return self.select_related(
            'answer_evaluation__answer__session__candidate',
            'answer_evaluation__answer__question',
            'assigned_to'
        )
    
    def pending_items(self):
        """Get pending grading items."""
        return self.filter(status='pending')
    
    def assigned_items(self):
        """Get assigned grading items."""
        return self.filter(status='assigned')
    
    def overdue_items(self):
        """Get overdue grading items."""
        return self.filter(
            due_date__lt=timezone.now(),
            status__in=['assigned', 'in_progress']
        )
    
    def for_grader(self, grader_id):
        """Get items assigned to a specific grader."""
        return self.filter(assigned_to_id=grader_id)
    
    def high_priority(self):
        """Get high priority items."""
        return self.filter(priority__in=['high', 'urgent'])


class OptimizedExamResultQuerySet(models.QuerySet):
    """Optimized queryset for ExamResult model."""
    
    def with_session_data(self):
        """Include exam session data."""
        return self.select_related(
            'exam_session__candidate',
            'exam_session__exam'
        )
    
    def shortlisted_candidates(self):
        """Get shortlisted candidates."""
        return self.filter(is_shortlisted=True)
    
    def for_exam(self, exam_id):
        """Get results for a specific exam."""
        return self.filter(exam_session__exam_id=exam_id)
    
    def top_performers(self, limit=10):
        """Get top performing candidates."""
        return self.order_by('-percentage')[:limit]
    
    def with_rankings(self):
        """Include ranking information."""
        return self.annotate(
            rank=models.Window(
                expression=models.RowNumber(),
                order_by=models.F('percentage').desc()
            )
        )