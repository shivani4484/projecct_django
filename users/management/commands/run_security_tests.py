"""
Management command to run security and performance tests.
"""

from django.core.management.base import BaseCommand
from django.test.utils import get_runner
from django.conf import settings
import sys
import time


class Command(BaseCommand):
    help = 'Run security and performance integration tests'

    def add_arguments(self, parser):
        parser.add_argument(
            '--test-type',
            type=str,
            choices=['security', 'performance', 'storage', 'all'],
            default='all',
            help='Type of tests to run'
        )
        parser.add_argument(
            '--verbose',
            action='store_true',
            help='Verbose output'
        )
        parser.add_argument(
            '--failfast',
            action='store_true',
            help='Stop on first failure'
        )

    def handle(self, *args, **options):
        test_type = options['test_type']
        verbose = options['verbose']
        failfast = options['failfast']

        self.stdout.write(
            self.style.SUCCESS(f'Running {test_type} tests...')
        )

        # Configure test runner
        TestRunner = get_runner(settings)
        test_runner = TestRunner(
            verbosity=2 if verbose else 1,
            interactive=False,
            failfast=failfast
        )

        # Define test modules based on type
        test_modules = []
        
        if test_type in ['security', 'all']:
            test_modules.append('users.test_security')
        
        if test_type in ['performance', 'all']:
            test_modules.append('users.test_performance')
        
        if test_type in ['storage', 'all']:
            test_modules.append('users.test_cloud_storage')

        # Run tests
        start_time = time.time()
        
        try:
            failures = test_runner.run_tests(test_modules)
            
            end_time = time.time()
            duration = end_time - start_time
            
            if failures:
                self.stdout.write(
                    self.style.ERROR(
                        f'Tests completed with {failures} failures in {duration:.2f} seconds'
                    )
                )
                sys.exit(1)
            else:
                self.stdout.write(
                    self.style.SUCCESS(
                        f'All tests passed in {duration:.2f} seconds'
                    )
                )
                
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f'Test execution failed: {e}')
            )
            sys.exit(1)

        # Additional security checks
        if test_type in ['security', 'all']:
            self.run_security_checks()

        # Additional performance analysis
        if test_type in ['performance', 'all']:
            self.run_performance_analysis()

    def run_security_checks(self):
        """Run additional security checks."""
        self.stdout.write('\nRunning additional security checks...')
        
        # Check security settings
        security_issues = []
        
        if settings.DEBUG:
            security_issues.append('DEBUG is enabled in production')
        
        if not getattr(settings, 'SECURE_SSL_REDIRECT', False) and not settings.DEBUG:
            security_issues.append('SECURE_SSL_REDIRECT is not enabled')
        
        if not getattr(settings, 'SESSION_COOKIE_SECURE', False) and not settings.DEBUG:
            security_issues.append('SESSION_COOKIE_SECURE is not enabled')
        
        if not getattr(settings, 'CSRF_COOKIE_SECURE', False) and not settings.DEBUG:
            security_issues.append('CSRF_COOKIE_SECURE is not enabled')
        
        if security_issues:
            self.stdout.write(
                self.style.WARNING('Security issues found:')
            )
            for issue in security_issues:
                self.stdout.write(f'  - {issue}')
        else:
            self.stdout.write(
                self.style.SUCCESS('No security issues found')
            )

    def run_performance_analysis(self):
        """Run additional performance analysis."""
        self.stdout.write('\nRunning performance analysis...')
        
        # Check performance settings
        performance_recommendations = []
        
        if not hasattr(settings, 'CACHES') or 'default' not in settings.CACHES:
            performance_recommendations.append('Configure Redis caching for better performance')
        
        if settings.SESSION_ENGINE != 'django.contrib.sessions.backends.cache':
            performance_recommendations.append('Use cache-based sessions for better scalability')
        
        if not getattr(settings, 'USE_S3', False) and not settings.DEBUG:
            performance_recommendations.append('Consider using cloud storage for better performance')
        
        if performance_recommendations:
            self.stdout.write(
                self.style.WARNING('Performance recommendations:')
            )
            for rec in performance_recommendations:
                self.stdout.write(f'  - {rec}')
        else:
            self.stdout.write(
                self.style.SUCCESS('Performance configuration looks good')
            )