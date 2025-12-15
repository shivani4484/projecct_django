"""
Grading queue management service.
"""

from django.db import transaction
from django.utils import timezone
from django.db.models import Q, Count, Avg
from django.contrib.auth import get_user_model
from typing import List, Dict, Optional
import logging

from .models import GradingQueue, AnswerEvaluation
from exams.models import ExamSession, Answer

User = get_user_model()
logger = logging.getLogger(__name__)


class GradingQueueService:
    """
    Service for managing the manual grading queue workflow.
    """
    
    def __init__(self):
        self.priority_weights = {
            'urgent': 4,
            'high': 3,
            'normal': 2,
            'low': 1
        }
    
    def add_to_queue(self, answer_evaluation: AnswerEvaluation, priority: str = 'normal') -> GradingQueue:
        """
        Add an answer evaluation to the grading queue.
        
        Args:
            answer_evaluation: AnswerEvaluation instance
            priority: Priority level ('low', 'normal', 'high', 'urgent')
            
        Returns:
            GradingQueue instance
        """
        if hasattr(answer_evaluation, 'grading_queue_item'):
            logger.warning(f"Answer evaluation {answer_evaluation.id} already in queue")
            return answer_evaluation.grading_queue_item
        
        # Calculate estimated grading time based on question type and content
        estimated_time = self._calculate_estimated_grading_time(answer_evaluation)
        
        queue_item = GradingQueue.objects.create(
            answer_evaluation=answer_evaluation,
            priority=priority,
            estimated_grading_time=estimated_time
        )
        
        logger.info(f"Added answer evaluation {answer_evaluation.id} to grading queue with priority {priority}")
        return queue_item
    
    def _calculate_estimated_grading_time(self, answer_evaluation: AnswerEvaluation) -> int:
        """
        Calculate estimated grading time in seconds.
        
        Args:
            answer_evaluation: AnswerEvaluation instance
            
        Returns:
            Estimated time in seconds
        """
        answer = answer_evaluation.answer
        question_type = answer.question.question_type
        
        base_times = {
            'descriptive': 300,  # 5 minutes
            'coding': 600,       # 10 minutes
        }
        
        base_time = base_times.get(question_type, 300)
        
        # Adjust based on content length
        if question_type == 'descriptive' and answer.answer_text:
            word_count = len(answer.answer_text.split())
            # Add 30 seconds per 100 words
            base_time += (word_count // 100) * 30
        
        elif question_type == 'coding' and answer.code_answer:
            line_count = len(answer.code_answer.split('\n'))
            # Add 15 seconds per 10 lines of code
            base_time += (line_count // 10) * 15
        
        return min(base_time, 1800)  # Cap at 30 minutes
    
    def assign_next_item(self, grader: User, exam_id: Optional[int] = None) -> Optional[GradingQueue]:
        """
        Assign the next available queue item to a grader.
        
        Args:
            grader: User to assign the item to
            exam_id: Optional exam ID to filter by
            
        Returns:
            GradingQueue instance if assigned, None if no items available
        """
        # Build query for available items
        query = Q(status='pending')
        
        if exam_id:
            query &= Q(answer_evaluation__answer__session__exam_id=exam_id)
        
        # Get next item by priority and creation time
        queue_item = GradingQueue.objects.filter(query).order_by(
            '-priority',  # Higher priority first
            'created_at'  # Older items first within same priority
        ).first()
        
        if queue_item:
            # Calculate due date (24 hours from now by default)
            due_date = timezone.now() + timezone.timedelta(hours=24)
            
            queue_item.assign_to_grader(grader, due_date)
            logger.info(f"Assigned queue item {queue_item.id} to grader {grader.username}")
            
            return queue_item
        
        return None
    
    def auto_assign_items(self, exam_id: Optional[int] = None) -> Dict:
        """
        Automatically assign queue items to available graders.
        
        Args:
            exam_id: Optional exam ID to filter by
            
        Returns:
            Dict with assignment results
        """
        # Get available graders (examiners and admins)
        available_graders = User.objects.filter(
            role__in=['examiner', 'admin'],
            is_active=True
        )
        
        if exam_id:
            # For specific exam, prefer the exam creator
            try:
                from exams.models import Exam
                exam = Exam.objects.get(id=exam_id)
                if exam.created_by in available_graders:
                    # Put exam creator first in the list
                    available_graders = list(available_graders)
                    available_graders.remove(exam.created_by)
                    available_graders.insert(0, exam.created_by)
            except:
                pass
        
        # Get current workload for each grader
        grader_workloads = {}
        for grader in available_graders:
            workload = GradingQueue.objects.filter(
                assigned_to=grader,
                status__in=['assigned', 'in_progress']
            ).count()
            grader_workloads[grader.id] = workload
        
        # Sort graders by workload (ascending)
        sorted_graders = sorted(
            available_graders,
            key=lambda g: grader_workloads[g.id]
        )
        
        assignments = []
        grader_index = 0
        
        # Get pending items
        query = Q(status='pending')
        if exam_id:
            query &= Q(answer_evaluation__answer__session__exam_id=exam_id)
        
        pending_items = GradingQueue.objects.filter(query).order_by(
            '-priority', 'created_at'
        )
        
        for item in pending_items:
            if not sorted_graders:
                break
            
            grader = sorted_graders[grader_index % len(sorted_graders)]
            
            try:
                due_date = timezone.now() + timezone.timedelta(hours=24)
                item.assign_to_grader(grader, due_date)
                
                assignments.append({
                    'queue_item_id': item.id,
                    'grader_id': grader.id,
                    'grader_name': grader.get_full_name(),
                    'status': 'success'
                })
                
                # Update workload tracking
                grader_workloads[grader.id] += 1
                
            except Exception as e:
                assignments.append({
                    'queue_item_id': item.id,
                    'grader_id': grader.id,
                    'status': 'error',
                    'error': str(e)
                })
            
            grader_index += 1
        
        return {
            'total_assigned': len([a for a in assignments if a['status'] == 'success']),
            'total_errors': len([a for a in assignments if a['status'] == 'error']),
            'assignments': assignments
        }
    
    def get_grader_workload(self, grader: User) -> Dict:
        """
        Get workload statistics for a grader.
        
        Args:
            grader: User instance
            
        Returns:
            Dict with workload statistics
        """
        queue_items = GradingQueue.objects.filter(assigned_to=grader)
        
        stats = {
            'total_assigned': queue_items.count(),
            'pending': queue_items.filter(status='assigned').count(),
            'in_progress': queue_items.filter(status='in_progress').count(),
            'completed': queue_items.filter(status='completed').count(),
            'overdue': queue_items.filter(
                due_date__lt=timezone.now(),
                status__in=['assigned', 'in_progress']
            ).count(),
            'average_grading_time': 0,
            'estimated_remaining_time': 0
        }
        
        # Calculate average grading time for completed items
        completed_items = queue_items.filter(
            status='completed',
            actual_grading_time__isnull=False
        )
        
        if completed_items.exists():
            avg_time = completed_items.aggregate(
                avg=Avg('actual_grading_time')
            )['avg']
            stats['average_grading_time'] = int(avg_time) if avg_time else 0
        
        # Calculate estimated remaining time
        pending_items = queue_items.filter(status__in=['assigned', 'in_progress'])
        total_estimated = pending_items.aggregate(
            total=Count('estimated_grading_time')
        )['total'] or 0
        
        stats['estimated_remaining_time'] = total_estimated
        
        return stats
    
    def get_queue_statistics(self, exam_id: Optional[int] = None) -> Dict:
        """
        Get overall queue statistics.
        
        Args:
            exam_id: Optional exam ID to filter by
            
        Returns:
            Dict with queue statistics
        """
        query = Q()
        if exam_id:
            query &= Q(answer_evaluation__answer__session__exam_id=exam_id)
        
        queue_items = GradingQueue.objects.filter(query)
        
        stats = {
            'total_items': queue_items.count(),
            'pending': queue_items.filter(status='pending').count(),
            'assigned': queue_items.filter(status='assigned').count(),
            'in_progress': queue_items.filter(status='in_progress').count(),
            'completed': queue_items.filter(status='completed').count(),
            'overdue': queue_items.filter(
                due_date__lt=timezone.now(),
                status__in=['assigned', 'in_progress']
            ).count(),
            'average_completion_time': 0,
            'priority_distribution': {}
        }
        
        # Calculate average completion time
        completed_items = queue_items.filter(
            status='completed',
            actual_grading_time__isnull=False
        )
        
        if completed_items.exists():
            avg_time = completed_items.aggregate(
                avg=Avg('actual_grading_time')
            )['avg']
            stats['average_completion_time'] = int(avg_time) if avg_time else 0
        
        # Priority distribution
        for priority in ['low', 'normal', 'high', 'urgent']:
            count = queue_items.filter(priority=priority).count()
            stats['priority_distribution'][priority] = count
        
        return stats
    
    def escalate_overdue_items(self) -> Dict:
        """
        Escalate overdue grading items by increasing priority.
        
        Returns:
            Dict with escalation results
        """
        overdue_items = GradingQueue.objects.filter(
            due_date__lt=timezone.now(),
            status__in=['assigned', 'in_progress']
        )
        
        escalated_count = 0
        
        for item in overdue_items:
            # Escalate priority
            if item.priority == 'low':
                item.priority = 'normal'
            elif item.priority == 'normal':
                item.priority = 'high'
            elif item.priority == 'high':
                item.priority = 'urgent'
            # 'urgent' stays urgent
            
            item.save()
            escalated_count += 1
            
            logger.warning(
                f"Escalated overdue queue item {item.id} to priority {item.priority}"
            )
        
        return {
            'escalated_count': escalated_count,
            'total_overdue': overdue_items.count()
        }
    
    def reassign_abandoned_items(self, hours_threshold: int = 48) -> Dict:
        """
        Reassign items that have been assigned but not started for too long.
        
        Args:
            hours_threshold: Hours after which to consider an item abandoned
            
        Returns:
            Dict with reassignment results
        """
        threshold_time = timezone.now() - timezone.timedelta(hours=hours_threshold)
        
        abandoned_items = GradingQueue.objects.filter(
            status='assigned',
            assigned_at__lt=threshold_time
        )
        
        reassigned_count = 0
        
        for item in abandoned_items:
            # Reset assignment
            item.assigned_to = None
            item.assigned_at = None
            item.status = 'pending'
            item.priority = 'high'  # Increase priority for reassignment
            item.save()
            
            reassigned_count += 1
            
            logger.info(f"Reassigned abandoned queue item {item.id}")
        
        return {
            'reassigned_count': reassigned_count,
            'total_abandoned': abandoned_items.count()
        }
    
    def bulk_queue_exam_answers(self, exam_session: ExamSession) -> Dict:
        """
        Add all descriptive answers from an exam session to the grading queue.
        
        Args:
            exam_session: ExamSession instance
            
        Returns:
            Dict with queuing results
        """
        descriptive_answers = Answer.objects.filter(
            session=exam_session,
            question__question_type='descriptive'
        ).select_related('question')
        
        queued_count = 0
        skipped_count = 0
        
        with transaction.atomic():
            for answer in descriptive_answers:
                # Create answer evaluation if not exists
                evaluation, created = AnswerEvaluation.objects.get_or_create(
                    answer=answer,
                    defaults={
                        'max_points': answer.question.points,
                        'evaluation_status': 'pending'
                    }
                )
                
                # Add to queue if not already there
                if not hasattr(evaluation, 'grading_queue_item'):
                    # Determine priority based on exam urgency
                    priority = 'normal'
                    if exam_session.exam.end_time < timezone.now() + timezone.timedelta(days=1):
                        priority = 'high'  # Urgent if exam ended recently
                    
                    self.add_to_queue(evaluation, priority)
                    queued_count += 1
                else:
                    skipped_count += 1
        
        return {
            'queued_count': queued_count,
            'skipped_count': skipped_count,
            'total_descriptive_answers': descriptive_answers.count()
        }