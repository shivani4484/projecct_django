"""
Unit tests for evaluation app.
"""

from django.test import TestCase
from django.contrib.auth import get_user_model
from django.utils import timezone
from decimal import Decimal
from unittest.mock import patch, MagicMock

from .models import (
    ExamResult, AnswerEvaluation, GradingQueue,
    ShortlistCriteria, EvaluationReport
)
from .services import AutoGradingService, EvaluationService, AnswerNormalizationService
from .queue_service import GradingQueueService
from .shortlisting_service import WeightedScoringEngine, ShortlistingEngine
from .report_service import ReportGenerationService

from exams.models import (
    Exam, Question, MCQQuestion, MCQOption, DescriptiveQuestion,
    CodingQuestion, ExamSession, Answer
)

User = get_user_model()


class EvaluationModelsTestCase(TestCase):
    """Test cases for evaluation models."""
    
    def setUp(self):
        """Set up test data."""
        self.admin_user = User.objects.create_user(
            username='admin',
            email='admin@test.com',
            password='testpass123',
            role='admin'
        )
        
        self.examiner_user = User.objects.create_user(
            username='examiner',
            email='examiner@test.com',
            password='testpass123',
            role='examiner'
        )
        
        self.candidate_user = User.objects.create_user(
            username='candidate',
            email='candidate@test.com',
            password='testpass123',
            role='candidate'
        )
        
        self.exam = Exam.objects.create(
            title='Test Exam',
            description='Test exam description',
            created_by=self.examiner_user,
            duration_minutes=60,
            start_time=timezone.now() - timezone.timedelta(hours=1),
            end_time=timezone.now() + timezone.timedelta(hours=2),
            status='active',
            total_marks=100
        )
        
        self.exam_session = ExamSession.objects.create(
            candidate=self.candidate_user,
            exam=self.exam,
            ip_address='127.0.0.1',
            status='submitted'
        )
    
    def test_exam_result_creation(self):
        """Test ExamResult model creation and methods."""
        exam_result = ExamResult.objects.create(
            exam_session=self.exam_session,
            total_score=Decimal('85.50'),
            max_score=Decimal('100.00'),
            mcq_score=Decimal('40.00'),
            descriptive_score=Decimal('30.50'),
            coding_score=Decimal('15.00')
        )
        
        # Test percentage calculation
        percentage = exam_result.calculate_percentage()
        self.assertEqual(percentage, Decimal('85.50'))
        
        # Test grade calculation
        grade = exam_result.calculate_grade()
        self.assertEqual(grade, 'A')
        
        # Test string representation
        self.assertIn('candidate', str(exam_result))
        self.assertIn('Test Exam', str(exam_result))
    
    def test_answer_evaluation_creation(self):
        """Test AnswerEvaluation model creation and methods."""
        # Create a question and answer
        question = Question.objects.create(
            exam=self.exam,
            question_type='mcq',
            title='Test Question',
            content='What is 2+2?',
            points=Decimal('10.00')
        )
        
        answer = Answer.objects.create(
            session=self.exam_session,
            question=question,
            selected_options=[1, 2]
        )
        
        evaluation = AnswerEvaluation.objects.create(
            answer=answer,
            points_awarded=Decimal('8.00'),
            max_points=Decimal('10.00')
        )
        
        # Test percentage calculation
        percentage = evaluation.calculate_percentage()
        self.assertEqual(percentage, 80.0)
        
        # Test auto-grading marking
        evaluation.mark_auto_graded(
            points_awarded=Decimal('9.00'),
            auto_grade_result={'test': 'result'}
        )
        
        self.assertEqual(evaluation.points_awarded, Decimal('9.00'))
        self.assertEqual(evaluation.evaluation_status, 'auto_graded')
        self.assertTrue(evaluation.auto_graded_at)
    
    def test_grading_queue_creation(self):
        """Test GradingQueue model creation and methods."""
        # Create answer evaluation
        question = Question.objects.create(
            exam=self.exam,
            question_type='descriptive',
            title='Test Question',
            content='Explain something',
            points=Decimal('20.00')
        )
        
        answer = Answer.objects.create(
            session=self.exam_session,
            question=question,
            answer_text='Test answer'
        )
        
        evaluation = AnswerEvaluation.objects.create(
            answer=answer,
            max_points=Decimal('20.00')
        )
        
        queue_item = GradingQueue.objects.create(
            answer_evaluation=evaluation,
            priority='high'
        )
        
        # Test assignment
        due_date = timezone.now() + timezone.timedelta(hours=24)
        queue_item.assign_to_grader(self.examiner_user, due_date)
        
        self.assertEqual(queue_item.assigned_to, self.examiner_user)
        self.assertEqual(queue_item.status, 'assigned')
        self.assertTrue(queue_item.assigned_at)
        
        # Test grading workflow
        queue_item.start_grading()
        self.assertEqual(queue_item.status, 'in_progress')
        
        queue_item.complete_grading(300)  # 5 minutes
        self.assertEqual(queue_item.status, 'completed')
        self.assertEqual(queue_item.actual_grading_time, 300)
    
    def test_shortlist_criteria_creation(self):
        """Test ShortlistCriteria model creation and methods."""
        criteria = ShortlistCriteria.objects.create(
            exam=self.exam,
            minimum_percentage=Decimal('70.00'),
            minimum_total_score=Decimal('70.00'),
            mcq_weight=Decimal('1.5'),
            descriptive_weight=Decimal('2.0'),
            coding_weight=Decimal('1.0'),
            max_shortlisted_candidates=10
        )
        
        # Test weighted score calculation
        weighted_score = criteria.calculate_weighted_score(
            Decimal('30.00'),  # MCQ
            Decimal('25.00'),  # Descriptive
            Decimal('20.00')   # Coding
        )
        
        expected = (30 * 1.5) + (25 * 2.0) + (20 * 1.0)
        self.assertEqual(weighted_score, Decimal(str(expected)))
        
        # Test criteria checking
        exam_result = ExamResult.objects.create(
            exam_session=self.exam_session,
            total_score=Decimal('75.00'),
            max_score=Decimal('100.00'),
            percentage=Decimal('75.00')
        )
        
        meets_criteria, reason = criteria.meets_criteria(exam_result)
        self.assertTrue(meets_criteria)


class AutoGradingServiceTestCase(TestCase):
    """Test cases for AutoGradingService."""
    
    def setUp(self):
        """Set up test data."""
        self.service = AutoGradingService()
        
        # Create test users and exam
        self.examiner = User.objects.create_user(
            username='examiner',
            email='examiner@test.com',
            password='testpass123',
            role='examiner'
        )
        
        self.candidate = User.objects.create_user(
            username='candidate',
            email='candidate@test.com',
            password='testpass123',
            role='candidate'
        )
        
        self.exam = Exam.objects.create(
            title='Test Exam',
            created_by=self.examiner,
            duration_minutes=60,
            start_time=timezone.now() - timezone.timedelta(hours=1),
            end_time=timezone.now() + timezone.timedelta(hours=2),
            status='active',
            total_marks=100
        )
        
        self.exam_session = ExamSession.objects.create(
            candidate=self.candidate,
            exam=self.exam,
            ip_address='127.0.0.1',
            status='submitted'
        )
    
    def test_mcq_grading_single_answer(self):
        """Test MCQ grading for single answer questions."""
        # Create MCQ question
        question = Question.objects.create(
            exam=self.exam,
            question_type='mcq',
            title='Test MCQ',
            content='What is 2+2?',
            points=Decimal('10.00')
        )
        
        mcq_details = MCQQuestion.objects.create(
            question=question,
            allow_multiple_answers=False
        )
        
        # Create options
        correct_option = MCQOption.objects.create(
            mcq_question=mcq_details,
            content='4',
            is_correct=True,
            order=1
        )
        
        wrong_option = MCQOption.objects.create(
            mcq_question=mcq_details,
            content='5',
            is_correct=False,
            order=2
        )
        
        # Test correct answer
        answer = Answer.objects.create(
            session=self.exam_session,
            question=question,
            selected_options=[correct_option.id]
        )
        
        result = self.service.grade_answer(answer)
        
        self.assertTrue(result['success'])
        self.assertEqual(result['points_awarded'], 10.0)
        self.assertTrue(result['is_correct'])
        
        # Test wrong answer
        answer.selected_options = [wrong_option.id]
        answer.save()
        
        result = self.service.grade_answer(answer)
        
        self.assertTrue(result['success'])
        self.assertEqual(result['points_awarded'], 0.0)
        self.assertFalse(result['is_correct'])
    
    def test_mcq_grading_multiple_answers(self):
        """Test MCQ grading for multiple answer questions."""
        # Create MCQ question with multiple correct answers
        question = Question.objects.create(
            exam=self.exam,
            question_type='mcq',
            title='Test MCQ Multiple',
            content='Select all even numbers',
            points=Decimal('10.00')
        )
        
        mcq_details = MCQQuestion.objects.create(
            question=question,
            allow_multiple_answers=True
        )
        
        # Create options
        option1 = MCQOption.objects.create(
            mcq_question=mcq_details,
            content='2',
            is_correct=True,
            order=1
        )
        
        option2 = MCQOption.objects.create(
            mcq_question=mcq_details,
            content='3',
            is_correct=False,
            order=2
        )
        
        option3 = MCQOption.objects.create(
            mcq_question=mcq_details,
            content='4',
            is_correct=True,
            order=3
        )
        
        # Test partial credit
        answer = Answer.objects.create(
            session=self.exam_session,
            question=question,
            selected_options=[option1.id, option3.id]  # Both correct
        )
        
        result = self.service.grade_answer(answer)
        
        self.assertTrue(result['success'])
        self.assertEqual(result['points_awarded'], 10.0)  # Full credit
        
        # Test partial credit with one wrong selection
        answer.selected_options = [option1.id, option2.id, option3.id]  # 2 correct, 1 wrong
        answer.save()
        
        result = self.service.grade_answer(answer)
        
        self.assertTrue(result['success'])
        # Should get partial credit: (2 correct - 1 wrong) / 2 total correct = 0.5
        self.assertEqual(result['points_awarded'], 5.0)
    
    def test_coding_question_grading(self):
        """Test coding question grading."""
        # Create coding question
        question = Question.objects.create(
            exam=self.exam,
            question_type='coding',
            title='Test Coding',
            content='Write a function to add two numbers',
            points=Decimal('20.00')
        )
        
        coding_details = CodingQuestion.objects.create(
            question=question,
            allowed_languages=['python'],
            test_cases=[
                {'input': '2, 3', 'expected_output': '5'},
                {'input': '10, 15', 'expected_output': '25'}
            ]
        )
        
        # Test with code answer
        answer = Answer.objects.create(
            session=self.exam_session,
            question=question,
            code_answer='def add(a, b): return a + b',
            programming_language='python'
        )
        
        result = self.service.grade_answer(answer)
        
        self.assertTrue(result['success'])
        self.assertGreater(result['points_awarded'], 0)  # Should get some points
        self.assertIn('test_results', result)
        
        # Test with empty answer
        answer.code_answer = ''
        answer.save()
        
        result = self.service.grade_answer(answer)
        
        self.assertTrue(result['success'])
        self.assertEqual(result['points_awarded'], 0.0)
    
    def test_session_grading(self):
        """Test grading entire exam session."""
        # Create multiple questions
        mcq_question = Question.objects.create(
            exam=self.exam,
            question_type='mcq',
            title='MCQ Question',
            content='Test MCQ',
            points=Decimal('10.00')
        )
        
        coding_question = Question.objects.create(
            exam=self.exam,
            question_type='coding',
            title='Coding Question',
            content='Test Coding',
            points=Decimal('20.00')
        )
        
        # Create MCQ details and options
        mcq_details = MCQQuestion.objects.create(question=mcq_question)
        correct_option = MCQOption.objects.create(
            mcq_question=mcq_details,
            content='Correct',
            is_correct=True
        )
        
        # Create coding details
        CodingQuestion.objects.create(
            question=coding_question,
            test_cases=[{'input': 'test', 'expected_output': 'test'}]
        )
        
        # Create answers
        Answer.objects.create(
            session=self.exam_session,
            question=mcq_question,
            selected_options=[correct_option.id]
        )
        
        Answer.objects.create(
            session=self.exam_session,
            question=coding_question,
            code_answer='print("hello")',
            programming_language='python'
        )
        
        # Grade session
        result = self.service.grade_session_objective_questions(self.exam_session)
        
        self.assertEqual(result['total_answers'], 2)
        self.assertGreaterEqual(result['graded_answers'], 1)  # At least MCQ should be graded
        self.assertGreater(result['total_points_awarded'], 0)


class EvaluationServiceTestCase(TestCase):
    """Test cases for EvaluationService."""
    
    def setUp(self):
        """Set up test data."""
        self.service = EvaluationService()
        
        # Create test users and exam
        self.examiner = User.objects.create_user(
            username='examiner',
            email='examiner@test.com',
            password='testpass123',
            role='examiner'
        )
        
        self.candidate = User.objects.create_user(
            username='candidate',
            email='candidate@test.com',
            password='testpass123',
            role='candidate'
        )
        
        self.exam = Exam.objects.create(
            title='Test Exam',
            created_by=self.examiner,
            duration_minutes=60,
            start_time=timezone.now() - timezone.timedelta(hours=1),
            end_time=timezone.now() + timezone.timedelta(hours=2),
            status='active',
            total_marks=100
        )
        
        self.exam_session = ExamSession.objects.create(
            candidate=self.candidate,
            exam=self.exam,
            ip_address='127.0.0.1',
            status='submitted'
        )
    
    @patch('evaluation.services.AutoGradingService.grade_session_objective_questions')
    def test_evaluate_exam_session(self, mock_auto_grade):
        """Test complete exam session evaluation."""
        # Mock auto-grading results
        mock_auto_grade.return_value = {
            'total_answers': 2,
            'graded_answers': 2,
            'total_points_awarded': 80,
            'total_max_points': 100
        }
        
        # Create descriptive question for manual grading queue
        desc_question = Question.objects.create(
            exam=self.exam,
            question_type='descriptive',
            title='Descriptive Question',
            content='Explain something',
            points=Decimal('20.00')
        )
        
        Answer.objects.create(
            session=self.exam_session,
            question=desc_question,
            answer_text='Test answer'
        )
        
        # Evaluate session
        exam_result = self.service.evaluate_exam_session(self.exam_session)
        
        self.assertIsInstance(exam_result, ExamResult)
        self.assertEqual(exam_result.exam_session, self.exam_session)
        self.assertTrue(exam_result.auto_graded)
        
        # Check that descriptive question was queued
        self.assertTrue(
            GradingQueue.objects.filter(
                answer_evaluation__answer__session=self.exam_session,
                answer_evaluation__answer__question=desc_question
            ).exists()
        )
    
    def test_calculate_detailed_scores(self):
        """Test detailed score calculation."""
        # Create questions and evaluations
        mcq_question = Question.objects.create(
            exam=self.exam,
            question_type='mcq',
            title='MCQ',
            points=Decimal('10.00')
        )
        
        desc_question = Question.objects.create(
            exam=self.exam,
            question_type='descriptive',
            title='Descriptive',
            points=Decimal('20.00')
        )
        
        coding_question = Question.objects.create(
            exam=self.exam,
            question_type='coding',
            title='Coding',
            points=Decimal('30.00')
        )
        
        # Create answers and evaluations
        mcq_answer = Answer.objects.create(
            session=self.exam_session,
            question=mcq_question,
            selected_options=[1]
        )
        
        desc_answer = Answer.objects.create(
            session=self.exam_session,
            question=desc_question,
            answer_text='Test answer'
        )
        
        coding_answer = Answer.objects.create(
            session=self.exam_session,
            question=coding_question,
            code_answer='print("hello")',
            programming_language='python'
        )
        
        # Create evaluations
        AnswerEvaluation.objects.create(
            answer=mcq_answer,
            points_awarded=Decimal('8.00'),
            max_points=Decimal('10.00')
        )
        
        AnswerEvaluation.objects.create(
            answer=desc_answer,
            points_awarded=Decimal('15.00'),
            max_points=Decimal('20.00')
        )
        
        AnswerEvaluation.objects.create(
            answer=coding_answer,
            points_awarded=Decimal('25.00'),
            max_points=Decimal('30.00')
        )
        
        # Calculate scores
        scores = self.service.calculate_detailed_scores(self.exam_session)
        
        self.assertEqual(scores['mcq_score'], Decimal('8.00'))
        self.assertEqual(scores['descriptive_score'], Decimal('15.00'))
        self.assertEqual(scores['coding_score'], Decimal('25.00'))
        self.assertEqual(scores['total_score'], Decimal('48.00'))
        self.assertEqual(scores['max_score'], Decimal('60.00'))


class AnswerNormalizationServiceTestCase(TestCase):
    """Test cases for AnswerNormalizationService."""
    
    def setUp(self):
        """Set up test data."""
        self.service = AnswerNormalizationService()
    
    def test_normalize_text_answer(self):
        """Test text answer normalization."""
        # Test whitespace normalization
        text = "  This   is   a   test  \n\n  with   extra   spaces  "
        normalized = self.service.normalize_text_answer(text)
        expected = "This is a test\nwith extra spaces"
        self.assertEqual(normalized, expected)
        
        # Test empty text
        self.assertEqual(self.service.normalize_text_answer(""), "")
        self.assertEqual(self.service.normalize_text_answer(None), "")
    
    def test_validate_answer_completeness(self):
        """Test answer completeness validation."""
        # Create test data
        examiner = User.objects.create_user(
            username='examiner',
            email='examiner@test.com',
            password='testpass123',
            role='examiner'
        )
        
        candidate = User.objects.create_user(
            username='candidate',
            email='candidate@test.com',
            password='testpass123',
            role='candidate'
        )
        
        exam = Exam.objects.create(
            title='Test Exam',
            created_by=examiner,
            duration_minutes=60,
            start_time=timezone.now() - timezone.timedelta(hours=1),
            end_time=timezone.now() + timezone.timedelta(hours=2),
            status='active'
        )
        
        exam_session = ExamSession.objects.create(
            candidate=candidate,
            exam=exam,
            ip_address='127.0.0.1'
        )
        
        # Test MCQ validation
        mcq_question = Question.objects.create(
            exam=exam,
            question_type='mcq',
            title='MCQ',
            content='Test',
            points=Decimal('10.00')
        )
        
        mcq_answer = Answer.objects.create(
            session=exam_session,
            question=mcq_question,
            selected_options=[1, 2]
        )
        
        result = self.service.validate_answer_completeness(mcq_answer)
        self.assertTrue(result['is_complete'])
        self.assertEqual(result['question_type'], 'mcq')
        
        # Test empty MCQ
        mcq_answer.selected_options = []
        mcq_answer.save()
        
        result = self.service.validate_answer_completeness(mcq_answer)
        self.assertFalse(result['is_complete'])
        
        # Test descriptive validation
        desc_question = Question.objects.create(
            exam=exam,
            question_type='descriptive',
            title='Descriptive',
            content='Test',
            points=Decimal('20.00')
        )
        
        desc_answer = Answer.objects.create(
            session=exam_session,
            question=desc_question,
            answer_text='This is a test answer'
        )
        
        result = self.service.validate_answer_completeness(desc_answer)
        self.assertTrue(result['is_complete'])
        
        # Test coding validation
        coding_question = Question.objects.create(
            exam=exam,
            question_type='coding',
            title='Coding',
            content='Test',
            points=Decimal('30.00')
        )
        
        coding_answer = Answer.objects.create(
            session=exam_session,
            question=coding_question,
            code_answer='print("hello")',
            programming_language='python'
        )
        
        result = self.service.validate_answer_completeness(coding_answer)
        self.assertTrue(result['is_complete'])
        
        # Test incomplete coding (no language)
        coding_answer.programming_language = ''
        coding_answer.save()
        
        result = self.service.validate_answer_completeness(coding_answer)
        self.assertFalse(result['is_complete'])


class GradingQueueServiceTestCase(TestCase):
    """Test cases for GradingQueueService."""
    
    def setUp(self):
        """Set up test data."""
        self.service = GradingQueueService()
        
        # Create test users
        self.examiner = User.objects.create_user(
            username='examiner',
            email='examiner@test.com',
            password='testpass123',
            role='examiner'
        )
        
        self.candidate = User.objects.create_user(
            username='candidate',
            email='candidate@test.com',
            password='testpass123',
            role='candidate'
        )
        
        # Create exam and session
        self.exam = Exam.objects.create(
            title='Test Exam',
            created_by=self.examiner,
            duration_minutes=60,
            start_time=timezone.now() - timezone.timedelta(hours=1),
            end_time=timezone.now() + timezone.timedelta(hours=2),
            status='active'
        )
        
        self.exam_session = ExamSession.objects.create(
            candidate=self.candidate,
            exam=self.exam,
            ip_address='127.0.0.1',
            status='submitted'
        )
    
    def test_add_to_queue(self):
        """Test adding answer evaluation to queue."""
        # Create descriptive question and answer
        question = Question.objects.create(
            exam=self.exam,
            question_type='descriptive',
            title='Test Question',
            content='Explain something',
            points=Decimal('20.00')
        )
        
        answer = Answer.objects.create(
            session=self.exam_session,
            question=question,
            answer_text='Test answer'
        )
        
        evaluation = AnswerEvaluation.objects.create(
            answer=answer,
            max_points=Decimal('20.00')
        )
        
        # Add to queue
        queue_item = self.service.add_to_queue(evaluation, 'high')
        
        self.assertEqual(queue_item.answer_evaluation, evaluation)
        self.assertEqual(queue_item.priority, 'high')
        self.assertEqual(queue_item.status, 'pending')
        self.assertGreater(queue_item.estimated_grading_time, 0)
    
    def test_assign_next_item(self):
        """Test assigning next queue item to grader."""
        # Create queue item
        question = Question.objects.create(
            exam=self.exam,
            question_type='descriptive',
            title='Test Question',
            content='Test',
            points=Decimal('20.00')
        )
        
        answer = Answer.objects.create(
            session=self.exam_session,
            question=question,
            answer_text='Test answer'
        )
        
        evaluation = AnswerEvaluation.objects.create(
            answer=answer,
            max_points=Decimal('20.00')
        )
        
        queue_item = self.service.add_to_queue(evaluation, 'normal')
        
        # Assign to grader
        assigned_item = self.service.assign_next_item(self.examiner)
        
        self.assertEqual(assigned_item, queue_item)
        self.assertEqual(assigned_item.assigned_to, self.examiner)
        self.assertEqual(assigned_item.status, 'assigned')
        self.assertTrue(assigned_item.assigned_at)
        self.assertTrue(assigned_item.due_date)
    
    def test_get_grader_workload(self):
        """Test getting grader workload statistics."""
        # Create multiple queue items
        for i in range(3):
            question = Question.objects.create(
                exam=self.exam,
                question_type='descriptive',
                title=f'Question {i}',
                content='Test',
                points=Decimal('10.00')
            )
            
            answer = Answer.objects.create(
                session=self.exam_session,
                question=question,
                answer_text='Test answer'
            )
            
            evaluation = AnswerEvaluation.objects.create(
                answer=answer,
                max_points=Decimal('10.00')
            )
            
            queue_item = self.service.add_to_queue(evaluation)
            queue_item.assign_to_grader(self.examiner)
        
        # Get workload
        workload = self.service.get_grader_workload(self.examiner)
        
        self.assertEqual(workload['total_assigned'], 3)
        self.assertEqual(workload['pending'], 3)
        self.assertEqual(workload['in_progress'], 0)
        self.assertEqual(workload['completed'], 0)


class ShortlistingEngineTestCase(TestCase):
    """Test cases for ShortlistingEngine."""
    
    def setUp(self):
        """Set up test data."""
        self.scoring_engine = WeightedScoringEngine()
        self.shortlisting_engine = ShortlistingEngine()
        
        # Create test users
        self.examiner = User.objects.create_user(
            username='examiner',
            email='examiner@test.com',
            password='testpass123',
            role='examiner'
        )
        
        # Create exam
        self.exam = Exam.objects.create(
            title='Test Exam',
            created_by=self.examiner,
            duration_minutes=60,
            start_time=timezone.now() - timezone.timedelta(hours=1),
            end_time=timezone.now() + timezone.timedelta(hours=2),
            status='active',
            total_marks=100
        )
        
        # Create shortlist criteria
        self.criteria = ShortlistCriteria.objects.create(
            exam=self.exam,
            minimum_percentage=Decimal('60.00'),
            minimum_total_score=Decimal('60.00'),
            mcq_weight=Decimal('1.0'),
            descriptive_weight=Decimal('1.5'),
            coding_weight=Decimal('2.0'),
            max_shortlisted_candidates=5
        )
    
    def test_weighted_scoring(self):
        """Test weighted score calculation."""
        weighted_score = self.scoring_engine.calculate_weighted_score(
            Decimal('30.00'),  # MCQ
            Decimal('20.00'),  # Descriptive
            Decimal('15.00'),  # Coding
            {
                'mcq': Decimal('1.0'),
                'descriptive': Decimal('1.5'),
                'coding': Decimal('2.0')
            }
        )
        
        expected = (30 * 1.0) + (20 * 1.5) + (15 * 2.0)
        self.assertEqual(weighted_score, Decimal(str(expected)))
    
    def test_shortlisting_application(self):
        """Test applying shortlisting criteria."""
        # Create test candidates with different scores
        candidates_data = [
            {'score': 85, 'mcq': 30, 'desc': 25, 'coding': 30},
            {'score': 75, 'mcq': 25, 'desc': 25, 'coding': 25},
            {'score': 65, 'mcq': 20, 'desc': 20, 'coding': 25},
            {'score': 55, 'mcq': 15, 'desc': 20, 'coding': 20},  # Below threshold
            {'score': 90, 'mcq': 35, 'desc': 25, 'coding': 30},
        ]
        
        for i, data in enumerate(candidates_data):
            candidate = User.objects.create_user(
                username=f'candidate{i}',
                email=f'candidate{i}@test.com',
                password='testpass123',
                role='candidate'
            )
            
            session = ExamSession.objects.create(
                candidate=candidate,
                exam=self.exam,
                ip_address='127.0.0.1',
                status='submitted'
            )
            
            ExamResult.objects.create(
                exam_session=session,
                total_score=Decimal(str(data['score'])),
                max_score=Decimal('100.00'),
                percentage=Decimal(str(data['score'])),
                mcq_score=Decimal(str(data['mcq'])),
                descriptive_score=Decimal(str(data['desc'])),
                coding_score=Decimal(str(data['coding'])),
                evaluation_complete=True
            )
        
        # Apply shortlisting
        result = self.shortlisting_engine.apply_shortlisting(self.exam, self.criteria)
        
        self.assertEqual(result['total_candidates'], 5)
        self.assertEqual(result['eligible_candidates'], 4)  # One below threshold
        self.assertEqual(result['shortlisted_count'], 4)  # All eligible fit in max 5
        
        # Check that shortlist status was updated
        shortlisted_results = ExamResult.objects.filter(
            exam_session__exam=self.exam,
            is_shortlisted=True
        ).order_by('shortlist_rank')
        
        self.assertEqual(shortlisted_results.count(), 4)
        
        # Check ranking (highest score should be rank 1)
        top_result = shortlisted_results.first()
        self.assertEqual(top_result.shortlist_rank, 1)
        self.assertEqual(top_result.total_score, Decimal('90.00'))


class ReportGenerationServiceTestCase(TestCase):
    """Test cases for ReportGenerationService."""
    
    def setUp(self):
        """Set up test data."""
        self.service = ReportGenerationService()
        
        # Create test users
        self.examiner = User.objects.create_user(
            username='examiner',
            email='examiner@test.com',
            password='testpass123',
            role='examiner'
        )
        
        self.candidate = User.objects.create_user(
            username='candidate',
            email='candidate@test.com',
            password='testpass123',
            role='candidate'
        )
        
        # Create exam
        self.exam = Exam.objects.create(
            title='Test Exam',
            created_by=self.examiner,
            duration_minutes=60,
            start_time=timezone.now() - timezone.timedelta(hours=1),
            end_time=timezone.now() + timezone.timedelta(hours=2),
            status='active',
            total_marks=100
        )
        
        # Create exam session and result
        self.exam_session = ExamSession.objects.create(
            candidate=self.candidate,
            exam=self.exam,
            ip_address='127.0.0.1',
            status='submitted'
        )
        
        self.exam_result = ExamResult.objects.create(
            exam_session=self.exam_session,
            total_score=Decimal('85.00'),
            max_score=Decimal('100.00'),
            percentage=Decimal('85.00'),
            grade='A',
            evaluation_complete=True
        )
    
    def test_generate_individual_report(self):
        """Test individual candidate report generation."""
        report_data = self.service._generate_individual_report(self.exam, {})
        
        self.assertIn('exam_info', report_data)
        self.assertIn('candidates', report_data)
        self.assertEqual(len(report_data['candidates']), 1)
        
        candidate_data = report_data['candidates'][0]
        self.assertEqual(candidate_data['username'], 'candidate')
        self.assertEqual(candidate_data['total_score'], 85.0)
        self.assertEqual(candidate_data['percentage'], 85.0)
        self.assertEqual(candidate_data['grade'], 'A')
    
    def test_generate_exam_summary_report(self):
        """Test exam summary report generation."""
        report_data = self.service._generate_exam_summary_report(self.exam, {})
        
        self.assertIn('exam_info', report_data)
        self.assertIn('summary_statistics', report_data)
        self.assertIn('grade_distribution', report_data)
        
        stats = report_data['summary_statistics']
        self.assertEqual(stats['total_candidates'], 1)
        self.assertEqual(stats['average_score'], 85.0)
        self.assertEqual(stats['highest_score'], 85.0)
        
        grade_dist = report_data['grade_distribution']
        self.assertEqual(grade_dist['A']['count'], 1)
    
    def test_generate_report_creation(self):
        """Test complete report creation."""
        report = self.service.generate_report(
            exam=self.exam,
            report_type='exam_summary',
            format_type='json',
            generated_by=self.examiner
        )
        
        self.assertIsInstance(report, EvaluationReport)
        self.assertEqual(report.exam, self.exam)
        self.assertEqual(report.report_type, 'exam_summary')
        self.assertEqual(report.format, 'json')
        self.assertEqual(report.generated_by, self.examiner)
        self.assertIn('exam_info', report.report_data)
    
    @patch('evaluation.report_service.ReportGenerationService._generate_csv_file')
    def test_csv_report_generation(self, mock_csv_gen):
        """Test CSV report file generation."""
        mock_csv_gen.return_value = '/path/to/report.csv'
        
        report = self.service.generate_report(
            exam=self.exam,
            report_type='individual',
            format_type='csv',
            generated_by=self.examiner
        )
        
        self.assertEqual(report.format, 'csv')
        mock_csv_gen.assert_called_once()