"""
Management command to optimize database performance.
"""

from django.core.management.base import BaseCommand
from django.db import connection
from users.cache_service import QueryOptimizer, CacheService


class Command(BaseCommand):
    help = 'Optimize database performance with indexes and query optimizations'

    def add_arguments(self, parser):
        parser.add_argument(
            '--analyze',
            action='store_true',
            help='Analyze current database performance'
        )
        parser.add_argument(
            '--optimize',
            action='store_true',
            help='Apply database optimizations'
        )
        parser.add_argument(
            '--warm-cache',
            action='store_true',
            help='Warm up Redis cache with frequently accessed data'
        )
        parser.add_argument(
            '--show-slow-queries',
            action='store_true',
            help='Show slow queries (PostgreSQL only)'
        )

    def handle(self, *args, **options):
        if options['analyze']:
            self.analyze_performance()
        
        if options['optimize']:
            self.apply_optimizations()
        
        if options['warm_cache']:
            self.warm_cache()
        
        if options['show_slow_queries']:
            self.show_slow_queries()
        
        if not any([options['analyze'], options['optimize'], options['warm_cache'], options['show_slow_queries']]):
            self.stdout.write(
                self.style.WARNING(
                    'No action specified. Use --help to see available options.'
                )
            )

    def analyze_performance(self):
        """Analyze current database performance."""
        self.stdout.write('Analyzing database performance...')
        
        with connection.cursor() as cursor:
            # Check database size
            if 'postgresql' in connection.settings_dict['ENGINE']:
                cursor.execute("""
                    SELECT 
                        schemaname,
                        tablename,
                        attname,
                        n_distinct,
                        correlation
                    FROM pg_stats 
                    WHERE schemaname = 'public'
                    ORDER BY tablename, attname;
                """)
                
                self.stdout.write('\nTable Statistics:')
                for row in cursor.fetchall():
                    self.stdout.write(f"  {row[1]}.{row[2]}: distinct={row[3]}, correlation={row[4]}")
            
            # Check index usage
            cursor.execute("""
                SELECT 
                    COUNT(*) as total_tables,
                    SUM(CASE WHEN indexname IS NOT NULL THEN 1 ELSE 0 END) as indexed_tables
                FROM pg_indexes 
                WHERE schemaname = 'public';
            """)
            
            result = cursor.fetchone()
            if result:
                self.stdout.write(f'\nIndex Coverage: {result[1]}/{result[0]} tables have indexes')
        
        # Check cache statistics
        cache_stats = CacheService.get_cache_stats()
        self.stdout.write('\nCache Statistics:')
        for key, value in cache_stats.items():
            self.stdout.write(f"  {key}: {value}")

    def apply_optimizations(self):
        """Apply database optimizations."""
        self.stdout.write('Applying database optimizations...')
        
        try:
            # Apply user query optimizations
            self.stdout.write('Optimizing user queries...')
            QueryOptimizer.optimize_user_queries()
            
            # Apply exam query optimizations
            self.stdout.write('Optimizing exam queries...')
            QueryOptimizer.optimize_exam_queries()
            
            # Update table statistics
            with connection.cursor() as cursor:
                if 'postgresql' in connection.settings_dict['ENGINE']:
                    cursor.execute('ANALYZE;')
                    self.stdout.write('Updated table statistics')
            
            self.stdout.write(
                self.style.SUCCESS('Database optimizations applied successfully!')
            )
            
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f'Error applying optimizations: {e}')
            )

    def warm_cache(self):
        """Warm up Redis cache."""
        self.stdout.write('Warming up cache...')
        
        try:
            CacheService.warm_cache()
            self.stdout.write(
                self.style.SUCCESS('Cache warmed up successfully!')
            )
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f'Error warming cache: {e}')
            )

    def show_slow_queries(self):
        """Show slow queries."""
        self.stdout.write('Analyzing slow queries...')
        
        try:
            slow_queries = QueryOptimizer.get_slow_queries()
            
            if slow_queries:
                self.stdout.write('\nSlow Queries (>100ms average):')
                for query in slow_queries:
                    self.stdout.write(f"""
Query: {query['query'][:100]}...
Calls: {query['calls']}
Total Time: {query['total_time']:.2f}ms
Mean Time: {query['mean_time']:.2f}ms
Rows: {query['rows']}
---""")
            else:
                self.stdout.write('No slow queries found or pg_stat_statements not enabled')
                
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f'Error analyzing slow queries: {e}')
            )