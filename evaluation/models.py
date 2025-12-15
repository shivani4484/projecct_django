"""
Evaluation models for the proctored exam platform.
"""

from django.db import models
from django.contrib.auth import get_user_model
from django.core.validators import MinValueValidator, MaxValueValidator
from django.utils import timezone
from django.core.exceptions import ValidationError
from decimal import Decimal
import json

User = get_user_model()


class ExamResult(models.Model):
    """
    Model to store final exam results and scores.
    """
    
    GRADE_CHOICES = [
        ('A+', 'A+ (90-100%)'),
        ('A', 'A (80-89%)'),
        ('B+', 'B+ (70-79%)'),
        ('B', 'B (60-69%)'),
        ('C+', 'C+ (50-59%)'),
        ('C', 'C (40-49%)'),
        ('D', 'D (30-39%)'),
        ('F', 'F (0-29%)'),
    ]
    
    exam_session = models.OneToOneField(
        'exams.ExamSession',
        on_delete=models.CASCADE,
        related_name='result',
        help_text='Exam session this result belongs to'
    )
    
    # Scoring Information
    total_score = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=0,
        help_text='Total score achieved'
    )
    
    max_score = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=0,
        help_text='Maximum possible score'
    )
    
    percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text='Percentage score'
    )
    
    grade = models.CharField(
        max_length=5,
        choices=GRADE_CHOICES,
        blank=True,
        help_text='Letter grade based on percentage'
    )
    
    # Detailed Scoring
    mcq_score = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=0,
        help_text='Score from MCQ questions'
    )
    
    descriptive_score = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=0,
        help_text='Score from descriptive questions'
    )
    
    coding_score = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=0,
        help_text='Score from coding questions'
    )
    
    # Shortlisting Information
    is_shortlisted = models.BooleanField(
        default=False,
        help_text='Whether candidate is shortlisted'
    )
    
    shortlist_rank = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text='Rank in shortlisted candidates'
    )
    
    # Evaluation Status
    auto_graded = models.BooleanField(
        default=False,
        help_text='Whether automatic grading is complete'
    )
    
    manual_grading_complete = models.BooleanField(
        default=False,
        help_text='Whether manual grading is complete'
    )
    
    evaluation_complete = models.BooleanField(
        default=False,
        help_text='Whether complete evaluation is finished'
    )
    
    # Metadata
    generated_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'evaluation_examresult'
        verbose_name = 'Exam Result'
        verbose_name_plural = 'Exam Results'
        ordering = ['-total_score', '-percentage']
    
    def __str__(self):
        return f"Result for {self.exam_session.candidate.username} - {self.exam_session.exam.title}"
    
    def calculate_percentage(self):
        """Calculate percentage score."""
        if self.max_score > 0:
            self.percentage = (self.total_score / self.max_score) * 100
        else:
            self.percentage = 0
        return self.percentage
    
    def calculate_grade(self):
        """Calculate letter grade based on percentage."""
        percentage = float(self.percentage)
        
        if percentage >= 90:
            self.grade = 'A+'
        elif percentage >= 80:
            self.grade = 'A'
        elif percentage >= 70:
            self.grade = 'B+'
        elif percentage >= 60:
            self.grade = 'B'
        elif percentage >= 50:
            self.grade = 'C+'
        elif percentage >= 40:
            self.grade = 'C'
        elif percentage >= 30:
            self.grade = 'D'
        else:
            self.grade = 'F'
        
        return self.grade
    
    def update_scores(self):
        """Update all score fields based on answer evaluations."""
        from .services import EvaluationService
        
        service = EvaluationService()
        scores = service.calculate_detailed_scores(self.exam_session)
        
        self.mcq_score = scores['mcq_score']
        self.descriptive_score = scores['descriptive_score']
        self.coding_score = scores['coding_score']
        self.total_score = scores['total_score']
        self.max_score = scores['max_score']
        
        self.calculate_percentage()
        self.calculate_grade()
        
        self.save()


class AnswerEvaluation(models.Model):
    """
    Model to store evaluation details for individual answers.
    """
    
    EVALUATION_STATUS_CHOICES = [
        ('pending', 'Pending Evaluation'),
        ('auto_graded', 'Auto Graded'),
        ('manually_graded', 'Manually Graded'),
        ('reviewed', 'Reviewed'),
        ('disputed', 'Disputed'),
    ]
    
    answer = models.OneToOneField(
        'exams.Answer',
        on_delete=models.CASCADE,
        related_name='evaluation',
        help_text='Answer being evaluated'
    )
    
    # Scoring Information
    points_awarded = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        default=0,
        help_text='Points awarded for this answer'
    )
    
    max_points = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        default=0,
        help_text='Maximum points possible for this answer'
    )
    
    is_correct = models.BooleanField(
        null=True,
        blank=True,
        help_text='Whether the answer is correct (for objective questions)'
    )
    
    # Evaluation Details
    evaluation_status = models.CharField(
        max_length=20,
        choices=EVALUATION_STATUS_CHOICES,
        default='pending',
        help_text='Current evaluation status'
    )
    
    auto_grade_result = models.JSONField(
        default=dict,
        blank=True,
        help_text='Detailed auto-grading results'
    )
    
    manual_feedback = models.TextField(
        blank=True,
        help_text='Manual grading feedback from examiner'
    )
    
    grading_rubric_scores = models.JSONField(
        default=dict,
        blank=True,
        help_text='Scores for individual rubric criteria'
    )
    
    # Grader Information
    auto_graded_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text='When auto-grading was completed'
    )
    
    manually_graded_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='graded_answers',
        limit_choices_to={'role__in': ['examiner', 'admin']},
        help_text='Examiner who manually graded this answer'
    )
    
    manually_graded_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text='When manual grading was completed'
    )
    
    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'evaluation_answerevaluation'
        verbose_name = 'Answer Evaluation'
        verbose_name_plural = 'Answer Evaluations'
        ordering = ['answer__session', 'answer__question__order']
    
    def __str__(self):
        return f"Evaluation for {self.answer}"
    
    def calculate_percentage(self):
        """Calculate percentage for this answer."""
        if self.max_points > 0:
            return (self.points_awarded / self.max_points) * 100
        return 0
    
    def mark_auto_graded(self, points_awarded, auto_grade_result=None):
        """Mark answer as auto-graded."""
        self.points_awarded = points_awarded
        self.max_points = self.answer.question.points
        self.is_correct = points_awarded == self.max_points
        self.evaluation_status = 'auto_graded'
        self.auto_grade_result = auto_grade_result or {}
        self.auto_graded_at = timezone.now()
        self.save()
    
    def mark_manually_graded(self, points_awarded, grader, feedback='', rubric_scores=None):
        """Mark answer as manually graded."""
        self.points_awarded = points_awarded
        self.max_points = self.answer.question.points
        self.evaluation_status = 'manually_graded'
        self.manual_feedback = feedback
        self.grading_rubric_scores = rubric_scores or {}
        self.manually_graded_by = grader
        self.manually_graded_at = timezone.now()
        self.save()


class GradingQueue(models.Model):
    """
    Model to manage manual grading queue for descriptive questions.
    """
    
    PRIORITY_CHOICES = [
        ('low', 'Low Priority'),
        ('normal', 'Normal Priority'),
        ('high', 'High Priority'),
        ('urgent', 'Urgent'),
    ]
    
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('assigned', 'Assigned'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('reviewed', 'Reviewed'),
    ]
    
    answer_evaluation = models.OneToOneField(
        AnswerEvaluation,
        on_delete=models.CASCADE,
        related_name='grading_queue_item',
        help_text='Answer evaluation in the queue'
    )
    
    # Queue Management
    priority = models.CharField(
        max_length=10,
        choices=PRIORITY_CHOICES,
        default='normal',
        help_text='Priority level for grading'
    )
    
    status = models.CharField(
        max_length=15,
        choices=STATUS_CHOICES,
        default='pending',
        help_text='Current status in the queue'
    )
    
    # Assignment Information
    assigned_to = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_gradings',
        limit_choices_to={'role__in': ['examiner', 'admin']},
        help_text='Examiner assigned to grade this answer'
    )
    
    assigned_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text='When the grading was assigned'
    )
    
    # Timing Information
    estimated_grading_time = models.PositiveIntegerField(
        default=300,  # 5 minutes
        help_text='Estimated grading time in seconds'
    )
    
    actual_grading_time = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text='Actual time spent grading in seconds'
    )
    
    due_date = models.DateTimeField(
        null=True,
        blank=True,
        help_text='Due date for completing the grading'
    )
    
    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'evaluation_gradingqueue'
        verbose_name = 'Grading Queue Item'
        verbose_name_plural = 'Grading Queue Items'
        ordering = ['-priority', 'created_at']
    
    def __str__(self):
        return f"Grading Queue: {self.answer_evaluation.answer}"
    
    def assign_to_grader(self, grader, due_date=None):
        """Assign grading to a specific examiner."""
        self.assigned_to = grader
        self.assigned_at = timezone.now()
        self.status = 'assigned'
        
        if due_date:
            self.due_date = due_date
        elif not self.due_date:
            # Default to 24 hours from assignment
            self.due_date = timezone.now() + timezone.timedelta(hours=24)
        
        self.save()
    
    def start_grading(self):
        """Mark grading as started."""
        if self.status != 'assigned':
            raise ValidationError('Can only start grading for assigned items')
        
        self.status = 'in_progress'
        self.save()
    
    def complete_grading(self, actual_time_seconds=None):
        """Mark grading as completed."""
        if self.status != 'in_progress':
            raise ValidationError('Can only complete in-progress grading')
        
        self.status = 'completed'
        if actual_time_seconds:
            self.actual_grading_time = actual_time_seconds
        
        self.save()
    
    @property
    def is_overdue(self):
        """Check if grading is overdue."""
        return (
            self.due_date and
            timezone.now() > self.due_date and
            self.status not in ['completed', 'reviewed']
        )


class ShortlistCriteria(models.Model):
    """
    Model to define shortlisting criteria for exams.
    """
    
    exam = models.OneToOneField(
        'exams.Exam',
        on_delete=models.CASCADE,
        related_name='shortlist_criteria',
        help_text='Exam these criteria apply to'
    )
    
    # Score-based Criteria
    minimum_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text='Minimum percentage required for shortlisting'
    )
    
    minimum_total_score = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=0,
        help_text='Minimum total score required'
    )
    
    # Question Type Weights
    mcq_weight = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=1.0,
        validators=[MinValueValidator(0), MaxValueValidator(10)],
        help_text='Weight for MCQ questions in final score'
    )
    
    descriptive_weight = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=1.0,
        validators=[MinValueValidator(0), MaxValueValidator(10)],
        help_text='Weight for descriptive questions in final score'
    )
    
    coding_weight = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=1.0,
        validators=[MinValueValidator(0), MaxValueValidator(10)],
        help_text='Weight for coding questions in final score'
    )
    
    # Quantity-based Criteria
    max_shortlisted_candidates = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text='Maximum number of candidates to shortlist'
    )
    
    shortlist_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text='Percentage of candidates to shortlist'
    )
    
    # Additional Criteria
    require_all_questions_attempted = models.BooleanField(
        default=False,
        help_text='Whether all questions must be attempted for shortlisting'
    )
    
    minimum_time_spent_minutes = models.PositiveIntegerField(
        default=0,
        help_text='Minimum time that must be spent on exam'
    )
    
    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'evaluation_shortlistcriteria'
        verbose_name = 'Shortlist Criteria'
        verbose_name_plural = 'Shortlist Criteria'
    
    def __str__(self):
        return f"Shortlist Criteria for {self.exam.title}"
    
    def calculate_weighted_score(self, mcq_score, descriptive_score, coding_score):
        """Calculate weighted total score."""
        weighted_score = (
            (mcq_score * self.mcq_weight) +
            (descriptive_score * self.descriptive_weight) +
            (coding_score * self.coding_weight)
        )
        return weighted_score
    
    def meets_criteria(self, exam_result):
        """Check if an exam result meets shortlisting criteria."""
        # Check minimum percentage
        if exam_result.percentage < self.minimum_percentage:
            return False, "Below minimum percentage"
        
        # Check minimum total score
        if exam_result.total_score < self.minimum_total_score:
            return False, "Below minimum total score"
        
        # Check time spent
        session = exam_result.exam_session
        time_spent_minutes = session.elapsed_seconds / 60
        if time_spent_minutes < self.minimum_time_spent_minutes:
            return False, "Insufficient time spent on exam"
        
        # Check if all questions attempted (if required)
        if self.require_all_questions_attempted:
            total_questions = session.exam.questions.filter(is_active=True).count()
            answered_questions = session.answers.count()
            if answered_questions < total_questions:
                return False, "Not all questions attempted"
        
        return True, "Meets all criteria"


class EvaluationReport(models.Model):
    """
    Model to store generated evaluation reports.
    """
    
    REPORT_TYPES = [
        ('individual', 'Individual Candidate Report'),
        ('exam_summary', 'Exam Summary Report'),
        ('shortlist', 'Shortlisted Candidates Report'),
        ('analytics', 'Analytics Report'),
    ]
    
    FORMAT_CHOICES = [
        ('pdf', 'PDF'),
        ('csv', 'CSV'),
        ('excel', 'Excel'),
        ('json', 'JSON'),
    ]
    
    exam = models.ForeignKey(
        'exams.Exam',
        on_delete=models.CASCADE,
        related_name='evaluation_reports',
        help_text='Exam this report is for'
    )
    
    report_type = models.CharField(
        max_length=20,
        choices=REPORT_TYPES,
        help_text='Type of report'
    )
    
    format = models.CharField(
        max_length=10,
        choices=FORMAT_CHOICES,
        help_text='Report format'
    )
    
    # Report Content
    title = models.CharField(
        max_length=200,
        help_text='Report title'
    )
    
    description = models.TextField(
        blank=True,
        help_text='Report description'
    )
    
    file_path = models.CharField(
        max_length=500,
        blank=True,
        help_text='Path to generated report file'
    )
    
    report_data = models.JSONField(
        default=dict,
        blank=True,
        help_text='Report data in JSON format'
    )
    
    # Generation Information
    generated_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='generated_reports',
        help_text='User who generated the report'
    )
    
    generated_at = models.DateTimeField(auto_now_add=True)
    
    # Filters and Parameters
    filters_applied = models.JSONField(
        default=dict,
        blank=True,
        help_text='Filters applied when generating the report'
    )
    
    # Metadata
    file_size_bytes = models.PositiveIntegerField(
        default=0,
        help_text='Size of generated file in bytes'
    )
    
    download_count = models.PositiveIntegerField(
        default=0,
        help_text='Number of times report has been downloaded'
    )
    
    class Meta:
        db_table = 'evaluation_evaluationreport'
        verbose_name = 'Evaluation Report'
        verbose_name_plural = 'Evaluation Reports'
        ordering = ['-generated_at']
    
    def __str__(self):
        return f"{self.title} ({self.get_format_display()})"
    
    def increment_download_count(self):
        """Increment download count."""
        self.download_count += 1
        self.save(update_fields=['download_count'])