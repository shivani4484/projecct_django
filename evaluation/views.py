"""
Evaluation views for the proctored exam platform.
"""

from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.shortcuts import get_object_or_404
from django.db.models import Q, Count, Avg, Sum
from django.utils import timezone
from django.http import HttpResponse, Http404
import json

from .models import (
    ExamResult, AnswerEvaluation, GradingQueue, 
    ShortlistCriteria, EvaluationReport
)
from .serializers import (
    ExamResultSerializer, AnswerEvaluationSerializer,
    GradingQueueSerializer, ShortlistCriteriaSerializer,
    EvaluationReportSerializer, ManualGradingSerializer
)
from .services import EvaluationService, AutoGradingService
from exams.models import ExamSession, Exam
from users.permissions import IsAdminOrExaminer, IsAdminUser


class ExamResultViewSet(viewsets.ReadOnlyModelViewSet):
    """
    ViewSet for exam results.
    """
    serializer_class = ExamResultSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        user = self.request.user
        
        if user.role == 'admin':
            return ExamResult.objects.all()
        elif user.role == 'examiner':
            # Examiners can see results for their exams
            return ExamResult.objects.filter(
                exam_session__exam__created_by=user
            )
        elif user.role == 'candidate':
            # Candidates can see their own results
            return ExamResult.objects.filter(
                exam_session__candidate=user
            )
        else:
            return ExamResult.objects.none()
    
    @action(detail=False, methods=['post'])
    def evaluate_session(self, request):
        """
        Trigger evaluation for a specific exam session.
        """
        if request.user.role not in ['examiner', 'admin']:
            return Response(
                {'error': 'Permission denied'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        session_id = request.data.get('session_id')
        if not session_id:
            return Response(
                {'error': 'session_id is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            exam_session = ExamSession.objects.get(id=session_id)
            
            # Check permissions
            if (request.user.role == 'examiner' and 
                exam_session.exam.created_by != request.user):
                return Response(
                    {'error': 'Permission denied'},
                    status=status.HTTP_403_FORBIDDEN
                )
            
            # Evaluate the session
            evaluation_service = EvaluationService()
            exam_result = evaluation_service.evaluate_exam_session(exam_session)
            
            serializer = self.get_serializer(exam_result)
            return Response(serializer.data)
            
        except ExamSession.DoesNotExist:
            return Response(
                {'error': 'Exam session not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @action(detail=False, methods=['post'])
    def bulk_evaluate(self, request):
        """
        Trigger evaluation for multiple exam sessions.
        """
        if request.user.role not in ['examiner', 'admin']:
            return Response(
                {'error': 'Permission denied'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        exam_id = request.data.get('exam_id')
        if not exam_id:
            return Response(
                {'error': 'exam_id is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            exam = Exam.objects.get(id=exam_id)
            
            # Check permissions
            if (request.user.role == 'examiner' and 
                exam.created_by != request.user):
                return Response(
                    {'error': 'Permission denied'},
                    status=status.HTTP_403_FORBIDDEN
                )
            
            # Get submitted sessions
            sessions = ExamSession.objects.filter(
                exam=exam,
                status__in=['submitted', 'auto_submitted']
            )
            
            evaluation_service = EvaluationService()
            results = []
            
            for session in sessions:
                try:
                    exam_result = evaluation_service.evaluate_exam_session(session)
                    results.append({
                        'session_id': session.id,
                        'candidate': session.candidate.username,
                        'status': 'success',
                        'result_id': exam_result.id
                    })
                except Exception as e:
                    results.append({
                        'session_id': session.id,
                        'candidate': session.candidate.username,
                        'status': 'error',
                        'error': str(e)
                    })
            
            return Response({
                'message': f'Evaluated {len(results)} sessions',
                'results': results
            })
            
        except Exam.DoesNotExist:
            return Response(
                {'error': 'Exam not found'},
                status=status.HTTP_404_NOT_FOUND
            )


class AnswerEvaluationViewSet(viewsets.ModelViewSet):
    """
    ViewSet for answer evaluations.
    """
    serializer_class = AnswerEvaluationSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        user = self.request.user
        
        if user.role == 'admin':
            return AnswerEvaluation.objects.all()
        elif user.role == 'examiner':
            # Examiners can see evaluations for their exams
            return AnswerEvaluation.objects.filter(
                answer__session__exam__created_by=user
            )
        else:
            return AnswerEvaluation.objects.none()
    
    @action(detail=True, methods=['post'])
    def manual_grade(self, request, pk=None):
        """
        Manually grade an answer evaluation.
        """
        if request.user.role not in ['examiner', 'admin']:
            return Response(
                {'error': 'Permission denied'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        evaluation = self.get_object()
        serializer = ManualGradingSerializer(data=request.data)
        
        if serializer.is_valid():
            points_awarded = serializer.validated_data['points_awarded']
            feedback = serializer.validated_data.get('feedback', '')
            rubric_scores = serializer.validated_data.get('rubric_scores', {})
            
            # Mark as manually graded
            evaluation.mark_manually_graded(
                points_awarded=points_awarded,
                grader=request.user,
                feedback=feedback,
                rubric_scores=rubric_scores
            )
            
            # Update grading queue if exists
            if hasattr(evaluation, 'grading_queue_item'):
                queue_item = evaluation.grading_queue_item
                if queue_item.status == 'in_progress':
                    queue_item.complete_grading()
            
            # Update exam result
            exam_result = evaluation.answer.session.result
            exam_result.update_scores()
            
            return Response({
                'message': 'Answer graded successfully',
                'evaluation': self.get_serializer(evaluation).data
            })
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=False, methods=['get'])
    def pending_manual_grading(self, request):
        """
        Get answers pending manual grading.
        """
        if request.user.role not in ['examiner', 'admin']:
            return Response(
                {'error': 'Permission denied'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        queryset = self.get_queryset().filter(
            evaluation_status='pending',
            answer__question__question_type='descriptive'
        )
        
        # Filter by exam if specified
        exam_id = request.query_params.get('exam_id')
        if exam_id:
            queryset = queryset.filter(answer__session__exam_id=exam_id)
        
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)


class GradingQueueViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing grading queue.
    """
    serializer_class = GradingQueueSerializer
    permission_classes = [IsAdminOrExaminer]
    
    def get_queryset(self):
        user = self.request.user
        
        if user.role == 'admin':
            return GradingQueue.objects.all()
        elif user.role == 'examiner':
            # Examiners can see queue items for their exams or assigned to them
            return GradingQueue.objects.filter(
                Q(answer_evaluation__answer__session__exam__created_by=user) |
                Q(assigned_to=user)
            )
        else:
            return GradingQueue.objects.none()
    
    @action(detail=True, methods=['post'])
    def assign_to_me(self, request, pk=None):
        """
        Assign grading queue item to current user.
        """
        queue_item = self.get_object()
        
        if queue_item.status != 'pending':
            return Response(
                {'error': 'Can only assign pending items'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        queue_item.assign_to_grader(request.user)
        
        serializer = self.get_serializer(queue_item)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    def start_grading(self, request, pk=None):
        """
        Start grading a queue item.
        """
        queue_item = self.get_object()
        
        if queue_item.assigned_to != request.user:
            return Response(
                {'error': 'Can only start grading items assigned to you'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        try:
            queue_item.start_grading()
            serializer = self.get_serializer(queue_item)
            return Response(serializer.data)
        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )
    
    @action(detail=False, methods=['get'])
    def my_assignments(self, request):
        """
        Get grading assignments for current user.
        """
        queryset = self.get_queryset().filter(assigned_to=request.user)
        
        # Filter by status if specified
        status_filter = request.query_params.get('status')
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)
    
    @action(detail=False, methods=['get'])
    def statistics(self, request):
        """
        Get grading queue statistics.
        """
        queryset = self.get_queryset()
        
        stats = {
            'total_items': queryset.count(),
            'pending': queryset.filter(status='pending').count(),
            'assigned': queryset.filter(status='assigned').count(),
            'in_progress': queryset.filter(status='in_progress').count(),
            'completed': queryset.filter(status='completed').count(),
            'overdue': queryset.filter(
                due_date__lt=timezone.now(),
                status__in=['assigned', 'in_progress']
            ).count()
        }
        
        return Response(stats)


class ShortlistCriteriaViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing shortlist criteria.
    """
    serializer_class = ShortlistCriteriaSerializer
    permission_classes = [IsAdminOrExaminer]
    
    def get_queryset(self):
        user = self.request.user
        
        if user.role == 'admin':
            return ShortlistCriteria.objects.all()
        elif user.role == 'examiner':
            # Examiners can manage criteria for their exams
            return ShortlistCriteria.objects.filter(exam__created_by=user)
        else:
            return ShortlistCriteria.objects.none()
    
    @action(detail=True, methods=['post'])
    def apply_shortlisting(self, request, pk=None):
        """
        Apply shortlisting criteria to exam results.
        """
        criteria = self.get_object()
        
        # Get all results for this exam
        exam_results = ExamResult.objects.filter(
            exam_session__exam=criteria.exam,
            evaluation_complete=True
        )
        
        shortlisted_count = 0
        total_candidates = exam_results.count()
        
        # Reset existing shortlist status
        exam_results.update(is_shortlisted=False, shortlist_rank=None)
        
        # Apply criteria and rank candidates
        eligible_results = []
        
        for result in exam_results:
            meets_criteria, reason = criteria.meets_criteria(result)
            if meets_criteria:
                eligible_results.append(result)
        
        # Sort by total score (descending)
        eligible_results.sort(key=lambda x: x.total_score, reverse=True)
        
        # Apply quantity limits
        max_candidates = None
        
        if criteria.max_shortlisted_candidates:
            max_candidates = criteria.max_shortlisted_candidates
        
        if criteria.shortlist_percentage:
            percentage_limit = int((criteria.shortlist_percentage / 100) * total_candidates)
            if max_candidates:
                max_candidates = min(max_candidates, percentage_limit)
            else:
                max_candidates = percentage_limit
        
        # Shortlist candidates
        shortlisted_results = eligible_results
        if max_candidates:
            shortlisted_results = eligible_results[:max_candidates]
        
        for rank, result in enumerate(shortlisted_results, 1):
            result.is_shortlisted = True
            result.shortlist_rank = rank
            result.save()
            shortlisted_count += 1
        
        return Response({
            'message': 'Shortlisting applied successfully',
            'total_candidates': total_candidates,
            'eligible_candidates': len(eligible_results),
            'shortlisted_candidates': shortlisted_count,
            'criteria_applied': self.get_serializer(criteria).data
        })


class EvaluationReportViewSet(viewsets.ModelViewSet):
    """
    ViewSet for evaluation reports.
    """
    serializer_class = EvaluationReportSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        user = self.request.user
        
        if user.role == 'admin':
            return EvaluationReport.objects.all()
        elif user.role == 'examiner':
            # Examiners can see reports for their exams
            return EvaluationReport.objects.filter(exam__created_by=user)
        else:
            return EvaluationReport.objects.none()
    
    @action(detail=True, methods=['get'])
    def download(self, request, pk=None):
        """
        Download a generated report file.
        """
        report = self.get_object()
        
        if not report.file_path:
            return Response(
                {'error': 'Report file not available'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        try:
            # In a real implementation, this would serve the actual file
            # For now, return the report data as JSON
            report.increment_download_count()
            
            response_data = {
                'report_id': report.id,
                'title': report.title,
                'format': report.format,
                'generated_at': report.generated_at,
                'data': report.report_data
            }
            
            if report.format == 'json':
                return Response(response_data)
            else:
                # For other formats, return as file download
                response = HttpResponse(
                    json.dumps(response_data, indent=2),
                    content_type='application/json'
                )
                response['Content-Disposition'] = f'attachment; filename="{report.title}.json"'
                return response
                
        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @action(detail=False, methods=['post'])
    def generate_exam_summary(self, request):
        """
        Generate exam summary report.
        """
        from .report_service import ReportGenerationService
        
        exam_id = request.data.get('exam_id')
        format_type = request.data.get('format', 'json')
        
        if not exam_id:
            return Response(
                {'error': 'exam_id is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            exam = Exam.objects.get(id=exam_id)
            
            # Check permissions
            if (request.user.role == 'examiner' and 
                exam.created_by != request.user):
                return Response(
                    {'error': 'Permission denied'},
                    status=status.HTTP_403_FORBIDDEN
                )
            
            report_service = ReportGenerationService()
            report = report_service.generate_exam_summary_report(
                exam, request.user, format_type
            )
            
            serializer = self.get_serializer(report)
            return Response(serializer.data)
            
        except Exam.DoesNotExist:
            return Response(
                {'error': 'Exam not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )