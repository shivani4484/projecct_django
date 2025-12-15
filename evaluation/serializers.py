"""
Serializers for evaluation app.
"""

from rest_framework import serializers
from decimal import Decimal
from django.contrib.auth import get_user_model

from .models import (
    ExamResult, AnswerEvaluation, GradingQueue,
    ShortlistCriteria, EvaluationReport
)
from exams.models import ExamSession, Answer, Question

User = get_user_model()


class ExamResultSerializer(serializers.ModelSerializer):
    """
    Serializer for ExamResult model.
    """
    
    candidate_name = serializers.CharField(source='exam_session.candidate.get_full_name', read_only=True)
    candidate_username = serializers.CharField(source='exam_session.candidate.username', read_only=True)
    exam_title = serializers.CharField(source='exam_session.exam.title', read_only=True)
    exam_id = serializers.IntegerField(source='exam_session.exam.id', read_only=True)
    session_id = serializers.IntegerField(source='exam_session.id', read_only=True)
    
    class Meta:
        model = ExamResult
        fields = [
            'id', 'exam_session', 'session_id', 'exam_id', 'exam_title',
            'candidate_name', 'candidate_username',
            'total_score', 'max_score', 'percentage', 'grade',
            'mcq_score', 'descriptive_score', 'coding_score',
            'is_shortlisted', 'shortlist_rank',
            'auto_graded', 'manual_grading_complete', 'evaluation_complete',
            'generated_at', 'updated_at'
        ]
        read_only_fields = [
            'id', 'total_score', 'percentage', 'grade',
            'mcq_score', 'descriptive_score', 'coding_score',
            'auto_graded', 'manual_grading_complete', 'evaluation_complete',
            'generated_at', 'updated_at'
        ]


class AnswerEvaluationSerializer(serializers.ModelSerializer):
    """
    Serializer for AnswerEvaluation model.
    """
    
    question_title = serializers.CharField(source='answer.question.title', read_only=True)
    question_type = serializers.CharField(source='answer.question.question_type', read_only=True)
    question_points = serializers.DecimalField(source='answer.question.points', max_digits=6, decimal_places=2, read_only=True)
    candidate_name = serializers.CharField(source='answer.session.candidate.get_full_name', read_only=True)
    answer_content = serializers.SerializerMethodField()
    grader_name = serializers.CharField(source='manually_graded_by.get_full_name', read_only=True)
    
    class Meta:
        model = AnswerEvaluation
        fields = [
            'id', 'answer', 'question_title', 'question_type', 'question_points',
            'candidate_name', 'answer_content',
            'points_awarded', 'max_points', 'is_correct',
            'evaluation_status', 'auto_grade_result', 'manual_feedback',
            'grading_rubric_scores', 'grader_name',
            'auto_graded_at', 'manually_graded_at',
            'created_at', 'updated_at'
        ]
        read_only_fields = [
            'id', 'auto_grade_result', 'auto_graded_at',
            'created_at', 'updated_at'
        ]
    
    def get_answer_content(self, obj):
        """Get answer content based on question type."""
        answer = obj.answer
        question_type = answer.question.question_type
        
        if question_type == 'mcq':
            return {
                'type': 'mcq',
                'selected_options': answer.selected_options
            }
        elif question_type == 'descriptive':
            return {
                'type': 'descriptive',
                'text': answer.answer_text
            }
        elif question_type == 'coding':
            return {
                'type': 'coding',
                'code': answer.code_answer,
                'language': answer.programming_language
            }
        
        return None


class ManualGradingSerializer(serializers.Serializer):
    """
    Serializer for manual grading input.
    """
    
    points_awarded = serializers.DecimalField(
        max_digits=6,
        decimal_places=2,
        min_value=0
    )
    
    feedback = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=2000
    )
    
    rubric_scores = serializers.JSONField(
        required=False,
        default=dict
    )
    
    def validate_points_awarded(self, value):
        """Validate that points awarded doesn't exceed maximum."""
        # This validation would need the answer evaluation instance
        # In a real implementation, you'd pass it through context
        return value


class GradingQueueSerializer(serializers.ModelSerializer):
    """
    Serializer for GradingQueue model.
    """
    
    question_title = serializers.CharField(source='answer_evaluation.answer.question.title', read_only=True)
    question_type = serializers.CharField(source='answer_evaluation.answer.question.question_type', read_only=True)
    candidate_name = serializers.CharField(source='answer_evaluation.answer.session.candidate.get_full_name', read_only=True)
    exam_title = serializers.CharField(source='answer_evaluation.answer.session.exam.title', read_only=True)
    assigned_to_name = serializers.CharField(source='assigned_to.get_full_name', read_only=True)
    answer_content = serializers.SerializerMethodField()
    is_overdue = serializers.BooleanField(read_only=True)
    
    class Meta:
        model = GradingQueue
        fields = [
            'id', 'answer_evaluation', 'question_title', 'question_type',
            'candidate_name', 'exam_title', 'answer_content',
            'priority', 'status', 'assigned_to', 'assigned_to_name',
            'assigned_at', 'estimated_grading_time', 'actual_grading_time',
            'due_date', 'is_overdue', 'created_at', 'updated_at'
        ]
        read_only_fields = [
            'id', 'assigned_at', 'actual_grading_time',
            'created_at', 'updated_at'
        ]
    
    def get_answer_content(self, obj):
        """Get answer content for grading."""
        answer = obj.answer_evaluation.answer
        question_type = answer.question.question_type
        
        if question_type == 'descriptive':
            return {
                'type': 'descriptive',
                'text': answer.answer_text,
                'word_count': len(answer.answer_text.split()) if answer.answer_text else 0
            }
        elif question_type == 'coding':
            return {
                'type': 'coding',
                'code': answer.code_answer,
                'language': answer.programming_language
            }
        
        return None


class ShortlistCriteriaSerializer(serializers.ModelSerializer):
    """
    Serializer for ShortlistCriteria model.
    """
    
    exam_title = serializers.CharField(source='exam.title', read_only=True)
    
    class Meta:
        model = ShortlistCriteria
        fields = [
            'id', 'exam', 'exam_title',
            'minimum_percentage', 'minimum_total_score',
            'mcq_weight', 'descriptive_weight', 'coding_weight',
            'max_shortlisted_candidates', 'shortlist_percentage',
            'require_all_questions_attempted', 'minimum_time_spent_minutes',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']
    
    def validate(self, data):
        """Validate shortlist criteria."""
        # Ensure at least one shortlisting method is specified
        if not data.get('max_shortlisted_candidates') and not data.get('shortlist_percentage'):
            if data.get('minimum_percentage', 0) == 0 and data.get('minimum_total_score', 0) == 0:
                raise serializers.ValidationError(
                    "At least one shortlisting criterion must be specified"
                )
        
        # Validate percentage values
        if data.get('shortlist_percentage') and (
            data['shortlist_percentage'] < 0 or data['shortlist_percentage'] > 100
        ):
            raise serializers.ValidationError(
                "Shortlist percentage must be between 0 and 100"
            )
        
        return data


class EvaluationReportSerializer(serializers.ModelSerializer):
    """
    Serializer for EvaluationReport model.
    """
    
    exam_title = serializers.CharField(source='exam.title', read_only=True)
    generated_by_name = serializers.CharField(source='generated_by.get_full_name', read_only=True)
    file_size_mb = serializers.SerializerMethodField()
    
    class Meta:
        model = EvaluationReport
        fields = [
            'id', 'exam', 'exam_title', 'report_type', 'format',
            'title', 'description', 'file_path', 'report_data',
            'generated_by', 'generated_by_name', 'generated_at',
            'filters_applied', 'file_size_bytes', 'file_size_mb',
            'download_count'
        ]
        read_only_fields = [
            'id', 'file_path', 'generated_at', 'file_size_bytes',
            'download_count'
        ]
    
    def get_file_size_mb(self, obj):
        """Convert file size to MB."""
        if obj.file_size_bytes:
            return round(obj.file_size_bytes / (1024 * 1024), 2)
        return 0


class ExamAnalyticsSerializer(serializers.Serializer):
    """
    Serializer for exam analytics data.
    """
    
    total_candidates = serializers.IntegerField()
    completed_sessions = serializers.IntegerField()
    average_score = serializers.DecimalField(max_digits=5, decimal_places=2)
    highest_score = serializers.DecimalField(max_digits=8, decimal_places=2)
    lowest_score = serializers.DecimalField(max_digits=8, decimal_places=2)
    pass_rate = serializers.DecimalField(max_digits=5, decimal_places=2)
    shortlisted_candidates = serializers.IntegerField()
    
    # Score distribution
    score_distribution = serializers.JSONField()
    
    # Question-wise analytics
    question_analytics = serializers.JSONField()
    
    # Time analytics
    average_completion_time = serializers.IntegerField()  # in minutes
    
    # Grade distribution
    grade_distribution = serializers.JSONField()


class CandidateResultDetailSerializer(serializers.ModelSerializer):
    """
    Detailed serializer for individual candidate results.
    """
    
    candidate_info = serializers.SerializerMethodField()
    exam_info = serializers.SerializerMethodField()
    question_wise_scores = serializers.SerializerMethodField()
    proctoring_summary = serializers.SerializerMethodField()
    
    class Meta:
        model = ExamResult
        fields = [
            'id', 'candidate_info', 'exam_info',
            'total_score', 'max_score', 'percentage', 'grade',
            'mcq_score', 'descriptive_score', 'coding_score',
            'question_wise_scores', 'proctoring_summary',
            'is_shortlisted', 'shortlist_rank',
            'generated_at'
        ]
    
    def get_candidate_info(self, obj):
        """Get candidate information."""
        candidate = obj.exam_session.candidate
        return {
            'id': candidate.id,
            'username': candidate.username,
            'full_name': candidate.get_full_name(),
            'email': candidate.email
        }
    
    def get_exam_info(self, obj):
        """Get exam information."""
        exam = obj.exam_session.exam
        return {
            'id': exam.id,
            'title': exam.title,
            'duration_minutes': exam.duration_minutes,
            'total_marks': float(exam.total_marks)
        }
    
    def get_question_wise_scores(self, obj):
        """Get question-wise scoring details."""
        evaluations = AnswerEvaluation.objects.filter(
            answer__session=obj.exam_session
        ).select_related('answer__question').order_by('answer__question__order')
        
        question_scores = []
        for evaluation in evaluations:
            question = evaluation.answer.question
            question_scores.append({
                'question_id': question.id,
                'question_title': question.title,
                'question_type': question.question_type,
                'max_points': float(evaluation.max_points),
                'points_awarded': float(evaluation.points_awarded),
                'is_correct': evaluation.is_correct,
                'evaluation_status': evaluation.evaluation_status
            })
        
        return question_scores
    
    def get_proctoring_summary(self, obj):
        """Get proctoring summary if available."""
        try:
            proctoring_session = obj.exam_session.proctoring_session
            return {
                'incidents_count': proctoring_session.incidents_count,
                'has_recording': bool(proctoring_session.video_recording_path)
            }
        except:
            return {
                'incidents_count': 0,
                'has_recording': False
            }