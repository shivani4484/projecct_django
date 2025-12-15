"""
Unit tests for exam engine functionality.
"""

from django.test import TestCase
from django.contrib.auth import get_user_model
from django.utils import timezone
from django.core.exceptions import ValidationError
from rest_framework.test import APITestCase
from rest_framework import status
from datetime import timedelta
import json

from .models import (
    Exam, Question, MCQQuestion, MCQOption,
    DescriptiveQuestion, CodingQuestion, ExamSession, Answer
)

User = get_user_model()


class ExamModelTest(TestCase):
    """Test cases for Exam model."""
    
    def setUp(self):
        """Set up test data."""
        self.examiner = User.objects.create_user(
            username='examiner1',
            email='examiner@test.com',
            password='testpass123',
            role='examiner',
            is_verified=True
        )
        
        self.exam_data = {
            'title': 'Test Exam',
            'description': 'A test exam',
            'created_by': self.examiner,
            'duration_minutes': 60,
            'start_time': timezone.now() + timedelta(hours=1),
            'end_time': timezone.now() + timedelta(hours=3),
        }
    
    def test_exam_creation(self):
        """Test exam creation with valid data."""
        exam = Exam.objects.create(**self.exam_data)
        self.assertEqual(exam.title, 'Test Exam')
        self.assertEqual(exam.created_by, self.examiner)
        self.assertEqual(exam.status, 'draft')
        self.assertTrue(exam.is_proctored)
        self.assertEqual(exam.total_marks, 0)
    
    def test_exam_validation_start_end_time(self):
        """Test exam validation for start/end time."""
        # Test invalid time range
        invalid_data = self.exam_data.copy()
        invalid_data['end_time'] = invalid_data['start_time'] - timedelta(hours=1)
        
        with self.assertRaises(ValidationError):
            exam = Exam(**invalid_data)
            exam.full_clean()
    
    def test_exam_properties(self):
        """Test exam properties."""
        # Test upcoming exam
        exam = Exam.objects.create(**self.exam_data)
        exam.status = 'scheduled'  # Set status to scheduled for upcoming check
        exam.save()
        self.assertTrue(exam.is_upcoming)
        self.assertFalse(exam.is_active)
        self.assertFalse(exam.is_expired)
        
        # Test active exam
        exam.start_time = timezone.now() - timedelta(minutes=30)
        exam.end_time = timezone.now() + timedelta(minutes=30)
        exam.status = 'active'
        exam.save()
        self.assertTrue(exam.is_active)
        self.assertFalse(exam.is_upcoming)
        self.assertFalse(exam.is_expired)
        
        # Test expired exam
        exam.end_time = timezone.now() - timedelta(minutes=30)
        exam.save()
        self.assertFalse(exam.is_active)
        self.assertTrue(exam.is_expired)
    
    def test_get_questions_for_session(self):
        """Test question retrieval for session."""
        exam = Exam.objects.create(**self.exam_data)
        
        # Create test questions
        q1 = Question.objects.create(
            exam=exam, question_type='mcq', title='Q1',
            content='Question 1', points=5, order=1
        )
        q2 = Question.objects.create(
            exam=exam, question_type='descriptive', title='Q2',
            content='Question 2', points=10, order=2
        )
        
        questions = exam.get_questions_for_session(randomize=False)
        self.assertEqual(len(questions), 2)
        self.assertEqual(questions[0], q1)
        self.assertEqual(questions[1], q2)


class QuestionModelTest(TestCase):
    """Test cases for Question model."""
    
    def setUp(self):
        """Set up test data."""
        self.examiner = User.objects.create_user(
            username='examiner1',
            email='examiner@test.com',
            password='testpass123',
            role='examiner'
        )
        
        self.exam = Exam.objects.create(
            title='Test Exam',
            created_by=self.examiner,
            duration_minutes=60,
            start_time=timezone.now() + timedelta(hours=1),
            end_time=timezone.now() + timedelta(hours=3),
        )
    
    def test_question_creation(self):
        """Test question creation."""
        question = Question.objects.create(
            exam=self.exam,
            question_type='mcq',
            title='Test Question',
            content='What is 2+2?',
            points=5
        )
        
        self.assertEqual(question.exam, self.exam)
        self.assertEqual(question.question_type, 'mcq')
        self.assertEqual(question.order, 1)  # Auto-assigned
        self.assertTrue(question.is_active)
    
    def test_question_order_assignment(self):
        """Test automatic order assignment."""
        q1 = Question.objects.create(
            exam=self.exam, question_type='mcq', title='Q1',
            content='Question 1', points=5
        )
        q2 = Question.objects.create(
            exam=self.exam, question_type='mcq', title='Q2',
            content='Question 2', points=5
        )
        
        self.assertEqual(q1.order, 1)
        self.assertEqual(q2.order, 2)


class MCQQuestionTest(TestCase):
    """Test cases for MCQ Question."""
    
    def setUp(self):
        """Set up test data."""
        self.examiner = User.objects.create_user(
            username='examiner1',
            email='examiner@test.com',
            password='testpass123',
            role='examiner'
        )
        
        self.exam = Exam.objects.create(
            title='Test Exam',
            created_by=self.examiner,
            duration_minutes=60,
            start_time=timezone.now() + timedelta(hours=1),
            end_time=timezone.now() + timedelta(hours=3),
        )
        
        self.question = Question.objects.create(
            exam=self.exam,
            question_type='mcq',
            title='MCQ Test',
            content='What is 2+2?',
            points=5
        )
    
    def test_mcq_question_creation(self):
        """Test MCQ question details creation."""
        mcq = MCQQuestion.objects.create(
            question=self.question,
            allow_multiple_answers=False,
            randomize_options=True
        )
        
        self.assertEqual(mcq.question, self.question)
        self.assertFalse(mcq.allow_multiple_answers)
        self.assertTrue(mcq.randomize_options)
    
    def test_mcq_options_creation(self):
        """Test MCQ options creation."""
        mcq = MCQQuestion.objects.create(question=self.question)
        
        option1 = MCQOption.objects.create(
            mcq_question=mcq,
            content='3',
            is_correct=False
        )
        option2 = MCQOption.objects.create(
            mcq_question=mcq,
            content='4',
            is_correct=True
        )
        
        self.assertEqual(option1.order, 1)
        self.assertEqual(option2.order, 2)
        self.assertFalse(option1.is_correct)
        self.assertTrue(option2.is_correct)


class ExamSessionModelTest(TestCase):
    """Test cases for ExamSession model."""
    
    def setUp(self):
        """Set up test data."""
        self.candidate = User.objects.create_user(
            username='candidate1',
            email='candidate@test.com',
            password='testpass123',
            role='candidate',
            is_verified=True
        )
        
        self.examiner = User.objects.create_user(
            username='examiner1',
            email='examiner@test.com',
            password='testpass123',
            role='examiner'
        )
        
        self.exam = Exam.objects.create(
            title='Test Exam',
            created_by=self.examiner,
            duration_minutes=60,
            start_time=timezone.now() - timedelta(minutes=30),
            end_time=timezone.now() + timedelta(hours=2),
            status='active'
        )
    
    def test_exam_session_creation(self):
        """Test exam session creation."""
        session = ExamSession.objects.create(
            candidate=self.candidate,
            exam=self.exam,
            ip_address='127.0.0.1',
            questions_order=[],
            location_data={}
        )
        
        self.assertEqual(session.candidate, self.candidate)
        self.assertEqual(session.exam, self.exam)
        self.assertEqual(session.status, 'not_started')
        self.assertIsNone(session.start_time)
    
    def test_session_properties(self):
        """Test session properties."""
        session = ExamSession.objects.create(
            candidate=self.candidate,
            exam=self.exam,
            ip_address='127.0.0.1',
            questions_order=[],
            location_data={}
        )
        
        self.assertEqual(session.duration_minutes, 60)
        self.assertEqual(session.duration_seconds, 3600)
        self.assertTrue(session.can_start)
        self.assertFalse(session.can_resume)
        self.assertFalse(session.can_submit)
    
    def test_start_session(self):
        """Test starting an exam session."""
        session = ExamSession.objects.create(
            candidate=self.candidate,
            exam=self.exam,
            ip_address='127.0.0.1',
            questions_order=[],
            location_data={}
        )
        
        # Create questions for the exam
        Question.objects.create(
            exam=self.exam, question_type='mcq', title='Q1',
            content='Question 1', points=5, order=1
        )
        Question.objects.create(
            exam=self.exam, question_type='mcq', title='Q2',
            content='Question 2', points=5, order=2
        )
        
        session.start_session('127.0.0.1', 'test-agent')
        
        self.assertEqual(session.status, 'in_progress')
        self.assertIsNotNone(session.start_time)
        self.assertEqual(len(session.questions_order), 2)
    
    def test_pause_resume_session(self):
        """Test pausing and resuming session."""
        session = ExamSession.objects.create(
            candidate=self.candidate,
            exam=self.exam,
            ip_address='127.0.0.1',
            questions_order=[],
            location_data={}
        )
        
        session.start_session('127.0.0.1')
        session.pause_session()
        
        self.assertEqual(session.status, 'paused')
        self.assertIsNotNone(session.time_remaining_seconds)
        
        session.resume_session()
        self.assertEqual(session.status, 'in_progress')
    
    def test_submit_session(self):
        """Test submitting session."""
        session = ExamSession.objects.create(
            candidate=self.candidate,
            exam=self.exam,
            ip_address='127.0.0.1',
            questions_order=[],
            location_data={}
        )
        
        session.start_session('127.0.0.1')
        session.submit_session()
        
        self.assertEqual(session.status, 'submitted')
        self.assertIsNotNone(session.end_time)
    
    def test_get_questions(self):
        """Test getting questions for session."""
        session = ExamSession.objects.create(
            candidate=self.candidate,
            exam=self.exam,
            ip_address='127.0.0.1',
            questions_order=[],
            location_data={}
        )
        
        q1 = Question.objects.create(
            exam=self.exam, question_type='mcq', title='Q1',
            content='Question 1', points=5, order=1
        )
        q2 = Question.objects.create(
            exam=self.exam, question_type='mcq', title='Q2',
            content='Question 2', points=5, order=2
        )
        
        session.questions_order = [q1.id, q2.id]
        session.save()
        
        questions = session.get_questions()
        self.assertEqual(len(questions), 2)
        self.assertEqual(questions[0], q1)
        self.assertEqual(questions[1], q2)
    
    def test_question_navigation(self):
        """Test question navigation."""
        session = ExamSession.objects.create(
            candidate=self.candidate,
            exam=self.exam,
            ip_address='127.0.0.1',
            questions_order=[],
            location_data={}
        )
        
        q1 = Question.objects.create(
            exam=self.exam, question_type='mcq', title='Q1',
            content='Question 1', points=5, order=1
        )
        q2 = Question.objects.create(
            exam=self.exam, question_type='mcq', title='Q2',
            content='Question 2', points=5, order=2
        )
        
        session.questions_order = [q1.id, q2.id]
        session.save()
        
        # Test current question
        current = session.get_current_question()
        self.assertEqual(current, q1)
        
        # Test move to next
        moved = session.move_to_next_question()
        self.assertTrue(moved)
        self.assertEqual(session.current_question_index, 1)
        
        current = session.get_current_question()
        self.assertEqual(current, q2)
        
        # Test move to previous
        moved = session.move_to_previous_question()
        self.assertTrue(moved)
        self.assertEqual(session.current_question_index, 0)


class AnswerModelTest(TestCase):
    """Test cases for Answer model."""
    
    def setUp(self):
        """Set up test data."""
        self.candidate = User.objects.create_user(
            username='candidate1',
            email='candidate@test.com',
            password='testpass123',
            role='candidate'
        )
        
        self.examiner = User.objects.create_user(
            username='examiner1',
            email='examiner@test.com',
            password='testpass123',
            role='examiner'
        )
        
        self.exam = Exam.objects.create(
            title='Test Exam',
            created_by=self.examiner,
            duration_minutes=60,
            start_time=timezone.now() - timedelta(minutes=30),
            end_time=timezone.now() + timedelta(hours=2),
            status='active'
        )
        
        self.session = ExamSession.objects.create(
            candidate=self.candidate,
            exam=self.exam,
            ip_address='127.0.0.1',
            questions_order=[],
            location_data={}
        )
        
        self.mcq_question = Question.objects.create(
            exam=self.exam,
            question_type='mcq',
            title='MCQ Question',
            content='What is 2+2?',
            points=5
        )
        
        self.descriptive_question = Question.objects.create(
            exam=self.exam,
            question_type='descriptive',
            title='Descriptive Question',
            content='Explain photosynthesis',
            points=10
        )
        
        self.coding_question = Question.objects.create(
            exam=self.exam,
            question_type='coding',
            title='Coding Question',
            content='Write a function to reverse a string',
            points=15
        )
    
    def test_mcq_answer_creation(self):
        """Test MCQ answer creation."""
        answer = Answer.objects.create(
            session=self.session,
            question=self.mcq_question,
            selected_options=[1, 2],
            time_spent_seconds=30
        )
        
        self.assertEqual(answer.session, self.session)
        self.assertEqual(answer.question, self.mcq_question)
        self.assertEqual(answer.selected_options, [1, 2])
        self.assertEqual(answer.time_spent_seconds, 30)
    
    def test_descriptive_answer_creation(self):
        """Test descriptive answer creation."""
        answer = Answer.objects.create(
            session=self.session,
            question=self.descriptive_question,
            answer_text='Photosynthesis is the process...',
            time_spent_seconds=300
        )
        
        self.assertEqual(answer.answer_text, 'Photosynthesis is the process...')
        self.assertEqual(answer.time_spent_seconds, 300)
    
    def test_coding_answer_creation(self):
        """Test coding answer creation."""
        answer = Answer.objects.create(
            session=self.session,
            question=self.coding_question,
            code_answer='def reverse_string(s): return s[::-1]',
            programming_language='python',
            time_spent_seconds=600
        )
        
        self.assertEqual(answer.code_answer, 'def reverse_string(s): return s[::-1]')
        self.assertEqual(answer.programming_language, 'python')
        self.assertEqual(answer.time_spent_seconds, 600)


class ExamAPITest(APITestCase):
    """Test cases for Exam API endpoints."""
    
    def setUp(self):
        """Set up test data."""
        self.admin = User.objects.create_user(
            username='admin',
            email='admin@test.com',
            password='testpass123',
            role='admin',
            is_verified=True
        )
        
        self.examiner = User.objects.create_user(
            username='examiner',
            email='examiner@test.com',
            password='testpass123',
            role='examiner',
            is_verified=True
        )
        
        self.candidate = User.objects.create_user(
            username='candidate',
            email='candidate@test.com',
            password='testpass123',
            role='candidate',
            is_verified=True
        )
    
    def test_exam_creation_by_examiner(self):
        """Test exam creation by examiner."""
        self.client.force_authenticate(user=self.examiner)
        
        data = {
            'title': 'API Test Exam',
            'description': 'Test exam via API',
            'duration_minutes': 90,
            'start_time': (timezone.now() + timedelta(hours=1)).isoformat(),
            'end_time': (timezone.now() + timedelta(hours=3)).isoformat(),
        }
        
        response = self.client.post('/api/v1/exams/exams/', data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['title'], 'API Test Exam')
        self.assertEqual(response.data['created_by'], self.examiner.id)
    
    def test_exam_list_filtering(self):
        """Test exam list filtering by user role."""
        # Create exam by examiner
        exam = Exam.objects.create(
            title='Test Exam',
            created_by=self.examiner,
            duration_minutes=60,
            start_time=timezone.now() + timedelta(hours=1),
            end_time=timezone.now() + timedelta(hours=3),
        )
        
        # Test examiner can see their exams
        self.client.force_authenticate(user=self.examiner)
        response = self.client.get('/api/v1/exams/exams/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 1)
        
        # Test admin can see all exams
        self.client.force_authenticate(user=self.admin)
        response = self.client.get('/api/v1/exams/exams/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 1)
    
    def test_exam_scheduling(self):
        """Test exam scheduling endpoint."""
        exam = Exam.objects.create(
            title='Test Exam',
            created_by=self.examiner,
            duration_minutes=60,
            start_time=timezone.now() + timedelta(hours=1),
            end_time=timezone.now() + timedelta(hours=3),
        )
        
        self.client.force_authenticate(user=self.examiner)
        
        data = {
            'start_time': (timezone.now() + timedelta(hours=2)).isoformat(),
            'end_time': (timezone.now() + timedelta(hours=4)).isoformat(),
        }
        
        response = self.client.patch(f'/api/v1/exams/exams/{exam.id}/schedule/', data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'scheduled')


class ExamSessionAPITest(APITestCase):
    """Test cases for ExamSession API endpoints."""
    
    def setUp(self):
        """Set up test data."""
        self.candidate = User.objects.create_user(
            username='candidate',
            email='candidate@test.com',
            password='testpass123',
            role='candidate',
            is_verified=True
        )
        
        self.examiner = User.objects.create_user(
            username='examiner',
            email='examiner@test.com',
            password='testpass123',
            role='examiner',
            is_verified=True
        )
        
        self.exam = Exam.objects.create(
            title='Test Exam',
            created_by=self.examiner,
            duration_minutes=60,
            start_time=timezone.now() - timedelta(minutes=30),
            end_time=timezone.now() + timedelta(hours=2),
            status='active'
        )
        
        # Create questions
        self.question = Question.objects.create(
            exam=self.exam,
            question_type='mcq',
            title='Test Question',
            content='What is 2+2?',
            points=5
        )
    
    def test_start_exam_session(self):
        """Test starting an exam session."""
        self.client.force_authenticate(user=self.candidate)
        
        data = {
            'exam_id': self.exam.id,
            'location_data': {'country': 'US', 'city': 'New York'}
        }
        
        response = self.client.post('/api/v1/exams/sessions/start_exam/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['exam'], self.exam.id)
        self.assertEqual(response.data['status'], 'in_progress')
    
    def test_submit_answer(self):
        """Test submitting an answer."""
        session = ExamSession.objects.create(
            candidate=self.candidate,
            exam=self.exam,
            ip_address='127.0.0.1',
            status='in_progress',
            start_time=timezone.now(),
            questions_order=[],
            location_data={}
        )
        
        self.client.force_authenticate(user=self.candidate)
        
        data = {
            'question_id': self.question.id,
            'selected_options': [1],
            'time_spent_seconds': 30
        }
        
        response = self.client.post(f'/api/v1/exams/sessions/{session.id}/submit_answer/', data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['question'], self.question.id)
    
    def test_session_timer_functionality(self):
        """Test session timer functionality."""
        session = ExamSession.objects.create(
            candidate=self.candidate,
            exam=self.exam,
            ip_address='127.0.0.1',
            status='in_progress',
            start_time=timezone.now() - timedelta(minutes=30),
            questions_order=[],
            location_data={}
        )
        
        self.client.force_authenticate(user=self.candidate)
        
        response = self.client.get(f'/api/v1/exams/sessions/{session.id}/time_remaining/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('remaining_seconds', response.data)
        self.assertIn('elapsed_seconds', response.data)
        # Check that elapsed time is approximately 30 minutes (allowing for small variations)
        self.assertGreaterEqual(response.data['elapsed_seconds'], 1790)  # At least 29.8 minutes
        self.assertLessEqual(response.data['elapsed_seconds'], 1810)     # At most 30.2 minutes
