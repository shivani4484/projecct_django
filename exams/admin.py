"""
Admin configuration for exam models.
"""

from django.contrib import admin
from django.utils.html import format_html
from .models import (
    Exam, Question, MCQQuestion, MCQOption, 
    DescriptiveQuestion, CodingQuestion, ExamSession, Answer
)


class MCQOptionInline(admin.TabularInline):
    """Inline admin for MCQ options."""
    model = MCQOption
    extra = 4
    fields = ['content', 'is_correct', 'order']
    ordering = ['order']


@admin.register(MCQQuestion)
class MCQQuestionAdmin(admin.ModelAdmin):
    """Admin for MCQ Question details."""
    list_display = ['question', 'allow_multiple_answers', 'randomize_options']
    list_filter = ['allow_multiple_answers', 'randomize_options']
    inlines = [MCQOptionInline]
    
    def get_queryset(self, request):
        return super().get_queryset(request).select_related('question')


@admin.register(DescriptiveQuestion)
class DescriptiveQuestionAdmin(admin.ModelAdmin):
    """Admin for Descriptive Question details."""
    list_display = ['question', 'word_limit']
    list_filter = ['word_limit']
    fields = ['question', 'word_limit', 'sample_answer', 'grading_rubric']
    
    def get_queryset(self, request):
        return super().get_queryset(request).select_related('question')


@admin.register(CodingQuestion)
class CodingQuestionAdmin(admin.ModelAdmin):
    """Admin for Coding Question details."""
    list_display = ['question', 'get_languages', 'time_limit_seconds', 'memory_limit_mb']
    list_filter = ['time_limit_seconds', 'memory_limit_mb']
    fields = [
        'question', 'allowed_languages', 'starter_code', 'solution_code',
        'test_cases', 'time_limit_seconds', 'memory_limit_mb'
    ]
    
    def get_languages(self, obj):
        """Display allowed languages."""
        return ', '.join(obj.allowed_languages) if obj.allowed_languages else 'None'
    get_languages.short_description = 'Languages'
    
    def get_queryset(self, request):
        return super().get_queryset(request).select_related('question')


class QuestionInline(admin.TabularInline):
    """Inline admin for questions."""
    model = Question
    extra = 0
    fields = ['title', 'question_type', 'points', 'difficulty', 'order', 'is_active']
    ordering = ['order']
    show_change_link = True


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    """Admin for Questions."""
    list_display = [
        'title', 'exam', 'question_type', 'points', 
        'difficulty', 'order', 'is_active'
    ]
    list_filter = ['question_type', 'difficulty', 'is_active', 'exam']
    search_fields = ['title', 'content', 'exam__title']
    list_editable = ['order', 'is_active']
    ordering = ['exam', 'order']
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('exam', 'question_type', 'title', 'content')
        }),
        ('Scoring & Difficulty', {
            'fields': ('points', 'difficulty')
        }),
        ('Display Options', {
            'fields': ('order', 'is_active')
        }),
    )
    
    def get_queryset(self, request):
        return super().get_queryset(request).select_related('exam', 'exam__created_by')


@admin.register(Exam)
class ExamAdmin(admin.ModelAdmin):
    """Admin for Exams."""
    list_display = [
        'title', 'created_by', 'status', 'start_time', 
        'end_time', 'duration_minutes', 'total_marks', 'is_proctored'
    ]
    list_filter = [
        'status', 'is_proctored', 'require_webcam', 'require_microphone',
        'randomize_questions', 'created_by'
    ]
    search_fields = ['title', 'description', 'created_by__username']
    list_editable = ['status']
    date_hierarchy = 'start_time'
    ordering = ['-created_at']
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('title', 'description', 'created_by', 'status')
        }),
        ('Scheduling', {
            'fields': ('start_time', 'end_time', 'duration_minutes')
        }),
        ('Proctoring Configuration', {
            'fields': (
                'is_proctored', 'require_webcam', 'require_microphone',
                'require_identity_verification'
            )
        }),
        ('Question Configuration', {
            'fields': (
                'randomize_questions', 'randomize_options', 'questions_per_session'
            )
        }),
        ('Scoring Configuration', {
            'fields': ('total_marks', 'passing_marks')
        }),
        ('Access Control', {
            'fields': ('allowed_countries',)
        }),
    )
    
    readonly_fields = ['total_marks']
    inlines = [QuestionInline]
    
    def get_queryset(self, request):
        return super().get_queryset(request).select_related('created_by')
    
    def save_model(self, request, obj, form, change):
        """Set created_by to current user if not set."""
        if not change and not obj.created_by_id:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


class AnswerInline(admin.TabularInline):
    """Inline admin for answers."""
    model = Answer
    extra = 0
    fields = ['question', 'answer_text', 'selected_options', 'code_answer', 'time_spent_seconds']
    readonly_fields = ['question', 'submitted_at']
    show_change_link = True


@admin.register(ExamSession)
class ExamSessionAdmin(admin.ModelAdmin):
    """Admin for Exam Sessions."""
    list_display = [
        'candidate', 'exam', 'status', 'start_time', 'end_time',
        'remaining_seconds', 'identity_verified', 'location_verified'
    ]
    list_filter = [
        'status', 'identity_verified', 'location_verified',
        'exam', 'start_time'
    ]
    search_fields = ['candidate__username', 'exam__title', 'ip_address']
    date_hierarchy = 'start_time'
    ordering = ['-created_at']
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('candidate', 'exam', 'status')
        }),
        ('Timing', {
            'fields': (
                'start_time', 'end_time', 'time_remaining_seconds',
                'current_question_index'
            )
        }),
        ('Security & Verification', {
            'fields': (
                'ip_address', 'location_data', 'user_agent',
                'identity_verified', 'location_verified'
            )
        }),
        ('Configuration', {
            'fields': ('questions_order',),
            'classes': ('collapse',)
        }),
    )
    
    readonly_fields = ['created_at', 'updated_at']
    inlines = [AnswerInline]
    
    def get_queryset(self, request):
        return super().get_queryset(request).select_related('candidate', 'exam')


@admin.register(Answer)
class AnswerAdmin(admin.ModelAdmin):
    """Admin for Answers."""
    list_display = [
        'session', 'question', 'get_question_type', 'is_flagged',
        'time_spent_seconds', 'submitted_at'
    ]
    list_filter = [
        'question__question_type', 'is_flagged', 'programming_language',
        'submitted_at'
    ]
    search_fields = [
        'session__candidate__username', 'question__title',
        'answer_text', 'code_answer'
    ]
    date_hierarchy = 'submitted_at'
    ordering = ['-submitted_at']
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('session', 'question', 'is_flagged', 'time_spent_seconds')
        }),
        ('Answer Content', {
            'fields': ('answer_text', 'selected_options', 'code_answer', 'programming_language')
        }),
    )
    
    readonly_fields = ['submitted_at', 'updated_at']
    
    def get_question_type(self, obj):
        """Display question type."""
        return obj.question.get_question_type_display()
    get_question_type.short_description = 'Question Type'
    
    def get_queryset(self, request):
        return super().get_queryset(request).select_related(
            'session__candidate', 'session__exam', 'question'
        )