"""
Shortlisting engine for candidate selection based on weighted scoring.
"""

from django.db import transaction
from django.db.models import Q, Count, Avg, Max, Min
from django.utils import timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Dict, Tuple, Optional
import logging

from .models import ExamResult, ShortlistCriteria, AnswerEvaluation
from exams.models import Exam, ExamSession

logger = logging.getLogger(__name__)


class WeightedScoringEngine:
    """
    Engine for calculating weighted scores based on question types.
    """
    
    def __init__(self):
        self.default_weights = {
            'mcq': Decimal('1.0'),
            'descriptive': Decimal('1.0'),
            'coding': Decimal('1.0')
        }
    
    def calculate_weighted_score(
        self,
        mcq_score: Decimal,
        descriptive_score: Decimal,
        coding_score: Decimal,
        weights: Optional[Dict[str, Decimal]] = None
    ) -> Decimal:
        """
        Calculate weighted total score.
        
        Args:
            mcq_score: Score from MCQ questions
            descriptive_score: Score from descriptive questions
            coding_score: Score from coding questions
            weights: Optional custom weights dict
            
        Returns:
            Weighted total score
        """
        if weights is None:
            weights = self.default_weights
        
        weighted_score = (
            (mcq_score * weights.get('mcq', Decimal('1.0'))) +
            (descriptive_score * weights.get('descriptive', Decimal('1.0'))) +
            (coding_score * weights.get('coding', Decimal('1.0')))
        )
        
        return weighted_score.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    
    def normalize_scores(self, exam_results: List[ExamResult]) -> Dict:
        """
        Normalize scores across all candidates for fair comparison.
        
        Args:
            exam_results: List of ExamResult instances
            
        Returns:
            Dict with normalization statistics and updated results
        """
        if not exam_results:
            return {'normalized_count': 0, 'statistics': {}}
        
        # Calculate statistics for each score type
        mcq_scores = [r.mcq_score for r in exam_results if r.mcq_score > 0]
        descriptive_scores = [r.descriptive_score for r in exam_results if r.descriptive_score > 0]
        coding_scores = [r.coding_score for r in exam_results if r.coding_score > 0]
        
        statistics = {
            'mcq': self._calculate_score_stats(mcq_scores),
            'descriptive': self._calculate_score_stats(descriptive_scores),
            'coding': self._calculate_score_stats(coding_scores)
        }
        
        # Apply normalization (z-score normalization)
        normalized_count = 0
        
        for result in exam_results:
            normalized_scores = {}
            
            # Normalize MCQ scores
            if statistics['mcq']['std'] > 0:
                normalized_scores['mcq'] = (
                    (result.mcq_score - statistics['mcq']['mean']) / statistics['mcq']['std']
                )
            else:
                normalized_scores['mcq'] = Decimal('0')
            
            # Normalize descriptive scores
            if statistics['descriptive']['std'] > 0:
                normalized_scores['descriptive'] = (
                    (result.descriptive_score - statistics['descriptive']['mean']) / statistics['descriptive']['std']
                )
            else:
                normalized_scores['descriptive'] = Decimal('0')
            
            # Normalize coding scores
            if statistics['coding']['std'] > 0:
                normalized_scores['coding'] = (
                    (result.coding_score - statistics['coding']['mean']) / statistics['coding']['std']
                )
            else:
                normalized_scores['coding'] = Decimal('0')
            
            # Store normalized scores (could be added to model if needed)
            result._normalized_scores = normalized_scores
            normalized_count += 1
        
        return {
            'normalized_count': normalized_count,
            'statistics': statistics
        }
    
    def _calculate_score_stats(self, scores: List[Decimal]) -> Dict:
        """
        Calculate statistical measures for a list of scores.
        
        Args:
            scores: List of Decimal scores
            
        Returns:
            Dict with statistical measures
        """
        if not scores:
            return {
                'count': 0,
                'mean': Decimal('0'),
                'std': Decimal('0'),
                'min': Decimal('0'),
                'max': Decimal('0')
            }
        
        count = len(scores)
        mean = sum(scores) / count
        
        # Calculate standard deviation
        variance = sum((score - mean) ** 2 for score in scores) / count
        std = variance.sqrt() if variance > 0 else Decimal('0')
        
        return {
            'count': count,
            'mean': mean.quantize(Decimal('0.01')),
            'std': std.quantize(Decimal('0.01')),
            'min': min(scores),
            'max': max(scores)
        }


class ShortlistingEngine:
    """
    Main engine for candidate shortlisting based on various criteria.
    """
    
    def __init__(self):
        self.scoring_engine = WeightedScoringEngine()
    
    def apply_shortlisting(self, exam: Exam, criteria: Optional[ShortlistCriteria] = None) -> Dict:
        """
        Apply shortlisting to all candidates for an exam.
        
        Args:
            exam: Exam instance
            criteria: Optional custom criteria (uses exam's criteria if not provided)
            
        Returns:
            Dict with shortlisting results
        """
        if criteria is None:
            try:
                criteria = exam.shortlist_criteria
            except ShortlistCriteria.DoesNotExist:
                return {
                    'error': 'No shortlisting criteria defined for this exam',
                    'shortlisted_count': 0
                }
        
        # Get all completed exam results
        exam_results = ExamResult.objects.filter(
            exam_session__exam=exam,
            evaluation_complete=True
        ).select_related('exam_session__candidate')
        
        if not exam_results.exists():
            return {
                'error': 'No completed exam results found',
                'shortlisted_count': 0
            }
        
        results_list = list(exam_results)
        
        # Apply weighted scoring if custom weights are defined
        if (criteria.mcq_weight != 1 or 
            criteria.descriptive_weight != 1 or 
            criteria.coding_weight != 1):
            self._apply_weighted_scoring(results_list, criteria)
        
        # Filter candidates based on criteria
        eligible_candidates = self._filter_by_criteria(results_list, criteria)
        
        # Rank candidates
        ranked_candidates = self._rank_candidates(eligible_candidates, criteria)
        
        # Apply quantity limits
        shortlisted_candidates = self._apply_quantity_limits(ranked_candidates, criteria)
        
        # Update database
        shortlisted_count = self._update_shortlist_status(exam_results, shortlisted_candidates)
        
        return {
            'total_candidates': len(results_list),
            'eligible_candidates': len(eligible_candidates),
            'shortlisted_count': shortlisted_count,
            'criteria_applied': {
                'minimum_percentage': float(criteria.minimum_percentage),
                'minimum_total_score': float(criteria.minimum_total_score),
                'weights': {
                    'mcq': float(criteria.mcq_weight),
                    'descriptive': float(criteria.descriptive_weight),
                    'coding': float(criteria.coding_weight)
                }
            }
        }
    
    def _apply_weighted_scoring(self, exam_results: List[ExamResult], criteria: ShortlistCriteria):
        """
        Apply weighted scoring to exam results.
        
        Args:
            exam_results: List of ExamResult instances
            criteria: ShortlistCriteria instance
        """
        weights = {
            'mcq': criteria.mcq_weight,
            'descriptive': criteria.descriptive_weight,
            'coding': criteria.coding_weight
        }
        
        for result in exam_results:
            weighted_score = self.scoring_engine.calculate_weighted_score(
                result.mcq_score,
                result.descriptive_score,
                result.coding_score,
                weights
            )
            
            # Store weighted score (update the total_score with weighted value)
            result.total_score = weighted_score
            result.calculate_percentage()
            result.calculate_grade()
    
    def _filter_by_criteria(self, exam_results: List[ExamResult], criteria: ShortlistCriteria) -> List[ExamResult]:
        """
        Filter candidates based on shortlisting criteria.
        
        Args:
            exam_results: List of ExamResult instances
            criteria: ShortlistCriteria instance
            
        Returns:
            List of eligible ExamResult instances
        """
        eligible_candidates = []
        
        for result in exam_results:
            meets_criteria, reason = criteria.meets_criteria(result)
            
            if meets_criteria:
                eligible_candidates.append(result)
            else:
                logger.debug(f"Candidate {result.exam_session.candidate.username} excluded: {reason}")
        
        return eligible_candidates
    
    def _rank_candidates(self, exam_results: List[ExamResult], criteria: ShortlistCriteria) -> List[ExamResult]:
        """
        Rank candidates based on their scores.
        
        Args:
            exam_results: List of ExamResult instances
            criteria: ShortlistCriteria instance
            
        Returns:
            List of ranked ExamResult instances
        """
        # Primary sort: total score (descending)
        # Secondary sort: percentage (descending)
        # Tertiary sort: time spent (ascending - faster completion is better)
        
        def sort_key(result):
            time_spent = result.exam_session.elapsed_seconds
            return (
                -float(result.total_score),  # Higher score first
                -float(result.percentage),   # Higher percentage first
                time_spent                   # Lower time first
            )
        
        return sorted(exam_results, key=sort_key)
    
    def _apply_quantity_limits(self, ranked_candidates: List[ExamResult], criteria: ShortlistCriteria) -> List[ExamResult]:
        """
        Apply quantity limits to shortlisted candidates.
        
        Args:
            ranked_candidates: List of ranked ExamResult instances
            criteria: ShortlistCriteria instance
            
        Returns:
            List of shortlisted ExamResult instances
        """
        total_candidates = len(ranked_candidates)
        max_candidates = None
        
        # Apply maximum number limit
        if criteria.max_shortlisted_candidates:
            max_candidates = criteria.max_shortlisted_candidates
        
        # Apply percentage limit
        if criteria.shortlist_percentage:
            percentage_limit = int((criteria.shortlist_percentage / 100) * total_candidates)
            if max_candidates:
                max_candidates = min(max_candidates, percentage_limit)
            else:
                max_candidates = percentage_limit
        
        # Return limited list
        if max_candidates:
            return ranked_candidates[:max_candidates]
        
        return ranked_candidates
    
    def _update_shortlist_status(self, all_results: List[ExamResult], shortlisted_results: List[ExamResult]) -> int:
        """
        Update shortlist status in database.
        
        Args:
            all_results: All ExamResult instances
            shortlisted_results: Shortlisted ExamResult instances
            
        Returns:
            Number of shortlisted candidates
        """
        shortlisted_ids = {result.id for result in shortlisted_results}
        
        with transaction.atomic():
            # Reset all shortlist statuses
            ExamResult.objects.filter(
                id__in=[r.id for r in all_results]
            ).update(is_shortlisted=False, shortlist_rank=None)
            
            # Update shortlisted candidates
            for rank, result in enumerate(shortlisted_results, 1):
                result.is_shortlisted = True
                result.shortlist_rank = rank
                result.save(update_fields=['is_shortlisted', 'shortlist_rank'])
        
        return len(shortlisted_results)
    
    def get_shortlisting_analytics(self, exam: Exam) -> Dict:
        """
        Get analytics for shortlisting results.
        
        Args:
            exam: Exam instance
            
        Returns:
            Dict with analytics data
        """
        exam_results = ExamResult.objects.filter(
            exam_session__exam=exam,
            evaluation_complete=True
        )
        
        if not exam_results.exists():
            return {'error': 'No completed results found'}
        
        total_candidates = exam_results.count()
        shortlisted_candidates = exam_results.filter(is_shortlisted=True).count()
        
        # Score statistics
        score_stats = exam_results.aggregate(
            avg_score=Avg('total_score'),
            max_score=Max('total_score'),
            min_score=Min('total_score'),
            avg_percentage=Avg('percentage')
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
        
        # Shortlist statistics
        if shortlisted_candidates > 0:
            shortlisted_results = exam_results.filter(is_shortlisted=True)
            shortlist_stats = shortlisted_results.aggregate(
                avg_score=Avg('total_score'),
                min_score=Min('total_score'),
                avg_percentage=Avg('percentage')
            )
        else:
            shortlist_stats = {
                'avg_score': 0,
                'min_score': 0,
                'avg_percentage': 0
            }
        
        return {
            'total_candidates': total_candidates,
            'shortlisted_candidates': shortlisted_candidates,
            'shortlist_rate': (shortlisted_candidates / total_candidates * 100) if total_candidates > 0 else 0,
            'score_statistics': {
                'average_score': float(score_stats['avg_score'] or 0),
                'highest_score': float(score_stats['max_score'] or 0),
                'lowest_score': float(score_stats['min_score'] or 0),
                'average_percentage': float(score_stats['avg_percentage'] or 0)
            },
            'shortlist_statistics': {
                'average_score': float(shortlist_stats['avg_score'] or 0),
                'minimum_score': float(shortlist_stats['min_score'] or 0),
                'average_percentage': float(shortlist_stats['avg_percentage'] or 0)
            },
            'grade_distribution': grade_distribution
        }
    
    def simulate_shortlisting(self, exam: Exam, test_criteria: Dict) -> Dict:
        """
        Simulate shortlisting with different criteria without saving to database.
        
        Args:
            exam: Exam instance
            test_criteria: Dict with test criteria parameters
            
        Returns:
            Dict with simulation results
        """
        # Create temporary criteria object
        temp_criteria = ShortlistCriteria(
            exam=exam,
            minimum_percentage=Decimal(str(test_criteria.get('minimum_percentage', 0))),
            minimum_total_score=Decimal(str(test_criteria.get('minimum_total_score', 0))),
            mcq_weight=Decimal(str(test_criteria.get('mcq_weight', 1.0))),
            descriptive_weight=Decimal(str(test_criteria.get('descriptive_weight', 1.0))),
            coding_weight=Decimal(str(test_criteria.get('coding_weight', 1.0))),
            max_shortlisted_candidates=test_criteria.get('max_shortlisted_candidates'),
            shortlist_percentage=Decimal(str(test_criteria.get('shortlist_percentage', 0))) if test_criteria.get('shortlist_percentage') else None,
            require_all_questions_attempted=test_criteria.get('require_all_questions_attempted', False),
            minimum_time_spent_minutes=test_criteria.get('minimum_time_spent_minutes', 0)
        )
        
        # Get exam results
        exam_results = ExamResult.objects.filter(
            exam_session__exam=exam,
            evaluation_complete=True
        ).select_related('exam_session__candidate')
        
        if not exam_results.exists():
            return {'error': 'No completed exam results found'}
        
        results_list = list(exam_results)
        
        # Apply weighted scoring
        if (temp_criteria.mcq_weight != 1 or 
            temp_criteria.descriptive_weight != 1 or 
            temp_criteria.coding_weight != 1):
            # Create copies to avoid modifying original data
            results_copy = []
            for result in results_list:
                result_copy = type(result)()
                result_copy.__dict__.update(result.__dict__)
                results_copy.append(result_copy)
            
            self._apply_weighted_scoring(results_copy, temp_criteria)
            results_list = results_copy
        
        # Filter and rank
        eligible_candidates = self._filter_by_criteria(results_list, temp_criteria)
        ranked_candidates = self._rank_candidates(eligible_candidates, temp_criteria)
        shortlisted_candidates = self._apply_quantity_limits(ranked_candidates, temp_criteria)
        
        # Generate simulation results
        simulation_results = []
        for rank, result in enumerate(shortlisted_candidates, 1):
            simulation_results.append({
                'rank': rank,
                'candidate_id': result.exam_session.candidate.id,
                'candidate_name': result.exam_session.candidate.get_full_name(),
                'total_score': float(result.total_score),
                'percentage': float(result.percentage),
                'grade': result.grade
            })
        
        return {
            'total_candidates': len(results_list),
            'eligible_candidates': len(eligible_candidates),
            'shortlisted_count': len(shortlisted_candidates),
            'shortlisted_candidates': simulation_results,
            'criteria_used': test_criteria
        }