"""
Evaluation services for automated grading and scoring.
"""

from django.db import transaction
from django.utils import timezone
from django.db.models import Sum, Count, Q, Avg
from decimal import Decimal, ROUND_HALF_UP
import json
import re
from typing import Dict, List, Tuple, Optional

from .models import (
    ExamResult, AnswerEvaluation, GradingQueue, 
    ShortlistCriteria, EvaluationReport
)
from exams.models import Answer, Question, MCQOption, ExamSession


class AutoGradingService:
    """
    Service for automated grading of objective questions.
    """
    
    def __init__(self):
        self.grading_algorithms = {
            'mcq': self._grade_mcq_question,
            'coding': self._grade_coding_question,
        }
    
    def grade_answer(self, answer: Answer) -> Dict:
        """
        Grade a single answer based on question type.
        
        Args:
            answer: Answer instance to grade
            
        Returns:
            Dict containing grading results
        """
        question_type = answer.question.question_type
        
        if question_type not in self.grading_algorithms:
            return {
                'success': False,
                'error': f'No auto-grading available for {question_type} questions',
                'points_awarded': 0,
                'max_points': float(answer.question.points)
            }
        
        try:
            return self.grading_algorithms[question_type](answer)
        except Exception as e:
            return {
                'success': False,
                'error': str(e),
                'points_awarded': 0,
                'max_points': float(answer.question.points)
            }
    
    def _grade_mcq_question(self, answer: Answer) -> Dict:
        """
        Grade MCQ question answer.
        
        Args:
            answer: Answer instance for MCQ question
            
        Returns:
            Dict containing grading results
        """
        question = answer.question
        max_points = float(question.points)
        
        # Get MCQ details
        try:
            mcq_details = question.mcq_details
        except:
            return {
                'success': False,
                'error': 'MCQ details not found',
                'points_awarded': 0,
                'max_points': max_points
            }
        
        # Get correct options
        correct_options = set(
            mcq_details.options.filter(is_correct=True).values_list('id', flat=True)
        )
        
        if not correct_options:
            return {
                'success': False,
                'error': 'No correct options defined',
                'points_awarded': 0,
                'max_points': max_points
            }
        
        # Get selected options
        selected_options = set(answer.selected_options)
        
        if not selected_options:
            return {
                'success': True,
                'points_awarded': 0,
                'max_points': max_points,
                'correct_options': list(correct_options),
                'selected_options': list(selected_options),
                'is_correct': False
            }
        
        # Calculate score based on matching
        if mcq_details.allow_multiple_answers:
            # Partial credit for multiple answer questions
            points_awarded = self._calculate_partial_credit_mcq(
                correct_options, selected_options, max_points
            )
        else:
            # All or nothing for single answer questions
            points_awarded = max_points if selected_options == correct_options else 0
        
        return {
            'success': True,
            'points_awarded': float(points_awarded),
            'max_points': max_points,
            'correct_options': list(correct_options),
            'selected_options': list(selected_options),
            'is_correct': points_awarded == max_points,
            'partial_credit': mcq_details.allow_multiple_answers
        }
    
    def _calculate_partial_credit_mcq(self, correct_options: set, selected_options: set, max_points: float) -> float:
        """
        Calculate partial credit for multiple answer MCQ questions.
        
        Args:
            correct_options: Set of correct option IDs
            selected_options: Set of selected option IDs
            max_points: Maximum points for the question
            
        Returns:
            Points awarded (float)
        """
        if not correct_options:
            return 0
        
        # Calculate correct selections and incorrect selections
        correct_selections = len(correct_options.intersection(selected_options))
        incorrect_selections = len(selected_options - correct_options)
        total_correct = len(correct_options)
        
        # Partial credit formula: (correct - incorrect) / total_correct * max_points
        # Minimum score is 0
        score_ratio = max(0, (correct_selections - incorrect_selections) / total_correct)
        return max_points * score_ratio
    
    def _grade_coding_question(self, answer: Answer) -> Dict:
        """
        Grade coding question answer (basic implementation).
        
        Args:
            answer: Answer instance for coding question
            
        Returns:
            Dict containing grading results
        """
        question = answer.question
        max_points = float(question.points)
        
        try:
            coding_details = question.coding_details
        except:
            return {
                'success': False,
                'error': 'Coding details not found',
                'points_awarded': 0,
                'max_points': max_points
            }
        
        if not answer.code_answer.strip():
            return {
                'success': True,
                'points_awarded': 0,
                'max_points': max_points,
                'is_correct': False,
                'test_results': []
            }
        
        # Basic syntax check and test case evaluation
        test_results = []
        total_test_cases = len(coding_details.test_cases)
        
        if total_test_cases == 0:
            # No test cases defined, give partial credit for non-empty code
            points_awarded = max_points * 0.5  # 50% for attempt
            return {
                'success': True,
                'points_awarded': float(points_awarded),
                'max_points': max_points,
                'is_correct': False,
                'test_results': [],
                'note': 'No test cases defined, partial credit given for code submission'
            }
        
        # Simple test case evaluation (placeholder implementation)
        # In a real system, this would execute code in a sandboxed environment
        passed_tests = 0
        
        for i, test_case in enumerate(coding_details.test_cases):
            # Placeholder: assume 70% of test cases pass for non-empty code
            # This should be replaced with actual code execution
            test_passed = (i % 10) < 7  # Simple pattern for demo
            
            test_results.append({
                'test_case_index': i,
                'input': test_case.get('input', ''),
                'expected_output': test_case.get('expected_output', ''),
                'actual_output': 'Mock output',  # Would be actual execution result
                'passed': test_passed,
                'execution_time': 0.1,  # Mock execution time
                'memory_used': 1024  # Mock memory usage
            })
            
            if test_passed:
                passed_tests += 1
        
        # Calculate score based on passed test cases
        score_ratio = passed_tests / total_test_cases
        points_awarded = max_points * score_ratio
        
        return {
            'success': True,
            'points_awarded': float(points_awarded),
            'max_points': max_points,
            'is_correct': passed_tests == total_test_cases,
            'test_results': test_results,
            'passed_tests': passed_tests,
            'total_tests': total_test_cases,
            'score_ratio': score_ratio
        }
    
    def grade_session_objective_questions(self, exam_session: ExamSession) -> Dict:
        """
        Grade all objective questions in an exam session.
        
        Args:
            exam_session: ExamSession instance
            
        Returns:
            Dict containing grading summary
        """
        objective_question_types = ['mcq', 'coding']
        
        answers = Answer.objects.filter(
            session=exam_session,
            question__question_type__in=objective_question_types
        ).select_related('question')
        
        grading_results = {
            'total_answers': answers.count(),
            'graded_answers': 0,
            'failed_gradings': 0,
            'total_points_awarded': 0,
            'total_max_points': 0,
            'question_results': []
        }
        
        with transaction.atomic():
            for answer in answers:
                # Grade the answer
                grade_result = self.grade_answer(answer)
                
                # Create or update answer evaluation
                evaluation, created = AnswerEvaluation.objects.get_or_create(
                    answer=answer,
                    defaults={
                        'max_points': answer.question.points
                    }
                )
                
                if grade_result['success']:
                    evaluation.mark_auto_graded(
                        points_awarded=Decimal(str(grade_result['points_awarded'])),
                        auto_grade_result=grade_result
                    )
                    grading_results['graded_answers'] += 1
                    grading_results['total_points_awarded'] += grade_result['points_awarded']
                else:
                    grading_results['failed_gradings'] += 1
                
                grading_results['total_max_points'] += grade_result['max_points']
                grading_results['question_results'].append({
                    'question_id': answer.question.id,
                    'question_title': answer.question.title,
                    'question_type': answer.question.question_type,
                    'grade_result': grade_result
                })
        
        return grading_results


class EvaluationService:
    """
    Main service for exam evaluation and scoring.
    """
    
    def __init__(self):
        self.auto_grader = AutoGradingService()
    
    def evaluate_exam_session(self, exam_session: ExamSession) -> ExamResult:
        """
        Complete evaluation of an exam session.
        
        Args:
            exam_session: ExamSession instance to evaluate
            
        Returns:
            ExamResult instance
        """
        with transaction.atomic():
            # Create or get exam result
            exam_result, created = ExamResult.objects.get_or_create(
                exam_session=exam_session,
                defaults={
                    'max_score': exam_session.exam.total_marks
                }
            )
            
            # Auto-grade objective questions
            auto_grade_results = self.auto_grader.grade_session_objective_questions(exam_session)
            exam_result.auto_graded = True
            
            # Queue descriptive questions for manual grading
            self._queue_descriptive_questions(exam_session)
            
            # Update scores
            exam_result.update_scores()
            
            # Check if manual grading is complete
            pending_manual = AnswerEvaluation.objects.filter(
                answer__session=exam_session,
                answer__question__question_type='descriptive',
                evaluation_status='pending'
            ).exists()
            
            exam_result.manual_grading_complete = not pending_manual
            exam_result.evaluation_complete = exam_result.auto_graded and exam_result.manual_grading_complete
            exam_result.save()
            
            return exam_result
    
    def _queue_descriptive_questions(self, exam_session: ExamSession):
        """
        Queue descriptive questions for manual grading.
        
        Args:
            exam_session: ExamSession instance
        """
        descriptive_answers = Answer.objects.filter(
            session=exam_session,
            question__question_type='descriptive'
        ).select_related('question')
        
        for answer in descriptive_answers:
            # Create answer evaluation if not exists
            evaluation, created = AnswerEvaluation.objects.get_or_create(
                answer=answer,
                defaults={
                    'max_points': answer.question.points,
                    'evaluation_status': 'pending'
                }
            )
            
            # Add to grading queue if not already there
            if not hasattr(evaluation, 'grading_queue_item'):
                GradingQueue.objects.create(
                    answer_evaluation=evaluation,
                    priority='normal'
                )
    
    def calculate_detailed_scores(self, exam_session: ExamSession) -> Dict:
        """
        Calculate detailed scores by question type.
        
        Args:
            exam_session: ExamSession instance
            
        Returns:
            Dict containing detailed scores
        """
        evaluations = AnswerEvaluation.objects.filter(
            answer__session=exam_session
        ).select_related('answer__question')
        
        scores = {
            'mcq_score': Decimal('0'),
            'descriptive_score': Decimal('0'),
            'coding_score': Decimal('0'),
            'total_score': Decimal('0'),
            'max_score': Decimal('0')
        }
        
        for evaluation in evaluations:
            question_type = evaluation.answer.question.question_type
            points = evaluation.points_awarded
            max_points = evaluation.max_points
            
            if question_type == 'mcq':
                scores['mcq_score'] += points
            elif question_type == 'descriptive':
                scores['descriptive_score'] += points
            elif question_type == 'coding':
                scores['coding_score'] += points
            
            scores['total_score'] += points
            scores['max_score'] += max_points
        
        return scores
    
    def apply_weighted_scoring(self, exam_session: ExamSession) -> Dict:
        """
        Apply weighted scoring based on shortlist criteria.
        
        Args:
            exam_session: ExamSession instance
            
        Returns:
            Dict containing weighted scores
        """
        try:
            criteria = exam_session.exam.shortlist_criteria
        except ShortlistCriteria.DoesNotExist:
            # No custom weights, return regular scores
            return self.calculate_detailed_scores(exam_session)
        
        regular_scores = self.calculate_detailed_scores(exam_session)
        
        weighted_total = criteria.calculate_weighted_score(
            regular_scores['mcq_score'],
            regular_scores['descriptive_score'],
            regular_scores['coding_score']
        )
        
        return {
            **regular_scores,
            'weighted_total_score': weighted_total,
            'weights_applied': {
                'mcq_weight': float(criteria.mcq_weight),
                'descriptive_weight': float(criteria.descriptive_weight),
                'coding_weight': float(criteria.coding_weight)
            }
        }


class AnswerNormalizationService:
    """
    Service for normalizing and validating answers.
    """
    
    def normalize_mcq_answer(self, answer: Answer) -> List[int]:
        """
        Normalize MCQ answer to ensure valid option IDs.
        
        Args:
            answer: Answer instance
            
        Returns:
            List of valid option IDs
        """
        if not answer.selected_options:
            return []
        
        # Get valid option IDs for this question
        try:
            mcq_details = answer.question.mcq_details
            valid_option_ids = set(
                mcq_details.options.values_list('id', flat=True)
            )
        except:
            return []
        
        # Filter selected options to only include valid ones
        normalized_options = [
            opt_id for opt_id in answer.selected_options
            if opt_id in valid_option_ids
        ]
        
        return normalized_options
    
    def normalize_text_answer(self, answer_text: str) -> str:
        """
        Normalize text answer by cleaning whitespace and formatting.
        
        Args:
            answer_text: Raw answer text
            
        Returns:
            Normalized answer text
        """
        if not answer_text:
            return ""
        
        # Remove excessive whitespace
        normalized = re.sub(r'\s+', ' ', answer_text.strip())
        
        # Remove leading/trailing whitespace from each line
        lines = [line.strip() for line in normalized.split('\n')]
        normalized = '\n'.join(line for line in lines if line)
        
        return normalized
    
    def validate_answer_completeness(self, answer: Answer) -> Dict:
        """
        Validate if answer is complete based on question type.
        
        Args:
            answer: Answer instance
            
        Returns:
            Dict containing validation results
        """
        question_type = answer.question.question_type
        
        if question_type == 'mcq':
            is_complete = bool(answer.selected_options)
            message = "MCQ answer selected" if is_complete else "No MCQ option selected"
        
        elif question_type == 'descriptive':
            normalized_text = self.normalize_text_answer(answer.answer_text)
            is_complete = len(normalized_text.strip()) > 0
            
            # Check word limit if specified
            try:
                word_limit = answer.question.descriptive_details.word_limit
                if word_limit and is_complete:
                    word_count = len(normalized_text.split())
                    if word_count > word_limit:
                        message = f"Answer exceeds word limit ({word_count}/{word_limit} words)"
                    else:
                        message = f"Descriptive answer provided ({word_count} words)"
                else:
                    message = "Descriptive answer provided" if is_complete else "No descriptive answer provided"
            except:
                message = "Descriptive answer provided" if is_complete else "No descriptive answer provided"
        
        elif question_type == 'coding':
            normalized_code = self.normalize_text_answer(answer.code_answer)
            is_complete = len(normalized_code.strip()) > 0
            has_language = bool(answer.programming_language)
            
            is_complete = is_complete and has_language
            
            if not normalized_code.strip():
                message = "No code provided"
            elif not has_language:
                message = "Programming language not specified"
            else:
                message = f"Code provided in {answer.programming_language}"
        
        else:
            is_complete = False
            message = f"Unknown question type: {question_type}"
        
        return {
            'is_complete': is_complete,
            'message': message,
            'question_type': question_type
        }