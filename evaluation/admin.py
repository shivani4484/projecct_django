"""
Admin configuration for evaluation app.
"""

from django.contrib import admin
from django.utils.html import format_html
from django.urls import reverse
from django.utils import timezone

from .models import (
    ExamResult, AnswerEvaluation, GradingQueue,
    ShortlistCriteria, EvaluationReport
)


@admin.register(ExamResult)
class ExamResultAdmin(admin.ModelAdmin):
    """
    Admin interface for ExamResult model.
    """
    
    list_display = [
        'candidate_name', 'exam_title', 'total_score', 'percentage',
        'grade', 'is_shortlisted', 'evaluation_status', 'generated_at'
    ]
    
    list_filter = [
        'grade', 'is_shortlisted', 'auto_graded',
        'manual_grading_complete', 'evaluation_complete',
        'generated_at'
    ]
    
    search_fields = [
        'exam_session__candidate__username',
        'exam_session__candidate__first_name',
        'exam_session__candidate__last_name',
        'exam_session__exam__title'
    ]
    
    readonly_fields = [
        'exam_session', 'total_score', 'max_score', 'percentage',
        'grade', 'mcq_score', 'descriptive_score', 'coding_score',
        'generated_at', 'updated_at'
    ]
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('exam_session',)
        }),
        ('Scores', {
            'fields': (
                'total_score', 'max_score', 'percentage', 'grade',
                'mcq_score', 'descriptive_score', 'coding_score'
            )
        }),
        ('Shortlisting', {
            'fields': ('is_shortlisted', 'shortlist_rank')
        }),
        ('Evaluation Status', {
            'fields': (
                'auto_graded', 'manual_grading_complete', 'evaluation_complete'
            )
        }),
        ('Timestamps', {
            'fields': ('generated_at', 'updated_at')
        })
    )
    
    def candidate_name(self, obj):
        """Get candidate name."""
        return obj.exam_session.candidate.get_full_name()
    candidate_name.short_description = 'Candidate'
    candidate_name.admin_order_field = 'exam_session__candidate__first_name'
    
    def exam_title(self, obj):
        """Get exam title."""
        return obj.exam_session.exam.title
    exam_title.short_description = 'Exam'
    exam_title.admin_order_field = 'exam_session__exam__title'
    
    def evaluation_status(self, obj):
        """Get evaluation status with color coding."""
        if obj.evaluation_complete:
            return format_html('<span style="color: green;">Complete</span>')
        elif obj.auto_graded and not obj.manual_grading_complete:
            return format_html('<span style="color: orange;">Pending Manual Grading</span>')
        elif not obj.auto_graded:
            return format_html('<span style="color: red;">Not Started</span>')
        else:
            return format_html('<span style="color: blue;">In Progress</span>')
    evaluation_status.short_description = 'Status'


@admin.register(AnswerEvaluation)
class AnswerEvaluationAdmin(admin.ModelAdmin):
    """
    Admin interface for AnswerEvaluation model.
    """
    
    list_display = [
        'question_title', 'candidate_name', 'question_type',
        'points_awarded', 'max_points', 'evaluation_status',
        'grader_name', 'updated_at'
    ]
    
    list_filter = [
        'evaluation_status', 'is_correct',
        'answer__question__question_type',
        'auto_graded_at', 'manually_graded_at'
    ]
    
    search_fields = [
        'answer__session__candidate__username',
        'answer__question__title',
        'answer__session__exam__title'
    ]
    
    readonly_fields = [
        'answer', 'max_points', 'auto_grade_result',
        'auto_graded_at', 'created_at', 'updated_at'
    ]
    
    fieldsets = (
        ('Answer Information', {
            'fields': ('answer', 'max_points')
        }),
        ('Evaluation', {
            'fields': (
                'points_awarded', 'is_correct', 'evaluation_status'
            )
        }),
        ('Auto Grading', {
            'fields': ('auto_grade_result', 'auto_graded_at')
        }),
        ('Manual Grading', {
            'fields': (
                'manual_feedback', 'grading_rubric_scores',
                'manually_graded_by', 'manually_graded_at'
            )
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at')
        })
    )
    
    def question_title(self, obj):
        """Get question title."""
        return obj.answer.question.title
    question_title.short_description = 'Question'
    
    def candidate_name(self, obj):
        """Get candidate name."""
        return obj.answer.session.candidate.get_full_name()
    candidate_name.short_description = 'Candidate'
    
    def question_type(self, obj):
        """Get question type."""
        return obj.answer.question.get_question_type_display()
    question_type.short_description = 'Type'
    
    def grader_name(self, obj):
        """Get grader name."""
        if obj.manually_graded_by:
            return obj.manually_graded_by.get_full_name()
        return '-'
    grader_name.short_description = 'Grader'


@admin.register(GradingQueue)
class GradingQueueAdmin(admin.ModelAdmin):
    """
    Admin interface for GradingQueue model.
    """
    
    list_display = [
        'question_title', 'candidate_name', 'priority',
        'status', 'assigned_to_name', 'due_date',
        'is_overdue_display', 'created_at'
    ]
    
    list_filter = [
        'priority', 'status', 'assigned_to',
        'due_date', 'created_at'
    ]
    
    search_fields = [
        'answer_evaluation__answer__session__candidate__username',
        'answer_evaluation__answer__question__title',
        'assigned_to__username'
    ]
    
    readonly_fields = [
        'answer_evaluation', 'assigned_at', 'actual_grading_time',
        'created_at', 'updated_at'
    ]
    
    fieldsets = (
        ('Queue Item', {
            'fields': ('answer_evaluation', 'priority', 'status')
        }),
        ('Assignment', {
            'fields': (
                'assigned_to', 'assigned_at', 'due_date'
            )
        }),
        ('Timing', {
            'fields': (
                'estimated_grading_time', 'actual_grading_time'
            )
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at')
        })
    )
    
    def question_title(self, obj):
        """Get question title."""
        return obj.answer_evaluation.answer.question.title
    question_title.short_description = 'Question'
    
    def candidate_name(self, obj):
        """Get candidate name."""
        return obj.answer_evaluation.answer.session.candidate.get_full_name()
    candidate_name.short_description = 'Candidate'
    
    def assigned_to_name(self, obj):
        """Get assigned grader name."""
        if obj.assigned_to:
            return obj.assigned_to.get_full_name()
        return '-'
    assigned_to_name.short_description = 'Assigned To'
    
    def is_overdue_display(self, obj):
        """Display overdue status with color coding."""
        if obj.is_overdue:
            return format_html('<span style="color: red;">Overdue</span>')
        return format_html('<span style="color: green;">On Time</span>')
    is_overdue_display.short_description = 'Status'


@admin.register(ShortlistCriteria)
class ShortlistCriteriaAdmin(admin.ModelAdmin):
    """
    Admin interface for ShortlistCriteria model.
    """
    
    list_display = [
        'exam_title', 'minimum_percentage', 'minimum_total_score',
        'max_shortlisted_candidates', 'shortlist_percentage',
        'created_at'
    ]
    
    list_filter = [
        'require_all_questions_attempted',
        'created_at', 'updated_at'
    ]
    
    search_fields = [
        'exam__title', 'exam__created_by__username'
    ]
    
    readonly_fields = ['created_at', 'updated_at']
    
    fieldsets = (
        ('Exam', {
            'fields': ('exam',)
        }),
        ('Score Criteria', {
            'fields': (
                'minimum_percentage', 'minimum_total_score'
            )
        }),
        ('Question Weights', {
            'fields': (
                'mcq_weight', 'descriptive_weight', 'coding_weight'
            )
        }),
        ('Quantity Limits', {
            'fields': (
                'max_shortlisted_candidates', 'shortlist_percentage'
            )
        }),
        ('Additional Criteria', {
            'fields': (
                'require_all_questions_attempted',
                'minimum_time_spent_minutes'
            )
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at')
        })
    )
    
    def exam_title(self, obj):
        """Get exam title."""
        return obj.exam.title
    exam_title.short_description = 'Exam'
    exam_title.admin_order_field = 'exam__title'


@admin.register(EvaluationReport)
class EvaluationReportAdmin(admin.ModelAdmin):
    """
    Admin interface for EvaluationReport model.
    """
    
    list_display = [
        'title', 'exam_title', 'report_type', 'format',
        'generated_by_name', 'file_size_display',
        'download_count', 'generated_at'
    ]
    
    list_filter = [
        'report_type', 'format', 'generated_at'
    ]
    
    search_fields = [
        'title', 'exam__title', 'generated_by__username'
    ]
    
    readonly_fields = [
        'exam', 'generated_by', 'generated_at',
        'file_size_bytes', 'download_count'
    ]
    
    fieldsets = (
        ('Report Information', {
            'fields': (
                'exam', 'report_type', 'format',
                'title', 'description'
            )
        }),
        ('Content', {
            'fields': ('file_path', 'report_data', 'filters_applied')
        }),
        ('Generation Info', {
            'fields': (
                'generated_by', 'generated_at',
                'file_size_bytes', 'download_count'
            )
        })
    )
    
    def exam_title(self, obj):
        """Get exam title."""
        return obj.exam.title
    exam_title.short_description = 'Exam'
    
    def generated_by_name(self, obj):
        """Get generator name."""
        return obj.generated_by.get_full_name()
    generated_by_name.short_description = 'Generated By'
    
    def file_size_display(self, obj):
        """Display file size in human readable format."""
        if obj.file_size_bytes:
            if obj.file_size_bytes < 1024:
                return f"{obj.file_size_bytes} B"
            elif obj.file_size_bytes < 1024 * 1024:
                return f"{obj.file_size_bytes / 1024:.1f} KB"
            else:
                return f"{obj.file_size_bytes / (1024 * 1024):.1f} MB"
        return "0 B"
    file_size_display.short_description = 'File Size'