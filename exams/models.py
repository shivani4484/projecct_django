"""
Exam models for the proctored exam platform.
"""

from django.db import models
from django.contrib.auth import get_user_model
from django.core.validators import MinValueValidator, MaxValueValidator
from django.utils import timezone
from django.core.exceptions import ValidationError
import json
import random

User = get_user_model()


class Exam(models.Model):
    """
    Main exam model with scheduling and configuration fields.
    """
    
    EXAM_STATUS_CHOICES = [
        ('draft', 'Draft'),
        ('scheduled', 'Scheduled'),
        ('active', 'Active'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]
    
    title = models.CharField(
        max_length=200,
        help_text='Title of the exam'
    )
    
    description = models.TextField(
        blank=True,
        help_text='Detailed description of the exam'
    )
    
    created_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='created_exams',
        limit_choices_to={'role': 'examiner'},
        help_text='Examiner who created this exam'
    )
    
    duration_minutes = models.PositiveIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(600)],
        help_text='Exam duration in minutes (1-600)'
    )
    
    start_time = models.DateTimeField(
        help_text='When the exam becomes available to candidates'
    )
    
    end_time = models.DateTimeField(
        help_text='When the exam is no longer available'
    )
    
    status = models.CharField(
        max_length=20,
        choices=EXAM_STATUS_CHOICES,
        default='draft',
        help_text='Current status of the exam'
    )
    
    # Proctoring Configuration
    is_proctored = models.BooleanField(
        default=True,
        help_text='Whether this exam requires proctoring'
    )
    
    require_webcam = models.BooleanField(
        default=True,
        help_text='Whether webcam is required for this exam'
    )
    
    require_microphone = models.BooleanField(
        default=True,
        help_text='Whether microphone is required for this exam'
    )
    
    # Question Configuration
    randomize_questions = models.BooleanField(
        default=True,
        help_text='Whether to randomize question order for each candidate'
    )
    
    randomize_options = models.BooleanField(
        default=True,
        help_text='Whether to randomize MCQ options for each candidate'
    )
    
    questions_per_session = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text='Number of questions to show per session (leave blank for all questions)'
    )
    
    # Scoring Configuration
    total_marks = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        default=0,
        help_text='Total marks for the exam (calculated automatically)'
    )
    
    passing_marks = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        default=0,
        help_text='Minimum marks required to pass'
    )
    
    # Access Control
    allowed_countries = models.JSONField(
        default=list,
        blank=True,
        help_text='List of allowed countries (empty means all countries allowed)'
    )
    
    require_identity_verification = models.BooleanField(
        default=True,
        help_text='Whether identity verification is required'
    )
    
    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'exams_exam'
        verbose_name = 'Exam'
        verbose_name_plural = 'Exams'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.title} ({self.get_status_display()})"
    
    def clean(self):
        """Validate exam data."""
        if self.start_time and self.end_time:
            if self.start_time >= self.end_time:
                raise ValidationError('Start time must be before end time')
            
            if self.end_time <= timezone.now() and self.status == 'scheduled':
                raise ValidationError('Cannot schedule exam in the past')
    
    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)
        # Recalculate total marks after saving
        self.update_total_marks()
    
    def update_total_marks(self):
        """Update total marks based on questions."""
        total = self.questions.aggregate(
            total=models.Sum('points')
        )['total'] or 0
        
        if self.total_marks != total:
            Exam.objects.filter(pk=self.pk).update(total_marks=total)
    
    @property
    def is_active(self):
        """Check if exam is currently active."""
        now = timezone.now()
        return (
            self.status == 'active' and
            self.start_time <= now <= self.end_time
        )
    
    @property
    def is_upcoming(self):
        """Check if exam is upcoming."""
        return (
            self.status == 'scheduled' and
            self.start_time > timezone.now()
        )
    
    @property
    def is_expired(self):
        """Check if exam has expired."""
        return self.end_time < timezone.now()
    
    def get_questions_for_session(self, randomize=None):
        """Get questions for a session with optional randomization."""
        questions = list(self.questions.filter(is_active=True).order_by('order'))
        
        if randomize is None:
            randomize = self.randomize_questions
        
        if randomize:
            random.shuffle(questions)
        
        if self.questions_per_session:
            questions = questions[:self.questions_per_session]
        
        return questions


class Question(models.Model):
    """
    Abstract base model for all question types.
    """
    
    QUESTION_TYPES = [
        ('mcq', 'Multiple Choice Question'),
        ('descriptive', 'Descriptive Question'),
        ('coding', 'Coding Question'),
    ]
    
    DIFFICULTY_LEVELS = [
        ('easy', 'Easy'),
        ('medium', 'Medium'),
        ('hard', 'Hard'),
    ]
    
    exam = models.ForeignKey(
        Exam,
        on_delete=models.CASCADE,
        related_name='questions',
        help_text='Exam this question belongs to'
    )
    
    question_type = models.CharField(
        max_length=20,
        choices=QUESTION_TYPES,
        help_text='Type of question'
    )
    
    title = models.CharField(
        max_length=200,
        help_text='Question title or summary'
    )
    
    content = models.TextField(
        help_text='Question content/description'
    )
    
    points = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
        help_text='Points awarded for correct answer'
    )
    
    difficulty = models.CharField(
        max_length=10,
        choices=DIFFICULTY_LEVELS,
        default='medium',
        help_text='Difficulty level of the question'
    )
    
    order = models.PositiveIntegerField(
        default=0,
        help_text='Display order within the exam'
    )
    
    is_active = models.BooleanField(
        default=True,
        help_text='Whether this question is active'
    )
    
    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'exams_question'
        verbose_name = 'Question'
        verbose_name_plural = 'Questions'
        ordering = ['exam', 'order']
        unique_together = ['exam', 'order']
    
    def __str__(self):
        return f"{self.title} ({self.get_question_type_display()})"
    
    def save(self, *args, **kwargs):
        # Auto-assign order if not set
        if not self.order:
            last_question = Question.objects.filter(exam=self.exam).order_by('-order').first()
            self.order = (last_question.order + 1) if last_question else 1
        
        super().save(*args, **kwargs)
        
        # Update exam total marks
        if self.exam_id:
            self.exam.update_total_marks()


class MCQQuestion(models.Model):
    """
    Multiple Choice Question specific fields.
    """
    
    question = models.OneToOneField(
        Question,
        on_delete=models.CASCADE,
        related_name='mcq_details',
        limit_choices_to={'question_type': 'mcq'}
    )
    
    allow_multiple_answers = models.BooleanField(
        default=False,
        help_text='Whether multiple options can be selected'
    )
    
    randomize_options = models.BooleanField(
        default=True,
        help_text='Whether to randomize option order'
    )
    
    class Meta:
        db_table = 'exams_mcqquestion'
        verbose_name = 'MCQ Question Details'
        verbose_name_plural = 'MCQ Question Details'
    
    def __str__(self):
        return f"MCQ Details for {self.question.title}"


class MCQOption(models.Model):
    """
    Options for Multiple Choice Questions.
    """
    
    mcq_question = models.ForeignKey(
        MCQQuestion,
        on_delete=models.CASCADE,
        related_name='options'
    )
    
    content = models.TextField(
        help_text='Option content'
    )
    
    is_correct = models.BooleanField(
        default=False,
        help_text='Whether this option is correct'
    )
    
    order = models.PositiveIntegerField(
        default=0,
        help_text='Display order of the option'
    )
    
    class Meta:
        db_table = 'exams_mcqoption'
        verbose_name = 'MCQ Option'
        verbose_name_plural = 'MCQ Options'
        ordering = ['mcq_question', 'order']
        unique_together = ['mcq_question', 'order']
    
    def __str__(self):
        return f"Option {self.order}: {self.content[:50]}"
    
    def save(self, *args, **kwargs):
        # Auto-assign order if not set
        if not self.order:
            last_option = MCQOption.objects.filter(mcq_question=self.mcq_question).order_by('-order').first()
            self.order = (last_option.order + 1) if last_option else 1
        
        super().save(*args, **kwargs)


class DescriptiveQuestion(models.Model):
    """
    Descriptive Question specific fields.
    """
    
    question = models.OneToOneField(
        Question,
        on_delete=models.CASCADE,
        related_name='descriptive_details',
        limit_choices_to={'question_type': 'descriptive'}
    )
    
    word_limit = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text='Maximum word limit for the answer'
    )
    
    sample_answer = models.TextField(
        blank=True,
        help_text='Sample answer for grading reference'
    )
    
    grading_rubric = models.JSONField(
        default=dict,
        blank=True,
        help_text='Grading criteria and rubric'
    )
    
    class Meta:
        db_table = 'exams_descriptivequestion'
        verbose_name = 'Descriptive Question Details'
        verbose_name_plural = 'Descriptive Question Details'
    
    def __str__(self):
        return f"Descriptive Details for {self.question.title}"


class CodingQuestion(models.Model):
    """
    Coding Question specific fields.
    """
    
    PROGRAMMING_LANGUAGES = [
        ('python', 'Python'),
        ('java', 'Java'),
        ('javascript', 'JavaScript'),
        ('cpp', 'C++'),
        ('c', 'C'),
        ('csharp', 'C#'),
        ('go', 'Go'),
        ('rust', 'Rust'),
    ]
    
    question = models.OneToOneField(
        Question,
        on_delete=models.CASCADE,
        related_name='coding_details',
        limit_choices_to={'question_type': 'coding'}
    )
    
    allowed_languages = models.JSONField(
        default=list,
        help_text='List of allowed programming languages'
    )
    
    starter_code = models.TextField(
        blank=True,
        help_text='Starter code template'
    )
    
    solution_code = models.TextField(
        blank=True,
        help_text='Reference solution code'
    )
    
    test_cases = models.JSONField(
        default=list,
        help_text='Test cases for automatic evaluation'
    )
    
    time_limit_seconds = models.PositiveIntegerField(
        default=30,
        help_text='Time limit for code execution'
    )
    
    memory_limit_mb = models.PositiveIntegerField(
        default=128,
        help_text='Memory limit in MB'
    )
    
    class Meta:
        db_table = 'exams_codingquestion'
        verbose_name = 'Coding Question Details'
        verbose_name_plural = 'Coding Question Details'
    
    def __str__(self):
        return f"Coding Details for {self.question.title}"


class ExamSession(models.Model):
    """
    Model to track individual candidate exam attempts.
    """
    
    SESSION_STATUS_CHOICES = [
        ('not_started', 'Not Started'),
        ('in_progress', 'In Progress'),
        ('paused', 'Paused'),
        ('submitted', 'Submitted'),
        ('auto_submitted', 'Auto Submitted'),
        ('cancelled', 'Cancelled'),
    ]
    
    candidate = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='exam_sessions',
        limit_choices_to={'role': 'candidate'},
        help_text='Candidate taking the exam'
    )
    
    exam = models.ForeignKey(
        Exam,
        on_delete=models.CASCADE,
        related_name='sessions',
        help_text='Exam being taken'
    )
    
    status = models.CharField(
        max_length=20,
        choices=SESSION_STATUS_CHOICES,
        default='not_started',
        help_text='Current status of the exam session'
    )
    
    # Timing Information
    start_time = models.DateTimeField(
        null=True,
        blank=True,
        help_text='When the candidate started the exam'
    )
    
    end_time = models.DateTimeField(
        null=True,
        blank=True,
        help_text='When the candidate finished/submitted the exam'
    )
    
    time_remaining_seconds = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text='Remaining time in seconds (for pause/resume)'
    )
    
    # Session Configuration
    questions_order = models.JSONField(
        default=list,
        blank=True,
        help_text='Randomized order of questions for this session'
    )
    
    current_question_index = models.PositiveIntegerField(
        default=0,
        help_text='Index of current question being answered'
    )
    
    # Location and Security
    ip_address = models.GenericIPAddressField(
        help_text='IP address from which exam is being taken'
    )
    
    location_data = models.JSONField(
        default=dict,
        blank=True,
        help_text='Geolocation and other location data'
    )
    
    user_agent = models.TextField(
        blank=True,
        help_text='Browser user agent string'
    )
    
    # Verification Status
    identity_verified = models.BooleanField(
        default=False,
        help_text='Whether identity verification was completed'
    )
    
    location_verified = models.BooleanField(
        default=False,
        help_text='Whether location verification was completed'
    )
    
    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'exams_examsession'
        verbose_name = 'Exam Session'
        verbose_name_plural = 'Exam Sessions'
        unique_together = ['candidate', 'exam']
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.candidate.username} - {self.exam.title} ({self.get_status_display()})"
    
    def clean(self):
        """Validate exam session data."""
        if self.start_time and self.end_time:
            if self.start_time >= self.end_time:
                raise ValidationError('Start time must be before end time')
        
        # Check if exam is available
        if self.exam and not self.exam.is_active:
            if self.exam.is_expired:
                raise ValidationError('Cannot start expired exam')
            elif not self.exam.is_upcoming:
                raise ValidationError('Exam is not available')
    
    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)
    
    @property
    def duration_minutes(self):
        """Get exam duration in minutes."""
        return self.exam.duration_minutes if self.exam else 0
    
    @property
    def duration_seconds(self):
        """Get exam duration in seconds."""
        return self.duration_minutes * 60
    
    @property
    def elapsed_seconds(self):
        """Calculate elapsed time in seconds."""
        if not self.start_time:
            return 0
        
        end_time = self.end_time or timezone.now()
        return int((end_time - self.start_time).total_seconds())
    
    @property
    def remaining_seconds(self):
        """Calculate remaining time in seconds."""
        if self.time_remaining_seconds is not None:
            return self.time_remaining_seconds
        
        if not self.start_time:
            return self.duration_seconds
        
        return max(0, self.duration_seconds - self.elapsed_seconds)
    
    @property
    def is_time_up(self):
        """Check if time is up."""
        return self.remaining_seconds <= 0
    
    @property
    def can_start(self):
        """Check if session can be started."""
        return (
            self.status == 'not_started' and
            self.exam.is_active and
            not self.is_time_up
        )
    
    @property
    def can_resume(self):
        """Check if session can be resumed."""
        return (
            self.status == 'paused' and
            self.exam.is_active and
            not self.is_time_up
        )
    
    @property
    def can_submit(self):
        """Check if session can be submitted."""
        return self.status in ['in_progress', 'paused']
    
    def start_session(self, ip_address, user_agent='', location_data=None):
        """Start the exam session."""
        if not self.can_start:
            raise ValidationError('Cannot start this session')
        
        self.status = 'in_progress'
        self.start_time = timezone.now()
        self.ip_address = ip_address
        self.user_agent = user_agent
        self.location_data = location_data or {}
        
        # Generate randomized question order if needed
        if self.exam.randomize_questions and not self.questions_order:
            questions = self.exam.get_questions_for_session(randomize=True)
            self.questions_order = [q.id for q in questions]
        elif not self.questions_order:
            questions = self.exam.get_questions_for_session(randomize=False)
            self.questions_order = [q.id for q in questions]
        
        self.save()
    
    def pause_session(self):
        """Pause the exam session."""
        if self.status != 'in_progress':
            raise ValidationError('Can only pause in-progress sessions')
        
        self.status = 'paused'
        self.time_remaining_seconds = self.remaining_seconds
        self.save()
    
    def resume_session(self):
        """Resume the exam session."""
        if not self.can_resume:
            raise ValidationError('Cannot resume this session')
        
        self.status = 'in_progress'
        # time_remaining_seconds will be used for calculation
        self.save()
    
    def submit_session(self, auto_submit=False):
        """Submit the exam session."""
        if not self.can_submit and not auto_submit:
            raise ValidationError('Cannot submit this session')
        
        self.status = 'auto_submitted' if auto_submit else 'submitted'
        self.end_time = timezone.now()
        self.save()
    
    def get_questions(self):
        """Get questions in the order for this session."""
        if not self.questions_order:
            return Question.objects.none()
        
        # Preserve the order from questions_order
        questions = Question.objects.filter(id__in=self.questions_order)
        question_dict = {q.id: q for q in questions}
        
        return [question_dict[qid] for qid in self.questions_order if qid in question_dict]
    
    def get_current_question(self):
        """Get the current question being answered."""
        questions = self.get_questions()
        if 0 <= self.current_question_index < len(questions):
            return questions[self.current_question_index]
        return None
    
    def move_to_next_question(self):
        """Move to the next question."""
        questions = self.get_questions()
        if self.current_question_index < len(questions) - 1:
            self.current_question_index += 1
            self.save()
            return True
        return False
    
    def move_to_previous_question(self):
        """Move to the previous question."""
        if self.current_question_index > 0:
            self.current_question_index -= 1
            self.save()
            return True
        return False


class Answer(models.Model):
    """
    Model to store candidate answers.
    """
    
    session = models.ForeignKey(
        ExamSession,
        on_delete=models.CASCADE,
        related_name='answers',
        help_text='Exam session this answer belongs to'
    )
    
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name='answers',
        help_text='Question being answered'
    )
    
    # Answer Content (polymorphic based on question type)
    answer_text = models.TextField(
        blank=True,
        help_text='Text answer for descriptive questions'
    )
    
    selected_options = models.JSONField(
        default=list,
        blank=True,
        help_text='Selected option IDs for MCQ questions'
    )
    
    code_answer = models.TextField(
        blank=True,
        help_text='Code answer for coding questions'
    )
    
    programming_language = models.CharField(
        max_length=20,
        blank=True,
        help_text='Programming language used for coding questions'
    )
    
    # Metadata
    is_flagged = models.BooleanField(
        default=False,
        help_text='Whether this answer is flagged for review'
    )
    
    time_spent_seconds = models.PositiveIntegerField(
        default=0,
        help_text='Time spent on this question in seconds'
    )
    
    submitted_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'exams_answer'
        verbose_name = 'Answer'
        verbose_name_plural = 'Answers'
        unique_together = ['session', 'question']
        ordering = ['session', 'question__order']
    
    def __str__(self):
        return f"Answer by {self.session.candidate.username} for {self.question.title}"
    
    def clean(self):
        """Validate answer data based on question type."""
        if self.question.question_type == 'mcq':
            if not self.selected_options:
                raise ValidationError('MCQ questions must have selected options')
        elif self.question.question_type == 'descriptive':
            if not self.answer_text.strip():
                raise ValidationError('Descriptive questions must have text answer')
        elif self.question.question_type == 'coding':
            if not self.code_answer.strip():
                raise ValidationError('Coding questions must have code answer')
            if not self.programming_language:
                raise ValidationError('Coding questions must specify programming language')
    
    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)
