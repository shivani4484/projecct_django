"""
Serializers for exam models.
"""

from rest_framework import serializers
from django.utils import timezone
from django.contrib.auth import get_user_model
from .models import (
    Exam, Question, MCQQuestion, MCQOption,
    DescriptiveQuestion, CodingQuestion
)

User = get_user_model()


class MCQOptionSerializer(serializers.ModelSerializer):
    """Serializer for MCQ options."""
    
    class Meta:
        model = MCQOption
        fields = ['id', 'content', 'is_correct', 'order']
        extra_kwargs = {
            'order': {'required': False}
        }


class MCQQuestionDetailSerializer(serializers.ModelSerializer):
    """Serializer for MCQ question details."""
    
    options = MCQOptionSerializer(many=True, required=False)
    
    class Meta:
        model = MCQQuestion
        fields = ['allow_multiple_answers', 'randomize_options', 'options']
    
    def create(self, validated_data):
        options_data = validated_data.pop('options', [])
        mcq_question = MCQQuestion.objects.create(**validated_data)
        
        for option_data in options_data:
            MCQOption.objects.create(mcq_question=mcq_question, **option_data)
        
        return mcq_question
    
    def update(self, instance, validated_data):
        options_data = validated_data.pop('options', None)
        
        # Update MCQ question fields
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        
        # Update options if provided
        if options_data is not None:
            # Delete existing options
            instance.options.all().delete()
            
            # Create new options
            for option_data in options_data:
                MCQOption.objects.create(mcq_question=instance, **option_data)
        
        return instance


class DescriptiveQuestionDetailSerializer(serializers.ModelSerializer):
    """Serializer for descriptive question details."""
    
    class Meta:
        model = DescriptiveQuestion
        fields = ['word_limit', 'sample_answer', 'grading_rubric']


class CodingQuestionDetailSerializer(serializers.ModelSerializer):
    """Serializer for coding question details."""
    
    class Meta:
        model = CodingQuestion
        fields = [
            'allowed_languages', 'starter_code', 'solution_code',
            'test_cases', 'time_limit_seconds', 'memory_limit_mb'
        ]


class QuestionSerializer(serializers.ModelSerializer):
    """Serializer for questions with polymorphic support."""
    
    mcq_details = MCQQuestionDetailSerializer(required=False, allow_null=True)
    descriptive_details = DescriptiveQuestionDetailSerializer(required=False, allow_null=True)
    coding_details = CodingQuestionDetailSerializer(required=False, allow_null=True)
    
    class Meta:
        model = Question
        fields = [
            'id', 'question_type', 'title', 'content', 'points',
            'difficulty', 'order', 'is_active', 'created_at', 'updated_at',
            'mcq_details', 'descriptive_details', 'coding_details'
        ]
        extra_kwargs = {
            'order': {'required': False},
            'exam': {'write_only': True}
        }
    
    def validate(self, data):
        """Validate question data based on type."""
        question_type = data.get('question_type')
        
        if question_type == 'mcq':
            if 'mcq_details' not in data or not data['mcq_details']:
                raise serializers.ValidationError(
                    "MCQ questions must include mcq_details"
                )
        elif question_type == 'descriptive':
            if 'descriptive_details' not in data:
                data['descriptive_details'] = {}
        elif question_type == 'coding':
            if 'coding_details' not in data or not data['coding_details']:
                raise serializers.ValidationError(
                    "Coding questions must include coding_details"
                )
        
        return data
    
    def create(self, validated_data):
        """Create question with type-specific details."""
        mcq_data = validated_data.pop('mcq_details', None)
        descriptive_data = validated_data.pop('descriptive_details', None)
        coding_data = validated_data.pop('coding_details', None)
        
        question = Question.objects.create(**validated_data)
        
        # Create type-specific details
        if question.question_type == 'mcq' and mcq_data:
            mcq_serializer = MCQQuestionDetailSerializer(data=mcq_data)
            if mcq_serializer.is_valid(raise_exception=True):
                mcq_serializer.save(question=question)
        
        elif question.question_type == 'descriptive':
            if descriptive_data is None:
                descriptive_data = {}
            DescriptiveQuestion.objects.create(question=question, **descriptive_data)
        
        elif question.question_type == 'coding' and coding_data:
            CodingQuestion.objects.create(question=question, **coding_data)
        
        return question
    
    def update(self, instance, validated_data):
        """Update question with type-specific details."""
        mcq_data = validated_data.pop('mcq_details', None)
        descriptive_data = validated_data.pop('descriptive_details', None)
        coding_data = validated_data.pop('coding_details', None)
        
        # Update base question fields
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        
        # Update type-specific details
        if instance.question_type == 'mcq' and mcq_data is not None:
            mcq_question, created = MCQQuestion.objects.get_or_create(question=instance)
            mcq_serializer = MCQQuestionDetailSerializer(mcq_question, data=mcq_data)
            if mcq_serializer.is_valid(raise_exception=True):
                mcq_serializer.save()
        
        elif instance.question_type == 'descriptive' and descriptive_data is not None:
            descriptive_question, created = DescriptiveQuestion.objects.get_or_create(question=instance)
            for attr, value in descriptive_data.items():
                setattr(descriptive_question, attr, value)
            descriptive_question.save()
        
        elif instance.question_type == 'coding' and coding_data is not None:
            coding_question, created = CodingQuestion.objects.get_or_create(question=instance)
            for attr, value in coding_data.items():
                setattr(coding_question, attr, value)
            coding_question.save()
        
        return instance
    
    def to_representation(self, instance):
        """Include type-specific details in representation."""
        data = super().to_representation(instance)
        
        # Add type-specific details
        if instance.question_type == 'mcq':
            try:
                mcq_details = instance.mcq_details
                data['mcq_details'] = MCQQuestionDetailSerializer(mcq_details).data
            except MCQQuestion.DoesNotExist:
                data['mcq_details'] = None
        
        elif instance.question_type == 'descriptive':
            try:
                descriptive_details = instance.descriptive_details
                data['descriptive_details'] = DescriptiveQuestionDetailSerializer(descriptive_details).data
            except DescriptiveQuestion.DoesNotExist:
                data['descriptive_details'] = None
        
        elif instance.question_type == 'coding':
            try:
                coding_details = instance.coding_details
                data['coding_details'] = CodingQuestionDetailSerializer(coding_details).data
            except CodingQuestion.DoesNotExist:
                data['coding_details'] = None
        
        return data


class QuestionListSerializer(serializers.ModelSerializer):
    """Simplified serializer for question lists."""
    
    class Meta:
        model = Question
        fields = [
            'id', 'question_type', 'title', 'points',
            'difficulty', 'order', 'is_active'
        ]


class ExamSerializer(serializers.ModelSerializer):
    """Serializer for exams."""
    
    created_by_username = serializers.CharField(source='created_by.username', read_only=True)
    questions = QuestionListSerializer(many=True, read_only=True)
    questions_count = serializers.SerializerMethodField()
    is_active = serializers.ReadOnlyField()
    is_upcoming = serializers.ReadOnlyField()
    is_expired = serializers.ReadOnlyField()
    
    class Meta:
        model = Exam
        fields = [
            'id', 'title', 'description', 'created_by', 'created_by_username',
            'duration_minutes', 'start_time', 'end_time', 'status',
            'is_proctored', 'require_webcam', 'require_microphone',
            'randomize_questions', 'randomize_options', 'questions_per_session',
            'total_marks', 'passing_marks', 'allowed_countries',
            'require_identity_verification', 'created_at', 'updated_at',
            'questions', 'questions_count', 'is_active', 'is_upcoming', 'is_expired'
        ]
        extra_kwargs = {
            'created_by': {'read_only': True},
            'total_marks': {'read_only': True}
        }
    
    def get_questions_count(self, obj):
        """Get total number of questions."""
        return obj.questions.filter(is_active=True).count()
    
    def validate(self, data):
        """Validate exam data."""
        start_time = data.get('start_time')
        end_time = data.get('end_time')
        
        if start_time and end_time:
            if start_time >= end_time:
                raise serializers.ValidationError(
                    "Start time must be before end time"
                )
            
            # Only validate future dates for new exams or when changing to scheduled
            if (not self.instance or data.get('status') == 'scheduled'):
                if end_time <= timezone.now():
                    raise serializers.ValidationError(
                        "Cannot schedule exam in the past"
                    )
        
        return data
    
    def create(self, validated_data):
        """Create exam with current user as creator."""
        validated_data['created_by'] = self.context['request'].user
        return super().create(validated_data)


class ExamListSerializer(serializers.ModelSerializer):
    """Simplified serializer for exam lists."""
    
    created_by_username = serializers.CharField(source='created_by.username', read_only=True)
    questions_count = serializers.SerializerMethodField()
    
    class Meta:
        model = Exam
        fields = [
            'id', 'title', 'created_by_username', 'duration_minutes',
            'start_time', 'end_time', 'status', 'total_marks',
            'questions_count', 'is_proctored'
        ]
    
    def get_questions_count(self, obj):
        """Get total number of questions."""
        return obj.questions.filter(is_active=True).count()


class BulkQuestionSerializer(serializers.Serializer):
    """Serializer for bulk question operations."""
    
    questions = QuestionSerializer(many=True)
    
    def create(self, validated_data):
        """Create multiple questions."""
        questions_data = validated_data['questions']
        exam = self.context['exam']
        
        questions = []
        for question_data in questions_data:
            question_data['exam'] = exam
            serializer = QuestionSerializer(data=question_data)
            if serializer.is_valid(raise_exception=True):
                questions.append(serializer.save())
        
        return {'questions': questions}


class ExamScheduleSerializer(serializers.ModelSerializer):
    """Serializer for exam scheduling operations."""
    
    class Meta:
        model = Exam
        fields = ['start_time', 'end_time', 'status']
    
    def validate(self, data):
        """Validate scheduling data."""
        start_time = data.get('start_time', self.instance.start_time if self.instance else None)
        end_time = data.get('end_time', self.instance.end_time if self.instance else None)
        
        if start_time and end_time:
            if start_time >= end_time:
                raise serializers.ValidationError(
                    "Start time must be before end time"
                )
            
            if data.get('status') == 'scheduled' and end_time <= timezone.now():
                raise serializers.ValidationError(
                    "Cannot schedule exam in the past"
                )
        
        return data

# Import the new models
from .models import ExamSession, Answer


class AnswerSerializer(serializers.ModelSerializer):
    """Serializer for answers."""
    
    question_title = serializers.CharField(source='question.title', read_only=True)
    question_type = serializers.CharField(source='question.question_type', read_only=True)
    
    class Meta:
        model = Answer
        fields = [
            'id', 'question', 'question_title', 'question_type',
            'answer_text', 'selected_options', 'code_answer', 'programming_language',
            'is_flagged', 'time_spent_seconds', 'submitted_at', 'updated_at'
        ]
        extra_kwargs = {
            'session': {'write_only': True}
        }
    
    def validate(self, data):
        """Validate answer based on question type."""
        question = data.get('question')
        if not question:
            return data
        
        question_type = question.question_type
        
        if question_type == 'mcq':
            if not data.get('selected_options'):
                raise serializers.ValidationError(
                    "MCQ questions must have selected options"
                )
        elif question_type == 'descriptive':
            if not data.get('answer_text', '').strip():
                raise serializers.ValidationError(
                    "Descriptive questions must have text answer"
                )
        elif question_type == 'coding':
            if not data.get('code_answer', '').strip():
                raise serializers.ValidationError(
                    "Coding questions must have code answer"
                )
            if not data.get('programming_language'):
                raise serializers.ValidationError(
                    "Coding questions must specify programming language"
                )
        
        return data


class ExamSessionSerializer(serializers.ModelSerializer):
    """Serializer for exam sessions."""
    
    candidate_username = serializers.CharField(source='candidate.username', read_only=True)
    exam_title = serializers.CharField(source='exam.title', read_only=True)
    duration_minutes = serializers.ReadOnlyField()
    duration_seconds = serializers.ReadOnlyField()
    elapsed_seconds = serializers.ReadOnlyField()
    remaining_seconds = serializers.ReadOnlyField()
    is_time_up = serializers.ReadOnlyField()
    can_start = serializers.ReadOnlyField()
    can_resume = serializers.ReadOnlyField()
    can_submit = serializers.ReadOnlyField()
    answers = AnswerSerializer(many=True, read_only=True)
    
    class Meta:
        model = ExamSession
        fields = [
            'id', 'candidate', 'candidate_username', 'exam', 'exam_title',
            'status', 'start_time', 'end_time', 'time_remaining_seconds',
            'current_question_index', 'ip_address', 'location_data', 'user_agent',
            'identity_verified', 'location_verified', 'created_at', 'updated_at',
            'duration_minutes', 'duration_seconds', 'elapsed_seconds', 'remaining_seconds',
            'is_time_up', 'can_start', 'can_resume', 'can_submit', 'answers'
        ]
        extra_kwargs = {
            'candidate': {'read_only': True},
            'questions_order': {'read_only': True},
            'ip_address': {'read_only': True},
            'user_agent': {'read_only': True}
        }


class ExamSessionListSerializer(serializers.ModelSerializer):
    """Simplified serializer for exam session lists."""
    
    candidate_username = serializers.CharField(source='candidate.username', read_only=True)
    exam_title = serializers.CharField(source='exam.title', read_only=True)
    remaining_seconds = serializers.ReadOnlyField()
    
    class Meta:
        model = ExamSession
        fields = [
            'id', 'candidate_username', 'exam_title', 'status',
            'start_time', 'end_time', 'remaining_seconds', 'created_at'
        ]


class StartExamSerializer(serializers.Serializer):
    """Serializer for starting an exam session."""
    
    exam_id = serializers.IntegerField()
    location_data = serializers.JSONField(required=False, default=dict)
    
    def validate_exam_id(self, value):
        """Validate that exam exists and is available."""
        try:
            exam = Exam.objects.get(id=value)
        except Exam.DoesNotExist:
            raise serializers.ValidationError("Exam not found")
        
        if not exam.is_active:
            if exam.is_expired:
                raise serializers.ValidationError("Exam has expired")
            elif exam.is_upcoming:
                raise serializers.ValidationError("Exam has not started yet")
            else:
                raise serializers.ValidationError("Exam is not available")
        
        return value
    
    def create(self, validated_data):
        """Create or get existing exam session."""
        exam_id = validated_data['exam_id']
        location_data = validated_data.get('location_data', {})
        request = self.context['request']
        
        exam = Exam.objects.get(id=exam_id)
        candidate = request.user
        
        # Get client IP and user agent
        ip_address = self.get_client_ip(request)
        user_agent = request.META.get('HTTP_USER_AGENT', '')
        
        # Get or create session
        session, created = ExamSession.objects.get_or_create(
            candidate=candidate,
            exam=exam,
            defaults={
                'ip_address': ip_address,
                'user_agent': user_agent,
                'location_data': location_data
            }
        )
        
        # Start session if it's new or can be started
        if created or session.can_start:
            session.start_session(ip_address, user_agent, location_data)
        
        return session
    
    def get_client_ip(self, request):
        """Get client IP address from request."""
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR')
        return ip


class SubmitAnswerSerializer(serializers.Serializer):
    """Serializer for submitting answers."""
    
    question_id = serializers.IntegerField()
    answer_text = serializers.CharField(required=False, allow_blank=True)
    selected_options = serializers.ListField(
        child=serializers.IntegerField(),
        required=False,
        default=list
    )
    code_answer = serializers.CharField(required=False, allow_blank=True)
    programming_language = serializers.CharField(required=False, allow_blank=True)
    time_spent_seconds = serializers.IntegerField(default=0)
    
    def validate_question_id(self, value):
        """Validate that question exists."""
        try:
            Question.objects.get(id=value)
        except Question.DoesNotExist:
            raise serializers.ValidationError("Question not found")
        return value
    
    def create(self, validated_data):
        """Create or update answer."""
        session = self.context['session']
        question_id = validated_data['question_id']
        
        try:
            question = Question.objects.get(id=question_id)
        except Question.DoesNotExist:
            raise serializers.ValidationError("Question not found")
        
        # Validate that question belongs to the exam
        if question.exam != session.exam:
            raise serializers.ValidationError("Question does not belong to this exam")
        
        # Create or update answer
        answer, created = Answer.objects.update_or_create(
            session=session,
            question=question,
            defaults={
                'answer_text': validated_data.get('answer_text', ''),
                'selected_options': validated_data.get('selected_options', []),
                'code_answer': validated_data.get('code_answer', ''),
                'programming_language': validated_data.get('programming_language', ''),
                'time_spent_seconds': validated_data.get('time_spent_seconds', 0)
            }
        )
        
        return answer