"""
Report generation service for evaluation results.
"""

import csv
import json
import io
import os
from datetime import datetime
from typing import Dict, List, Optional, Any
from decimal import Decimal

from django.db.models import Count, Avg, Max, Min, Q
from django.utils import timezone
from django.conf import settings
from django.contrib.auth import get_user_model

from .models import ExamResult, AnswerEvaluation, EvaluationReport
from exams.models import Exam, ExamSession, Question

User = get_user_model()


class ReportGenerationService:
    """
    Service for generating various types of evaluation reports.
    """
    
    def __init__(self):
        self.report_generators = {
            'individual': self._generate_individual_report,
            'exam_summary': self._generate_exam_summary_report,
            'shortlist': self._generate_shortlist_report,
            'analytics': self._generate_analytics_report
        }
    
    def generate_report(
        self,
        exam: Exam,
        report_type: str,
        format_type: str,
        generated_by: User,
        filters: Optional[Dict] = None
    ) -> EvaluationReport:
        """
        Generate a report of specified type and format.
        
        Args:
            exam: Exam instance
            report_type: Type of report ('individual', 'exam_summary', 'shortlist', 'analytics')
            format_type: Format ('csv', 'json', 'pdf', 'excel')
            generated_by: User generating the report
            filters: Optional filters to apply
            
        Returns:
            EvaluationReport instance
        """
        if report_type not in self.report_generators:
            raise ValueError(f"Unsupported report type: {report_type}")
        
        # Generate report data
        report_data = self.report_generators[report_type](exam, filters or {})
        
        # Create report title
        title = self._generate_report_title(exam, report_type)
        
        # Create report record
        report = EvaluationReport.objects.create(
            exam=exam,
            report_type=report_type,
            format=format_type,
            title=title,
            description=f"{report_type.replace('_', ' ').title()} report for {exam.title}",
            report_data=report_data,
            generated_by=generated_by,
            filters_applied=filters or {}
        )
        
        # Generate file if needed
        if format_type != 'json':
            file_path = self._generate_report_file(report, report_data, format_type)
            report.file_path = file_path
            
            # Calculate file size
            if file_path and os.path.exists(file_path):
                report.file_size_bytes = os.path.getsize(file_path)
            
            report.save()
        
        return report
    
    def _generate_report_title(self, exam: Exam, report_type: str) -> str:
        """Generate report title."""
        type_names = {
            'individual': 'Individual Results',
            'exam_summary': 'Exam Summary',
            'shortlist': 'Shortlisted Candidates',
            'analytics': 'Analytics Report'
        }
        
        timestamp = timezone.now().strftime('%Y%m%d_%H%M%S')
        return f"{exam.title} - {type_names.get(report_type, report_type)} - {timestamp}"
    
    def _generate_individual_report(self, exam: Exam, filters: Dict) -> Dict:
        """
        Generate individual candidate results report.
        
        Args:
            exam: Exam instance
            filters: Filter parameters
            
        Returns:
            Dict with report data
        """
        # Get exam results with filters
        queryset = ExamResult.objects.filter(
            exam_session__exam=exam,
            evaluation_complete=True
        ).select_related(
            'exam_session__candidate'
        ).order_by('exam_session__candidate__username')
        
        # Apply filters
        if filters.get('shortlisted_only'):
            queryset = queryset.filter(is_shortlisted=True)
        
        if filters.get('grade'):
            queryset = queryset.filter(grade=filters['grade'])
        
        if filters.get('min_percentage'):
            queryset = queryset.filter(percentage__gte=filters['min_percentage'])
        
        # Generate candidate data
        candidates = []
        for result in queryset:
            candidate_data = {
                'candidate_id': result.exam_session.candidate.id,
                'username': result.exam_session.candidate.username,
                'full_name': result.exam_session.candidate.get_full_name(),
                'email': result.exam_session.candidate.email,
                'total_score': float(result.total_score),
                'max_score': float(result.max_score),
                'percentage': float(result.percentage),
                'grade': result.grade,
                'mcq_score': float(result.mcq_score),
                'descriptive_score': float(result.descriptive_score),
                'coding_score': float(result.coding_score),
                'is_shortlisted': result.is_shortlisted,
                'shortlist_rank': result.shortlist_rank,
                'exam_duration': result.exam_session.elapsed_seconds // 60,  # in minutes
                'submission_time': result.exam_session.end_time.isoformat() if result.exam_session.end_time else None
            }
            
            # Add question-wise scores if requested
            if filters.get('include_question_details'):
                candidate_data['question_scores'] = self._get_question_scores(result.exam_session)
            
            candidates.append(candidate_data)
        
        return {
            'exam_info': {
                'id': exam.id,
                'title': exam.title,
                'total_marks': float(exam.total_marks),
                'duration_minutes': exam.duration_minutes
            },
            'generation_info': {
                'generated_at': timezone.now().isoformat(),
                'total_candidates': len(candidates),
                'filters_applied': filters
            },
            'candidates': candidates
        }
    
    def _generate_exam_summary_report(self, exam: Exam, filters: Dict) -> Dict:
        """
        Generate exam summary report with statistics.
        
        Args:
            exam: Exam instance
            filters: Filter parameters
            
        Returns:
            Dict with report data
        """
        exam_results = ExamResult.objects.filter(
            exam_session__exam=exam,
            evaluation_complete=True
        )
        
        if not exam_results.exists():
            return {
                'error': 'No completed results found',
                'exam_info': {
                    'id': exam.id,
                    'title': exam.title,
                    'total_marks': float(exam.total_marks)
                }
            }
        
        # Basic statistics
        total_candidates = exam_results.count()
        shortlisted_count = exam_results.filter(is_shortlisted=True).count()
        
        # Score statistics
        score_stats = exam_results.aggregate(
            avg_score=Avg('total_score'),
            max_score=Max('total_score'),
            min_score=Min('total_score'),
            avg_percentage=Avg('percentage'),
            avg_mcq=Avg('mcq_score'),
            avg_descriptive=Avg('descriptive_score'),
            avg_coding=Avg('coding_score')
        )
        
        # Grade distribution
        grade_distribution = {}
        for grade_choice in ExamResult.GRADE_CHOICES:
            grade = grade_choice[0]
            count = exam_results.filter(grade=grade).count()
            grade_distribution[grade] = {
                'count': count,
                'percentage': (count / total_candidates * 100) if total_candidates > 0 else 0
            }
        
        # Question-wise analytics
        question_analytics = self._generate_question_analytics(exam)
        
        # Time analytics
        sessions = ExamSession.objects.filter(
            exam=exam,
            status__in=['submitted', 'auto_submitted']
        )
        
        time_stats = {
            'average_completion_time': 0,
            'fastest_completion': 0,
            'slowest_completion': 0
        }
        
        if sessions.exists():
            completion_times = []
            for session in sessions:
                if session.start_time and session.end_time:
                    duration = (session.end_time - session.start_time).total_seconds() / 60
                    completion_times.append(duration)
            
            if completion_times:
                time_stats = {
                    'average_completion_time': sum(completion_times) / len(completion_times),
                    'fastest_completion': min(completion_times),
                    'slowest_completion': max(completion_times)
                }
        
        return {
            'exam_info': {
                'id': exam.id,
                'title': exam.title,
                'description': exam.description,
                'total_marks': float(exam.total_marks),
                'duration_minutes': exam.duration_minutes,
                'created_by': exam.created_by.get_full_name(),
                'start_time': exam.start_time.isoformat(),
                'end_time': exam.end_time.isoformat()
            },
            'summary_statistics': {
                'total_candidates': total_candidates,
                'shortlisted_candidates': shortlisted_count,
                'shortlist_rate': (shortlisted_count / total_candidates * 100) if total_candidates > 0 else 0,
                'pass_rate': len([r for r in exam_results if r.percentage >= 50]),  # Assuming 50% is pass
                'average_score': float(score_stats['avg_score'] or 0),
                'highest_score': float(score_stats['max_score'] or 0),
                'lowest_score': float(score_stats['min_score'] or 0),
                'average_percentage': float(score_stats['avg_percentage'] or 0)
            },
            'score_breakdown': {
                'average_mcq_score': float(score_stats['avg_mcq'] or 0),
                'average_descriptive_score': float(score_stats['avg_descriptive'] or 0),
                'average_coding_score': float(score_stats['avg_coding'] or 0)
            },
            'grade_distribution': grade_distribution,
            'question_analytics': question_analytics,
            'time_analytics': time_stats,
            'generation_info': {
                'generated_at': timezone.now().isoformat(),
                'filters_applied': filters
            }
        }
    
    def _generate_shortlist_report(self, exam: Exam, filters: Dict) -> Dict:
        """
        Generate shortlisted candidates report.
        
        Args:
            exam: Exam instance
            filters: Filter parameters
            
        Returns:
            Dict with report data
        """
        shortlisted_results = ExamResult.objects.filter(
            exam_session__exam=exam,
            is_shortlisted=True,
            evaluation_complete=True
        ).select_related(
            'exam_session__candidate'
        ).order_by('shortlist_rank')
        
        shortlisted_candidates = []
        for result in shortlisted_results:
            candidate_data = {
                'rank': result.shortlist_rank,
                'candidate_id': result.exam_session.candidate.id,
                'username': result.exam_session.candidate.username,
                'full_name': result.exam_session.candidate.get_full_name(),
                'email': result.exam_session.candidate.email,
                'total_score': float(result.total_score),
                'percentage': float(result.percentage),
                'grade': result.grade,
                'mcq_score': float(result.mcq_score),
                'descriptive_score': float(result.descriptive_score),
                'coding_score': float(result.coding_score)
            }
            shortlisted_candidates.append(candidate_data)
        
        # Get shortlisting criteria if available
        criteria_info = {}
        try:
            criteria = exam.shortlist_criteria
            criteria_info = {
                'minimum_percentage': float(criteria.minimum_percentage),
                'minimum_total_score': float(criteria.minimum_total_score),
                'max_shortlisted_candidates': criteria.max_shortlisted_candidates,
                'shortlist_percentage': float(criteria.shortlist_percentage) if criteria.shortlist_percentage else None,
                'weights': {
                    'mcq_weight': float(criteria.mcq_weight),
                    'descriptive_weight': float(criteria.descriptive_weight),
                    'coding_weight': float(criteria.coding_weight)
                }
            }
        except:
            criteria_info = {'note': 'No shortlisting criteria defined'}
        
        return {
            'exam_info': {
                'id': exam.id,
                'title': exam.title,
                'total_marks': float(exam.total_marks)
            },
            'shortlisting_criteria': criteria_info,
            'shortlisted_candidates': shortlisted_candidates,
            'summary': {
                'total_shortlisted': len(shortlisted_candidates),
                'generated_at': timezone.now().isoformat()
            }
        }
    
    def _generate_analytics_report(self, exam: Exam, filters: Dict) -> Dict:
        """
        Generate detailed analytics report.
        
        Args:
            exam: Exam instance
            filters: Filter parameters
            
        Returns:
            Dict with report data
        """
        # Combine data from other report types
        summary_data = self._generate_exam_summary_report(exam, filters)
        question_analytics = self._generate_detailed_question_analytics(exam)
        candidate_performance = self._generate_candidate_performance_analytics(exam)
        
        return {
            'exam_summary': summary_data,
            'detailed_question_analytics': question_analytics,
            'candidate_performance_analytics': candidate_performance,
            'generation_info': {
                'generated_at': timezone.now().isoformat(),
                'report_type': 'comprehensive_analytics'
            }
        }
    
    def _get_question_scores(self, exam_session: ExamSession) -> List[Dict]:
        """Get question-wise scores for a candidate."""
        evaluations = AnswerEvaluation.objects.filter(
            answer__session=exam_session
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
                'percentage': (evaluation.points_awarded / evaluation.max_points * 100) if evaluation.max_points > 0 else 0,
                'is_correct': evaluation.is_correct
            })
        
        return question_scores
    
    def _generate_question_analytics(self, exam: Exam) -> List[Dict]:
        """Generate analytics for each question."""
        questions = Question.objects.filter(exam=exam, is_active=True).order_by('order')
        question_analytics = []
        
        for question in questions:
            evaluations = AnswerEvaluation.objects.filter(
                answer__question=question,
                answer__session__exam=exam
            )
            
            if evaluations.exists():
                stats = evaluations.aggregate(
                    avg_score=Avg('points_awarded'),
                    max_score=Max('points_awarded'),
                    min_score=Min('points_awarded'),
                    total_attempts=Count('id')
                )
                
                correct_count = evaluations.filter(is_correct=True).count()
                
                question_analytics.append({
                    'question_id': question.id,
                    'question_title': question.title,
                    'question_type': question.question_type,
                    'max_points': float(question.points),
                    'total_attempts': stats['total_attempts'],
                    'average_score': float(stats['avg_score'] or 0),
                    'highest_score': float(stats['max_score'] or 0),
                    'lowest_score': float(stats['min_score'] or 0),
                    'correct_answers': correct_count,
                    'accuracy_rate': (correct_count / stats['total_attempts'] * 100) if stats['total_attempts'] > 0 else 0
                })
        
        return question_analytics
    
    def _generate_detailed_question_analytics(self, exam: Exam) -> Dict:
        """Generate detailed question analytics."""
        # This would include more detailed analysis like difficulty analysis,
        # discrimination index, etc.
        basic_analytics = self._generate_question_analytics(exam)
        
        return {
            'question_statistics': basic_analytics,
            'difficulty_analysis': self._analyze_question_difficulty(exam),
            'performance_correlation': self._analyze_performance_correlation(exam)
        }
    
    def _analyze_question_difficulty(self, exam: Exam) -> List[Dict]:
        """Analyze question difficulty based on performance."""
        questions = Question.objects.filter(exam=exam, is_active=True)
        difficulty_analysis = []
        
        for question in questions:
            evaluations = AnswerEvaluation.objects.filter(
                answer__question=question,
                answer__session__exam=exam
            )
            
            if evaluations.exists():
                avg_percentage = evaluations.aggregate(
                    avg_pct=Avg('points_awarded')
                )['avg_pct']
                
                avg_percentage = (avg_percentage / question.points * 100) if avg_percentage and question.points > 0 else 0
                
                # Classify difficulty
                if avg_percentage >= 80:
                    difficulty = 'Easy'
                elif avg_percentage >= 60:
                    difficulty = 'Medium'
                elif avg_percentage >= 40:
                    difficulty = 'Hard'
                else:
                    difficulty = 'Very Hard'
                
                difficulty_analysis.append({
                    'question_id': question.id,
                    'question_title': question.title,
                    'average_percentage': float(avg_percentage),
                    'difficulty_level': difficulty,
                    'designed_difficulty': question.difficulty
                })
        
        return difficulty_analysis
    
    def _analyze_performance_correlation(self, exam: Exam) -> Dict:
        """Analyze correlation between different question types."""
        # Simplified correlation analysis
        exam_results = ExamResult.objects.filter(
            exam_session__exam=exam,
            evaluation_complete=True
        )
        
        if exam_results.count() < 2:
            return {'note': 'Insufficient data for correlation analysis'}
        
        # Calculate basic correlations
        correlations = {}
        
        # This is a simplified version - in practice, you'd use proper statistical methods
        mcq_scores = [float(r.mcq_score) for r in exam_results if r.mcq_score > 0]
        desc_scores = [float(r.descriptive_score) for r in exam_results if r.descriptive_score > 0]
        coding_scores = [float(r.coding_score) for r in exam_results if r.coding_score > 0]
        
        return {
            'mcq_descriptive_correlation': 'Moderate' if len(mcq_scores) > 0 and len(desc_scores) > 0 else 'N/A',
            'mcq_coding_correlation': 'Moderate' if len(mcq_scores) > 0 and len(coding_scores) > 0 else 'N/A',
            'descriptive_coding_correlation': 'Moderate' if len(desc_scores) > 0 and len(coding_scores) > 0 else 'N/A',
            'note': 'Simplified correlation analysis - detailed statistical analysis would require additional implementation'
        }
    
    def _generate_candidate_performance_analytics(self, exam: Exam) -> Dict:
        """Generate candidate performance analytics."""
        exam_results = ExamResult.objects.filter(
            exam_session__exam=exam,
            evaluation_complete=True
        )
        
        if not exam_results.exists():
            return {'note': 'No completed results available'}
        
        # Performance distribution
        score_ranges = {
            '90-100%': exam_results.filter(percentage__gte=90).count(),
            '80-89%': exam_results.filter(percentage__gte=80, percentage__lt=90).count(),
            '70-79%': exam_results.filter(percentage__gte=70, percentage__lt=80).count(),
            '60-69%': exam_results.filter(percentage__gte=60, percentage__lt=70).count(),
            '50-59%': exam_results.filter(percentage__gte=50, percentage__lt=60).count(),
            'Below 50%': exam_results.filter(percentage__lt=50).count()
        }
        
        return {
            'performance_distribution': score_ranges,
            'top_performers': self._get_top_performers(exam_results, 10),
            'improvement_areas': self._identify_improvement_areas(exam)
        }
    
    def _get_top_performers(self, exam_results, limit: int) -> List[Dict]:
        """Get top performing candidates."""
        top_results = exam_results.order_by('-total_score')[:limit]
        
        top_performers = []
        for result in top_results:
            top_performers.append({
                'candidate_name': result.exam_session.candidate.get_full_name(),
                'total_score': float(result.total_score),
                'percentage': float(result.percentage),
                'grade': result.grade
            })
        
        return top_performers
    
    def _identify_improvement_areas(self, exam: Exam) -> List[Dict]:
        """Identify areas where candidates struggled."""
        questions = Question.objects.filter(exam=exam, is_active=True)
        improvement_areas = []
        
        for question in questions:
            evaluations = AnswerEvaluation.objects.filter(
                answer__question=question,
                answer__session__exam=exam
            )
            
            if evaluations.exists():
                avg_score = evaluations.aggregate(avg=Avg('points_awarded'))['avg']
                avg_percentage = (avg_score / question.points * 100) if avg_score and question.points > 0 else 0
                
                if avg_percentage < 60:  # Consider below 60% as needing improvement
                    improvement_areas.append({
                        'question_title': question.title,
                        'question_type': question.question_type,
                        'average_percentage': float(avg_percentage),
                        'suggestion': f"Review {question.get_question_type_display()} concepts"
                    })
        
        return improvement_areas
    
    def _generate_report_file(self, report: EvaluationReport, report_data: Dict, format_type: str) -> Optional[str]:
        """
        Generate report file in specified format.
        
        Args:
            report: EvaluationReport instance
            report_data: Report data dict
            format_type: File format
            
        Returns:
            File path if successful, None otherwise
        """
        if format_type == 'csv':
            return self._generate_csv_file(report, report_data)
        elif format_type == 'excel':
            return self._generate_excel_file(report, report_data)
        elif format_type == 'pdf':
            return self._generate_pdf_file(report, report_data)
        
        return None
    
    def _generate_csv_file(self, report: EvaluationReport, report_data: Dict) -> str:
        """Generate CSV file."""
        # Create reports directory if it doesn't exist
        reports_dir = os.path.join(settings.MEDIA_ROOT, 'reports')
        os.makedirs(reports_dir, exist_ok=True)
        
        filename = f"report_{report.id}_{timezone.now().strftime('%Y%m%d_%H%M%S')}.csv"
        file_path = os.path.join(reports_dir, filename)
        
        with open(file_path, 'w', newline='', encoding='utf-8') as csvfile:
            if report.report_type == 'individual':
                self._write_individual_csv(csvfile, report_data)
            elif report.report_type == 'shortlist':
                self._write_shortlist_csv(csvfile, report_data)
            else:
                # For other types, write a simple JSON representation
                writer = csv.writer(csvfile)
                writer.writerow(['Report Data'])
                writer.writerow([json.dumps(report_data, indent=2)])
        
        return file_path
    
    def _write_individual_csv(self, csvfile, report_data: Dict):
        """Write individual results to CSV."""
        fieldnames = [
            'username', 'full_name', 'email', 'total_score', 'max_score',
            'percentage', 'grade', 'mcq_score', 'descriptive_score',
            'coding_score', 'is_shortlisted', 'shortlist_rank'
        ]
        
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        
        for candidate in report_data.get('candidates', []):
            row = {field: candidate.get(field, '') for field in fieldnames}
            writer.writerow(row)
    
    def _write_shortlist_csv(self, csvfile, report_data: Dict):
        """Write shortlist results to CSV."""
        fieldnames = [
            'rank', 'username', 'full_name', 'email', 'total_score',
            'percentage', 'grade', 'mcq_score', 'descriptive_score', 'coding_score'
        ]
        
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        
        for candidate in report_data.get('shortlisted_candidates', []):
            row = {field: candidate.get(field, '') for field in fieldnames}
            writer.writerow(row)
    
    def _generate_excel_file(self, report: EvaluationReport, report_data: Dict) -> str:
        """Generate Excel file (placeholder - would need openpyxl)."""
        # This would require openpyxl library
        # For now, generate CSV and rename to .xlsx
        csv_path = self._generate_csv_file(report, report_data)
        excel_path = csv_path.replace('.csv', '.xlsx')
        
        # In a real implementation, you would use openpyxl to create proper Excel files
        os.rename(csv_path, excel_path)
        return excel_path
    
    def _generate_pdf_file(self, report: EvaluationReport, report_data: Dict) -> str:
        """Generate PDF file (placeholder - would need reportlab)."""
        # This would require reportlab library
        # For now, create a simple text file
        reports_dir = os.path.join(settings.MEDIA_ROOT, 'reports')
        os.makedirs(reports_dir, exist_ok=True)
        
        filename = f"report_{report.id}_{timezone.now().strftime('%Y%m%d_%H%M%S')}.pdf"
        file_path = os.path.join(reports_dir, filename)
        
        # Simple text representation (in real implementation, use reportlab)
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(f"Report: {report.title}\n")
            f.write(f"Generated: {timezone.now()}\n\n")
            f.write(json.dumps(report_data, indent=2))
        
        return file_path

    def generate_exam_summary_report(self, exam: Exam, generated_by: User, format_type: str = 'json') -> EvaluationReport:
        """
        Public method to generate exam summary report.
        
        Args:
            exam: Exam instance
            generated_by: User generating the report
            format_type: Format type
            
        Returns:
            EvaluationReport instance
        """
        return self.generate_report(exam, 'exam_summary', format_type, generated_by)