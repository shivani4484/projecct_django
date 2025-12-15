"""
Views for exam management APIs.
"""

from rest_framework import viewsets, status, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.db import transaction
from django.core.exceptions import ValidationError
from users.permissions import IsAdminOrExaminer, IsAdminUser
from .models import (
    Exam, Question, MCQQuestion, MCQOption, 
    DescriptiveQuestion, CodingQuestion
)
from .serializers import (
    ExamSerializer, ExamListSerializer, ExamScheduleSerializer,
    QuestionSerializer, QuestionListSerializer, BulkQuestionSerializer
)


class ExamViewSet(viewsets.ModelViewSet):
    """
    ViewSet for exam CRUD operations.
    """
    
    queryset = Exam.objects.all()
    permission_classes = [permissions.IsAuthenticated]
    
    def get_serializer_class(self):
        """Return appropriate serializer based on action."""
        if self.action == 'list':
            return ExamListSerializer
        elif self.action == 'schedule':
            return ExamScheduleSerializer
        return ExamSerializer
    
    def get_permissions(self):
        """Set permissions based on action."""
        if self.action in ['create', 'update', 'partial_update', 'destroy', 'schedule']:
            permission_classes = [IsAdminOrExaminer]
        elif self.action in ['activate', 'deactivate']:
            permission_classes = [IsAdminUser]
        else:
            permission_classes = [permissions.IsAuthenticated]
        
        return [permission() for permission in permission_classes]
    
    def get_queryset(self):
        """Filter queryset based on user role."""
        user = self.request.user
        
        if user.is_admin:
            return Exam.objects.all()
        elif user.is_examiner:
            return Exam.objects.filter(created_by=user)
        else:
            # Candidates can only see active/scheduled exams
            return Exam.objects.filter(
                status__in=['scheduled', 'active'],
                start_time__lte=timezone.now(),
                end_time__gte=timezone.now()
            )
    
    def perform_create(self, serializer):
        """Set created_by to current user."""
        serializer.save(created_by=self.request.user)
    
    @action(detail=True, methods=['patch'])
    def schedule(self, request, pk=None):
        """Schedule an exam with timezone support."""
        exam = self.get_object()
        
        # Only allow scheduling of draft exams
        if exam.status not in ['draft', 'scheduled']:
            return Response(
                {'error': 'Only draft or scheduled exams can be rescheduled'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        serializer = self.get_serializer(exam, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save(status='scheduled')
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['post'])
    def activate(self, request, pk=None):
        """Activate an exam (admin only)."""
        exam = self.get_object()
        
        if exam.status != 'scheduled':
            return Response(
                {'error': 'Only scheduled exams can be activated'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        if exam.questions.filter(is_active=True).count() == 0:
            return Response(
                {'error': 'Cannot activate exam without questions'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        exam.status = 'active'
        exam.save()
        
        serializer = self.get_serializer(exam)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    def deactivate(self, request, pk=None):
        """Deactivate an exam (admin only)."""
        exam = self.get_object()
        
        if exam.status not in ['active', 'scheduled']:
            return Response(
                {'error': 'Only active or scheduled exams can be deactivated'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        exam.status = 'cancelled'
        exam.save()
        
        serializer = self.get_serializer(exam)
        return Response(serializer.data)
    
    @action(detail=True, methods=['get'])
    def questions(self, request, pk=None):
        """Get questions for an exam."""
        exam = self.get_object()
        questions = exam.questions.filter(is_active=True).order_by('order')
        
        # For candidates, randomize if configured
        if request.user.is_candidate and exam.randomize_questions:
            questions = exam.get_questions_for_session(randomize=True)
        
        serializer = QuestionSerializer(questions, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    def bulk_questions(self, request, pk=None):
        """Bulk create questions for an exam."""
        exam = self.get_object()
        
        serializer = BulkQuestionSerializer(
            data=request.data,
            context={'exam': exam, 'request': request}
        )
        
        if serializer.is_valid():
            with transaction.atomic():
                result = serializer.save()
                return Response(
                    {'message': f'Created {len(result["questions"])} questions'},
                    status=status.HTTP_201_CREATED
                )
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['post'])
    def reorder_questions(self, request, pk=None):
        """Reorder questions in an exam."""
        exam = self.get_object()
        question_orders = request.data.get('question_orders', [])
        
        if not question_orders:
            return Response(
                {'error': 'question_orders is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        with transaction.atomic():
            for item in question_orders:
                question_id = item.get('question_id')
                new_order = item.get('order')
                
                if question_id and new_order is not None:
                    Question.objects.filter(
                        id=question_id,
                        exam=exam
                    ).update(order=new_order)
        
        return Response({'message': 'Questions reordered successfully'})


class QuestionViewSet(viewsets.ModelViewSet):
    """
    ViewSet for question CRUD operations.
    """
    
    serializer_class = QuestionSerializer
    permission_classes = [IsAdminOrExaminer]
    
    def get_serializer_class(self):
        """Return appropriate serializer based on action."""
        if self.action == 'list':
            return QuestionListSerializer
        return QuestionSerializer
    
    def get_queryset(self):
        """Filter questions by exam and user permissions."""
        exam_id = self.kwargs.get('exam_pk')
        user = self.request.user
        
        queryset = Question.objects.filter(exam_id=exam_id)
        
        # Filter by user permissions
        if user.is_examiner and not user.is_admin:
            queryset = queryset.filter(exam__created_by=user)
        
        return queryset.order_by('order')
    
    def perform_create(self, serializer):
        """Set exam from URL parameter."""
        exam_id = self.kwargs.get('exam_pk')
        exam = get_object_or_404(Exam, id=exam_id)
        
        # Check permissions
        if self.request.user.is_examiner and exam.created_by != self.request.user:
            raise permissions.PermissionDenied("You can only add questions to your own exams")
        
        serializer.save(exam=exam)
    
    def perform_update(self, serializer):
        """Check permissions before update."""
        instance = self.get_object()
        
        if self.request.user.is_examiner and instance.exam.created_by != self.request.user:
            raise permissions.PermissionDenied("You can only modify questions in your own exams")
        
        serializer.save()
    
    def perform_destroy(self, instance):
        """Check permissions before delete."""
        if self.request.user.is_examiner and instance.exam.created_by != self.request.user:
            raise permissions.PermissionDenied("You can only delete questions from your own exams")
        
        instance.delete()
    
    @action(detail=True, methods=['post'])
    def duplicate(self, request, exam_pk=None, pk=None):
        """Duplicate a question."""
        original_question = self.get_object()
        
        # Create a copy
        new_question_data = {
            'exam': original_question.exam,
            'question_type': original_question.question_type,
            'title': f"{original_question.title} (Copy)",
            'content': original_question.content,
            'points': original_question.points,
            'difficulty': original_question.difficulty,
        }
        
        with transaction.atomic():
            new_question = Question.objects.create(**new_question_data)
            
            # Copy type-specific details
            if original_question.question_type == 'mcq':
                try:
                    mcq_details = original_question.mcq_details
                    new_mcq = MCQQuestion.objects.create(
                        question=new_question,
                        allow_multiple_answers=mcq_details.allow_multiple_answers,
                        randomize_options=mcq_details.randomize_options
                    )
                    
                    # Copy options
                    for option in mcq_details.options.all():
                        MCQOption.objects.create(
                            mcq_question=new_mcq,
                            content=option.content,
                            is_correct=option.is_correct,
                            order=option.order
                        )
                except:
                    pass
            
            elif original_question.question_type == 'descriptive':
                try:
                    desc_details = original_question.descriptive_details
                    DescriptiveQuestion.objects.create(
                        question=new_question,
                        word_limit=desc_details.word_limit,
                        sample_answer=desc_details.sample_answer,
                        grading_rubric=desc_details.grading_rubric
                    )
                except:
                    pass
            
            elif original_question.question_type == 'coding':
                try:
                    coding_details = original_question.coding_details
                    CodingQuestion.objects.create(
                        question=new_question,
                        allowed_languages=coding_details.allowed_languages,
                        starter_code=coding_details.starter_code,
                        solution_code=coding_details.solution_code,
                        test_cases=coding_details.test_cases,
                        time_limit_seconds=coding_details.time_limit_seconds,
                        memory_limit_mb=coding_details.memory_limit_mb
                    )
                except:
                    pass
        
        serializer = self.get_serializer(new_question)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


from .models import ExamSession, Answer
from .serializers import (
    ExamSessionSerializer, ExamSessionListSerializer, StartExamSerializer,
    SubmitAnswerSerializer, AnswerSerializer
)
from users.permissions import CanTakeExams
from celery import shared_task
from django.utils import timezone


class ExamSessionViewSet(viewsets.ModelViewSet):
    """
    ViewSet for exam session management.
    """
    
    serializer_class = ExamSessionSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_serializer_class(self):
        """Return appropriate serializer based on action."""
        if self.action == 'list':
            return ExamSessionListSerializer
        elif self.action == 'start_exam':
            return StartExamSerializer
        elif self.action == 'submit_answer':
            return SubmitAnswerSerializer
        return ExamSessionSerializer
    
    def get_permissions(self):
        """Set permissions based on action."""
        if self.action in ['start_exam', 'submit_answer', 'submit_exam']:
            permission_classes = [CanTakeExams]
        elif self.action in ['list', 'retrieve', 'time_remaining', 'questions', 'current_question', 'next_question', 'previous_question']:
            if self.request.user.is_candidate:
                permission_classes = [CanTakeExams]
            else:
                permission_classes = [IsAdminOrExaminer]
        else:
            permission_classes = [IsAdminOrExaminer]
        
        return [permission() for permission in permission_classes]
    
    def get_queryset(self):
        """Filter queryset based on user role."""
        user = self.request.user
        
        if user.is_admin:
            return ExamSession.objects.all()
        elif user.is_examiner:
            return ExamSession.objects.filter(exam__created_by=user)
        else:
            # Candidates can only see their own sessions
            return ExamSession.objects.filter(candidate=user)
    
    @action(detail=False, methods=['post'])
    def start_exam(self, request):
        """Start an exam session."""
        serializer = self.get_serializer(data=request.data)
        if serializer.is_valid():
            session = serializer.save()
            
            # Schedule auto-submit task
            self.schedule_auto_submit(session)
            
            response_serializer = ExamSessionSerializer(session)
            return Response(response_serializer.data, status=status.HTTP_201_CREATED)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['post'])
    def pause_exam(self, request, pk=None):
        """Pause an exam session."""
        session = self.get_object()
        
        if session.candidate != request.user:
            return Response(
                {'error': 'You can only pause your own exam sessions'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        try:
            session.pause_session()
            serializer = self.get_serializer(session)
            return Response(serializer.data)
        except ValidationError as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )
    
    @action(detail=True, methods=['post'])
    def resume_exam(self, request, pk=None):
        """Resume an exam session."""
        session = self.get_object()
        
        if session.candidate != request.user:
            return Response(
                {'error': 'You can only resume your own exam sessions'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        try:
            session.resume_session()
            
            # Reschedule auto-submit task
            self.schedule_auto_submit(session)
            
            serializer = self.get_serializer(session)
            return Response(serializer.data)
        except ValidationError as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )
    
    @action(detail=True, methods=['post'])
    def submit_exam(self, request, pk=None):
        """Submit an exam session."""
        session = self.get_object()
        
        if session.candidate != request.user:
            return Response(
                {'error': 'You can only submit your own exam sessions'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        try:
            session.submit_session()
            serializer = self.get_serializer(session)
            return Response(serializer.data)
        except ValidationError as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )
    
    @action(detail=True, methods=['post'])
    def submit_answer(self, request, pk=None):
        """Submit an answer for a question."""
        session = self.get_object()
        
        if session.candidate != request.user:
            return Response(
                {'error': 'You can only submit answers to your own exam sessions'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        if session.status not in ['in_progress']:
            return Response(
                {'error': 'Can only submit answers during active exam sessions'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        serializer = self.get_serializer(
            data=request.data,
            context={'session': session, 'request': request}
        )
        
        if serializer.is_valid():
            answer = serializer.save()
            response_serializer = AnswerSerializer(answer)
            return Response(response_serializer.data, status=status.HTTP_201_CREATED)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['get'])
    def questions(self, request, pk=None):
        """Get questions for the exam session."""
        session = self.get_object()
        
        if session.candidate != request.user and not request.user.is_admin:
            return Response(
                {'error': 'You can only view questions for your own exam sessions'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        questions = session.get_questions()
        
        # For candidates, apply randomization if configured
        if request.user.is_candidate and session.exam.randomize_options:
            # Randomize MCQ options for each question
            for question in questions:
                if question.question_type == 'mcq':
                    try:
                        mcq_details = question.mcq_details
                        if mcq_details.randomize_options:
                            # This would be handled in the frontend
                            pass
                    except:
                        pass
        
        serializer = QuestionSerializer(questions, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['get'])
    def current_question(self, request, pk=None):
        """Get the current question for the session."""
        session = self.get_object()
        
        if session.candidate != request.user:
            return Response(
                {'error': 'You can only view your own exam sessions'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        current_question = session.get_current_question()
        if current_question:
            serializer = QuestionSerializer(current_question)
            return Response(serializer.data)
        
        return Response({'error': 'No current question'}, status=status.HTTP_404_NOT_FOUND)
    
    @action(detail=True, methods=['post'])
    def next_question(self, request, pk=None):
        """Move to the next question."""
        session = self.get_object()
        
        if session.candidate != request.user:
            return Response(
                {'error': 'You can only navigate your own exam sessions'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        if session.move_to_next_question():
            current_question = session.get_current_question()
            if current_question:
                serializer = QuestionSerializer(current_question)
                return Response(serializer.data)
        
        return Response({'message': 'No more questions'}, status=status.HTTP_200_OK)
    
    @action(detail=True, methods=['post'])
    def previous_question(self, request, pk=None):
        """Move to the previous question."""
        session = self.get_object()
        
        if session.candidate != request.user:
            return Response(
                {'error': 'You can only navigate your own exam sessions'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        if session.move_to_previous_question():
            current_question = session.get_current_question()
            if current_question:
                serializer = QuestionSerializer(current_question)
                return Response(serializer.data)
        
        return Response({'message': 'Already at first question'}, status=status.HTTP_200_OK)
    
    @action(detail=True, methods=['get'])
    def time_remaining(self, request, pk=None):
        """Get remaining time for the session."""
        session = self.get_object()
        
        if session.candidate != request.user and not request.user.is_admin:
            return Response(
                {'error': 'You can only check time for your own exam sessions'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        return Response({
            'remaining_seconds': session.remaining_seconds,
            'is_time_up': session.is_time_up,
            'elapsed_seconds': session.elapsed_seconds,
            'duration_seconds': session.duration_seconds
        })
    
    def schedule_auto_submit(self, session):
        """Schedule auto-submit task for the session."""
        if session.remaining_seconds > 0:
            # Schedule task to auto-submit when time is up
            try:
                auto_submit_exam_session.apply_async(
                    args=[session.id],
                    countdown=session.remaining_seconds
                )
            except Exception:
                # In test environment or when Redis is not available,
                # skip task scheduling
                pass


@shared_task
def auto_submit_exam_session(session_id):
    """Celery task to auto-submit exam session when time is up."""
    try:
        session = ExamSession.objects.get(id=session_id)
        if session.status == 'in_progress' and session.is_time_up:
            session.submit_session(auto_submit=True)
    except ExamSession.DoesNotExist:
        pass