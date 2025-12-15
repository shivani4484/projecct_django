"""
Management command to create dummy exam data for testing.
"""

from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import timedelta
from exams.models import Exam, Question, MCQQuestion, MCQOption, DescriptiveQuestion
import random

User = get_user_model()


class Command(BaseCommand):
    help = 'Create dummy exam data for testing'

    def add_arguments(self, parser):
        parser.add_argument(
            '--count',
            type=int,
            default=10,
            help='Number of exams to create'
        )

    def handle(self, *args, **options):
        count = options['count']
        
        # Get or create examiner users
        examiner1, _ = User.objects.get_or_create(
            username='examiner1',
            defaults={
                'email': 'examiner1@example.com',
                'first_name': 'John',
                'last_name': 'Smith',
                'role': 'examiner'
            }
        )
        
        examiner2, _ = User.objects.get_or_create(
            username='examiner2',
            defaults={
                'email': 'examiner2@example.com',
                'first_name': 'Sarah',
                'last_name': 'Johnson',
                'role': 'examiner'
            }
        )
        
        examiners = [examiner1, examiner2]
        
        # Sample exam data
        exam_templates = [
            {
                'title': 'Python Programming Fundamentals',
                'description': 'Test your knowledge of Python basics including variables, functions, and control structures.',
                'subject': 'Computer Science',
                'duration_minutes': 90,
                'total_marks': 100,
                'is_proctored': True,
                'questions': [
                    {
                        'type': 'mcq',
                        'content': 'What is the correct way to create a list in Python?',
                        'marks': 5,
                        'options': ['list = []', 'list = ()', 'list = {}', 'list = ""'],
                        'correct_answer': 0
                    },
                    {
                        'type': 'mcq',
                        'content': 'Which of the following is used to define a function in Python?',
                        'marks': 5,
                        'options': ['function', 'def', 'define', 'func'],
                        'correct_answer': 1
                    },
                    {
                        'type': 'descriptive',
                        'content': 'Explain the difference between a list and a tuple in Python. Provide examples.',
                        'marks': 15
                    }
                ]
            },
            {
                'title': 'Data Structures and Algorithms',
                'description': 'Comprehensive test on fundamental data structures and algorithmic thinking.',
                'subject': 'Computer Science',
                'duration_minutes': 120,
                'total_marks': 150,
                'is_proctored': True,
                'questions': [
                    {
                        'type': 'mcq',
                        'content': 'What is the time complexity of binary search?',
                        'marks': 10,
                        'options': ['O(n)', 'O(log n)', 'O(n²)', 'O(1)'],
                        'correct_answer': 1
                    },
                    {
                        'type': 'descriptive',
                        'content': 'Implement a function to reverse a linked list. Explain your approach.',
                        'marks': 25
                    }
                ]
            },
            {
                'title': 'Web Development Basics',
                'description': 'Test covering HTML, CSS, and JavaScript fundamentals.',
                'subject': 'Web Development',
                'duration_minutes': 75,
                'total_marks': 80,
                'is_proctored': False,
                'questions': [
                    {
                        'type': 'mcq',
                        'content': 'Which HTML tag is used to create a hyperlink?',
                        'marks': 5,
                        'options': ['<link>', '<a>', '<href>', '<url>'],
                        'correct_answer': 1
                    },
                    {
                        'type': 'descriptive',
                        'content': 'Explain the box model in CSS and its components.',
                        'marks': 20
                    }
                ]
            },
            {
                'title': 'Database Management Systems',
                'description': 'Comprehensive test on SQL, database design, and DBMS concepts.',
                'subject': 'Database',
                'duration_minutes': 100,
                'total_marks': 120,
                'is_proctored': True,
                'questions': [
                    {
                        'type': 'mcq',
                        'content': 'Which SQL command is used to retrieve data from a database?',
                        'marks': 5,
                        'options': ['GET', 'SELECT', 'RETRIEVE', 'FETCH'],
                        'correct_answer': 1
                    },
                    {
                        'type': 'descriptive',
                        'content': 'Explain the concept of database normalization and its benefits.',
                        'marks': 25
                    }
                ]
            },
            {
                'title': 'Machine Learning Fundamentals',
                'description': 'Introduction to machine learning concepts, algorithms, and applications.',
                'subject': 'Artificial Intelligence',
                'duration_minutes': 110,
                'total_marks': 130,
                'is_proctored': True,
                'questions': [
                    {
                        'type': 'mcq',
                        'content': 'What is supervised learning?',
                        'marks': 10,
                        'options': [
                            'Learning with labeled data',
                            'Learning without any data',
                            'Learning with unlabeled data',
                            'Learning with reinforcement'
                        ],
                        'correct_answer': 0
                    },
                    {
                        'type': 'descriptive',
                        'content': 'Compare and contrast supervised and unsupervised learning with examples.',
                        'marks': 30
                    }
                ]
            }
        ]
        
        created_exams = 0
        
        for i in range(count):
            template = exam_templates[i % len(exam_templates)]
            
            # Create exam with some variation
            exam = Exam.objects.create(
                title=f"{template['title']} - Batch {i//len(exam_templates) + 1}",
                description=template['description'],
                duration_minutes=template['duration_minutes'] + random.randint(-10, 10),
                total_marks=template['total_marks'],
                passing_marks=int(template['total_marks'] * 0.6),  # 60% passing
                is_proctored=template['is_proctored'],
                status=random.choice(['draft', 'scheduled', 'active', 'active', 'active']),  # More active exams
                created_by=random.choice(examiners),
                start_time=timezone.now() + timedelta(days=random.randint(1, 30)),
                end_time=timezone.now() + timedelta(days=random.randint(31, 60)),
                randomize_questions=random.choice([True, False]),
                randomize_options=random.choice([True, False]),
                require_webcam=template['is_proctored'],
                require_microphone=template['is_proctored'],
                require_identity_verification=template['is_proctored']
            )
            
            # Create questions for the exam
            question_order = 1
            for q_data in template['questions']:
                if q_data['type'] == 'mcq':
                    # Create base question
                    question = Question.objects.create(
                        exam=exam,
                        question_type='mcq',
                        title=f"Question {question_order}",
                        content=q_data['content'],
                        points=q_data['marks'],
                        order=question_order
                    )
                    
                    # Create MCQ details
                    mcq_question = MCQQuestion.objects.create(
                        question=question,
                        allow_multiple_answers=False,
                        randomize_options=True
                    )
                    
                    # Create options
                    for idx, option_text in enumerate(q_data['options']):
                        MCQOption.objects.create(
                            mcq_question=mcq_question,
                            content=option_text,
                            is_correct=(idx == q_data['correct_answer']),
                            order=idx + 1
                        )
                
                elif q_data['type'] == 'descriptive':
                    # Create base question
                    question = Question.objects.create(
                        exam=exam,
                        question_type='descriptive',
                        title=f"Question {question_order}",
                        content=q_data['content'],
                        points=q_data['marks'],
                        order=question_order
                    )
                    
                    # Create descriptive details
                    DescriptiveQuestion.objects.create(
                        question=question,
                        word_limit=500,
                        sample_answer="Sample answer for grading reference."
                    )
                
                question_order += 1
            
            created_exams += 1
            
            if created_exams % 5 == 0:
                self.stdout.write(f'Created {created_exams} exams...')
        
        self.stdout.write(
            self.style.SUCCESS(
                f'Successfully created {created_exams} exams with questions'
            )
        )