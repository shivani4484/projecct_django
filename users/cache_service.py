"""
Caching service for frequently accessed data.
"""

from django.core.cache import cache
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone
import json
import hashlib
from typing import Any, Optional, Dict, List

User = get_user_model()


class CacheService:
    """
    Service for managing Redis cache operations.
    """
    
    # Cache key prefixes
    USER_PREFIX = 'user'
    EXAM_PREFIX = 'exam'
    SESSION_PREFIX = 'session'
    QUESTION_PREFIX = 'question'
    RESULT_PREFIX = 'result'
    STATS_PREFIX = 'stats'
    
    # Default cache timeouts (in seconds)
    DEFAULT_TIMEOUT = 300  # 5 minutes
    SHORT_TIMEOUT = 60     # 1 minute
    MEDIUM_TIMEOUT = 900   # 15 minutes
    LONG_TIMEOUT = 3600    # 1 hour
    
    @classmethod
    def _generate_key(cls, prefix: str, *args) -> str:
        """Generate a cache key with prefix and arguments."""
        key_parts = [prefix] + [str(arg) for arg in args]
        return ':'.join(key_parts)
    
    @classmethod
    def _hash_key(cls, key: str) -> str:
        """Generate a hash for long keys to avoid Redis key length limits."""
        if len(key) > 250:  # Redis key length limit
            return hashlib.md5(key.encode()).hexdigest()
        return key
    
    @classmethod
    def get(cls, key: str, default: Any = None) -> Any:
        """Get value from cache."""
        hashed_key = cls._hash_key(key)
        return cache.get(hashed_key, default)
    
    @classmethod
    def set(cls, key: str, value: Any, timeout: int = DEFAULT_TIMEOUT) -> bool:
        """Set value in cache."""
        hashed_key = cls._hash_key(key)
        return cache.set(hashed_key, value, timeout)
    
    @classmethod
    def delete(cls, key: str) -> bool:
        """Delete value from cache."""
        hashed_key = cls._hash_key(key)
        return cache.delete(hashed_key)
    
    @classmethod
    def delete_pattern(cls, pattern: str) -> int:
        """Delete all keys matching a pattern."""
        # Note: This requires django-redis backend
        try:
            return cache.delete_pattern(pattern)
        except AttributeError:
            # Fallback for backends that don't support delete_pattern
            return 0
    
    # User-related caching
    @classmethod
    def cache_user_profile(cls, user_id: int, user_data: Dict) -> bool:
        """Cache user profile data."""
        key = cls._generate_key(cls.USER_PREFIX, 'profile', user_id)
        return cls.set(key, user_data, cls.MEDIUM_TIMEOUT)
    
    @classmethod
    def get_user_profile(cls, user_id: int) -> Optional[Dict]:
        """Get cached user profile data."""
        key = cls._generate_key(cls.USER_PREFIX, 'profile', user_id)
        return cls.get(key)
    
    @classmethod
    def invalidate_user_cache(cls, user_id: int) -> None:
        """Invalidate all cached data for a user."""
        pattern = cls._generate_key(cls.USER_PREFIX, '*', user_id)
        cls.delete_pattern(pattern)
    
    # Exam-related caching
    @classmethod
    def cache_exam_details(cls, exam_id: int, exam_data: Dict) -> bool:
        """Cache exam details."""
        key = cls._generate_key(cls.EXAM_PREFIX, 'details', exam_id)
        return cls.set(key, exam_data, cls.MEDIUM_TIMEOUT)
    
    @classmethod
    def get_exam_details(cls, exam_id: int) -> Optional[Dict]:
        """Get cached exam details."""
        key = cls._generate_key(cls.EXAM_PREFIX, 'details', exam_id)
        return cls.get(key)
    
    @classmethod
    def cache_exam_questions(cls, exam_id: int, questions_data: List[Dict]) -> bool:
        """Cache exam questions."""
        key = cls._generate_key(cls.EXAM_PREFIX, 'questions', exam_id)
        return cls.set(key, questions_data, cls.LONG_TIMEOUT)
    
    @classmethod
    def get_exam_questions(cls, exam_id: int) -> Optional[List[Dict]]:
        """Get cached exam questions."""
        key = cls._generate_key(cls.EXAM_PREFIX, 'questions', exam_id)
        return cls.get(key)
    
    @classmethod
    def cache_active_exams(cls, exams_data: List[Dict]) -> bool:
        """Cache list of active exams."""
        key = cls._generate_key(cls.EXAM_PREFIX, 'active')
        return cls.set(key, exams_data, cls.SHORT_TIMEOUT)
    
    @classmethod
    def get_active_exams(cls) -> Optional[List[Dict]]:
        """Get cached active exams."""
        key = cls._generate_key(cls.EXAM_PREFIX, 'active')
        return cls.get(key)
    
    @classmethod
    def invalidate_exam_cache(cls, exam_id: int) -> None:
        """Invalidate all cached data for an exam."""
        patterns = [
            cls._generate_key(cls.EXAM_PREFIX, '*', exam_id),
            cls._generate_key(cls.EXAM_PREFIX, 'active'),
        ]
        for pattern in patterns:
            cls.delete_pattern(pattern)
    
    # Session-related caching
    @classmethod
    def cache_session_data(cls, session_id: int, session_data: Dict) -> bool:
        """Cache exam session data."""
        key = cls._generate_key(cls.SESSION_PREFIX, 'data', session_id)
        return cls.set(key, session_data, cls.SHORT_TIMEOUT)
    
    @classmethod
    def get_session_data(cls, session_id: int) -> Optional[Dict]:
        """Get cached session data."""
        key = cls._generate_key(cls.SESSION_PREFIX, 'data', session_id)
        return cls.get(key)
    
    @classmethod
    def cache_session_answers(cls, session_id: int, answers_data: Dict) -> bool:
        """Cache session answers."""
        key = cls._generate_key(cls.SESSION_PREFIX, 'answers', session_id)
        return cls.set(key, answers_data, cls.SHORT_TIMEOUT)
    
    @classmethod
    def get_session_answers(cls, session_id: int) -> Optional[Dict]:
        """Get cached session answers."""
        key = cls._generate_key(cls.SESSION_PREFIX, 'answers', session_id)
        return cls.get(key)
    
    @classmethod
    def invalidate_session_cache(cls, session_id: int) -> None:
        """Invalidate all cached data for a session."""
        pattern = cls._generate_key(cls.SESSION_PREFIX, '*', session_id)
        cls.delete_pattern(pattern)
    
    # Statistics and analytics caching
    @classmethod
    def cache_exam_statistics(cls, exam_id: int, stats_data: Dict) -> bool:
        """Cache exam statistics."""
        key = cls._generate_key(cls.STATS_PREFIX, 'exam', exam_id)
        return cls.set(key, stats_data, cls.MEDIUM_TIMEOUT)
    
    @classmethod
    def get_exam_statistics(cls, exam_id: int) -> Optional[Dict]:
        """Get cached exam statistics."""
        key = cls._generate_key(cls.STATS_PREFIX, 'exam', exam_id)
        return cls.get(key)
    
    @classmethod
    def cache_dashboard_stats(cls, user_id: int, stats_data: Dict) -> bool:
        """Cache dashboard statistics for a user."""
        key = cls._generate_key(cls.STATS_PREFIX, 'dashboard', user_id)
        return cls.set(key, stats_data, cls.SHORT_TIMEOUT)
    
    @classmethod
    def get_dashboard_stats(cls, user_id: int) -> Optional[Dict]:
        """Get cached dashboard statistics."""
        key = cls._generate_key(cls.STATS_PREFIX, 'dashboard', user_id)
        return cls.get(key)
    
    @classmethod
    def cache_global_stats(cls, stats_data: Dict) -> bool:
        """Cache global platform statistics."""
        key = cls._generate_key(cls.STATS_PREFIX, 'global')
        return cls.set(key, stats_data, cls.MEDIUM_TIMEOUT)
    
    @classmethod
    def get_global_stats(cls) -> Optional[Dict]:
        """Get cached global statistics."""
        key = cls._generate_key(cls.STATS_PREFIX, 'global')
        return cls.get(key)
    
    # Result caching
    @classmethod
    def cache_exam_results(cls, exam_id: int, results_data: List[Dict]) -> bool:
        """Cache exam results."""
        key = cls._generate_key(cls.RESULT_PREFIX, 'exam', exam_id)
        return cls.set(key, results_data, cls.MEDIUM_TIMEOUT)
    
    @classmethod
    def get_exam_results(cls, exam_id: int) -> Optional[List[Dict]]:
        """Get cached exam results."""
        key = cls._generate_key(cls.RESULT_PREFIX, 'exam', exam_id)
        return cls.get(key)
    
    @classmethod
    def cache_shortlisted_candidates(cls, exam_id: int, candidates_data: List[Dict]) -> bool:
        """Cache shortlisted candidates."""
        key = cls._generate_key(cls.RESULT_PREFIX, 'shortlisted', exam_id)
        return cls.set(key, candidates_data, cls.LONG_TIMEOUT)
    
    @classmethod
    def get_shortlisted_candidates(cls, exam_id: int) -> Optional[List[Dict]]:
        """Get cached shortlisted candidates."""
        key = cls._generate_key(cls.RESULT_PREFIX, 'shortlisted', exam_id)
        return cls.get(key)
    
    @classmethod
    def invalidate_results_cache(cls, exam_id: int) -> None:
        """Invalidate all cached results for an exam."""
        pattern = cls._generate_key(cls.RESULT_PREFIX, '*', exam_id)
        cls.delete_pattern(pattern)
    
    # Utility methods
    @classmethod
    def warm_cache(cls) -> None:
        """Warm up cache with frequently accessed data."""
        from exams.models import Exam
        from django.utils import timezone
        
        # Cache active exams
        active_exams = Exam.objects.filter(
            status='active',
            start_time__lte=timezone.now(),
            end_time__gte=timezone.now()
        ).select_related('created_by').values(
            'id', 'title', 'description', 'duration_minutes',
            'start_time', 'end_time', 'created_by__username'
        )
        
        cls.cache_active_exams(list(active_exams))
    
    @classmethod
    def clear_all_cache(cls) -> None:
        """Clear all application cache."""
        cache.clear()
    
    @classmethod
    def get_cache_stats(cls) -> Dict:
        """Get cache statistics."""
        try:
            # This works with django-redis backend
            stats = cache._cache.get_client().info()
            return {
                'connected_clients': stats.get('connected_clients', 0),
                'used_memory': stats.get('used_memory_human', '0B'),
                'keyspace_hits': stats.get('keyspace_hits', 0),
                'keyspace_misses': stats.get('keyspace_misses', 0),
                'hit_rate': (
                    stats.get('keyspace_hits', 0) / 
                    max(1, stats.get('keyspace_hits', 0) + stats.get('keyspace_misses', 0))
                ) * 100
            }
        except (AttributeError, Exception):
            return {'error': 'Cache statistics not available'}


class QueryOptimizer:
    """
    Service for optimizing database queries.
    """
    
    @staticmethod
    def optimize_user_queries():
        """Optimize user-related queries."""
        from django.db import connection
        
        # Add common query optimizations
        optimizations = [
            # Optimize user lookup by email
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_email_lower ON users_customuser(LOWER(email));",
            
            # Optimize user role and verification status queries
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_role_active ON users_customuser(role, is_active);",
        ]
        
        with connection.cursor() as cursor:
            for sql in optimizations:
                try:
                    cursor.execute(sql)
                except Exception as e:
                    print(f"Query optimization failed: {e}")
    
    @staticmethod
    def optimize_exam_queries():
        """Optimize exam-related queries."""
        from django.db import connection
        
        optimizations = [
            # Optimize exam session lookups
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_exam_session_candidate_exam ON exams_examsession(candidate_id, exam_id);",
            
            # Optimize answer lookups
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_answer_session_question ON exams_answer(session_id, question_id);",
        ]
        
        with connection.cursor() as cursor:
            for sql in optimizations:
                try:
                    cursor.execute(sql)
                except Exception as e:
                    print(f"Query optimization failed: {e}")
    
    @staticmethod
    def get_slow_queries():
        """Get slow query statistics (PostgreSQL specific)."""
        from django.db import connection
        
        if 'postgresql' not in connection.settings_dict['ENGINE']:
            return []
        
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT query, calls, total_time, mean_time, rows
                FROM pg_stat_statements
                WHERE mean_time > 100  -- queries taking more than 100ms
                ORDER BY mean_time DESC
                LIMIT 10;
            """)
            
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]