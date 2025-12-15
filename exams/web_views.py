"""
Web views for exam management frontend.
"""

from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q, Count, Avg
from django.utils import timezone
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from .models import Exam, Question, ExamSession, MCQQuestion, MCQOption, DescriptiveQuestion
from .serializers import ExamSerializer
from datetime import timedelta
from django.utils.dateparse import parse_datetime
import json


@login_required
def exam_list_view(request):
    """
    Display list of exams with filtering and pagination.
    """
    # Get filter parameters
    status_filter = request.GET.get('status', '')
    search_query = request.GET.get('search', '')
    is_proctored = request.GET.get('proctored', '')
    
    # Base queryset
    exams = Exam.objects.select_related('created_by').annotate(
        question_count=Count('questions'),
        session_count=Count('sessions')
    )
    
    # Apply filters based on user role
    if request.user.role == 'candidate':
        # Candidates see only active exams they can take
        exams = exams.filter(
            status='active',
            start_time__lte=timezone.now(),
            end_time__gte=timezone.now()
        )
    elif request.user.role == 'examiner':
        # Examiners see their own exams
        exams = exams.filter(created_by=request.user)
    # Admins see all exams (no additional filter)
    
    # Apply search filter
    if search_query:
        exams = exams.filter(
            Q(title__icontains=search_query) |
            Q(description__icontains=search_query)
        )
    
    # Apply status filter
    if status_filter:
        exams = exams.filter(status=status_filter)
    
    # Apply proctoring filter
    if is_proctored:
        exams = exams.filter(is_proctored=(is_proctored == 'true'))
    
    # Order by creation date
    exams = exams.order_by('-created_at')
    
    # Pagination
    paginator = Paginator(exams, 12)  # 12 exams per page
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    # Get filter choices for the template
    status_choices = Exam.EXAM_STATUS_CHOICES
    
    context = {
        'page_obj': page_obj,
        'status_choices': status_choices,
        'current_filters': {
            'status': status_filter,
            'search': search_query,
            'proctored': is_proctored,
        },
        'total_count': paginator.count,
    }
    
    return render(request, 'exams/exam_list.html', context)


@login_required
def exam_detail_view(request, exam_id):
    """
    Display detailed view of an exam.
    """
    exam = get_object_or_404(Exam, id=exam_id)
    
    # Check permissions
    can_view_full_details = True
    access_message = None
    
    if request.user.role == 'candidate':
        # Candidates can view exam details but with restrictions for inactive exams
        if not exam.is_active:
            can_view_full_details = False
            access_message = 'This exam is not currently available for taking, but you can view basic information.'
    elif request.user.role == 'examiner':
        # Examiners can only view their own exams
        if exam.created_by != request.user:
            messages.error(request, 'You do not have permission to view this exam.')
            return redirect('exams_web:exam_list')
    
    # Get questions with appropriate level of detail based on user role
    questions = exam.questions.select_related(
        'mcq_details', 'descriptive_details'
    ).order_by('order')
    
    # For candidates, we'll control what's displayed in the template
    # For examiners/admins, prefetch the full option details including answers
    if request.user.role in ['examiner', 'admin']:
        questions = questions.prefetch_related('mcq_details__options')
    
    # Get user's exam sessions if candidate
    user_sessions = []
    if request.user.role == 'candidate':
        user_sessions = ExamSession.objects.filter(
            exam=exam,
            candidate=request.user
        ).order_by('-created_at')
    
    # Get exam statistics if examiner or admin
    exam_stats = {}
    if request.user.role in ['examiner', 'admin']:
        sessions = ExamSession.objects.filter(exam=exam)
        exam_stats = {
            'total_sessions': sessions.count(),
            'completed_sessions': sessions.filter(status='completed').count(),
            'in_progress_sessions': sessions.filter(status='in_progress').count(),
            'average_score': sessions.filter(
                status='completed',
                result__isnull=False
            ).aggregate(avg_score=Avg('result__percentage'))['avg_score'] or 0,
        }
    
    context = {
        'exam': exam,
        'questions': questions,
        'user_sessions': user_sessions,
        'exam_stats': exam_stats,
        'can_view_full_details': can_view_full_details,
        'access_message': access_message,
        'can_take_exam': (
            request.user.role == 'candidate' and 
            exam.is_active and
            len(user_sessions) == 0  # No previous attempts
        ),
    }
    
    return render(request, 'exams/exam_detail.html', context)


@login_required
@require_http_methods(["GET", "POST"])
def exam_create_view(request):
    """
    Create a new exam (examiner/admin only).
    """
    if request.user.role not in ['examiner', 'admin']:
        messages.error(request, 'You do not have permission to create exams.')
        return redirect('exams_web:exam_list')
    
    if request.method == 'POST':
        try:
            # Get form data
            title = request.POST.get('title')
            description = request.POST.get('description', '')
            duration_minutes = int(request.POST.get('duration_minutes'))
            start_time_str = request.POST.get('start_time')
            end_time_str = request.POST.get('end_time')
            is_proctored = request.POST.get('is_proctored') == 'on'
            require_webcam = request.POST.get('require_webcam') == 'on'
            require_microphone = request.POST.get('require_microphone') == 'on'
            
            # Parse datetime strings and make them timezone-aware
            start_time = parse_datetime(start_time_str)
            end_time = parse_datetime(end_time_str)
            
            # If parsing fails, try to parse as naive datetime and make timezone-aware
            if start_time is None:
                from datetime import datetime
                start_time = datetime.fromisoformat(start_time_str.replace('T', ' '))
            
            if end_time is None:
                from datetime import datetime
                end_time = datetime.fromisoformat(end_time_str.replace('T', ' '))
            
            # Make sure both datetime objects are timezone-aware
            if not timezone.is_aware(start_time):
                start_time = timezone.make_aware(start_time)
            
            if not timezone.is_aware(end_time):
                end_time = timezone.make_aware(end_time)
            
            # Get question settings
            randomize_questions = request.POST.get('randomize_questions') == 'on'
            randomize_options = request.POST.get('randomize_options') == 'on'
            
            # Create exam
            exam = Exam.objects.create(
                title=title,
                description=description,
                duration_minutes=duration_minutes,
                start_time=start_time,
                end_time=end_time,
                is_proctored=is_proctored,
                require_webcam=require_webcam,
                require_microphone=require_microphone,
                randomize_questions=randomize_questions,
                randomize_options=randomize_options,
                created_by=request.user,
                status='active'  # Changed from 'draft' to 'active' so exams are immediately visible
            )
            
            # Process questions
            questions_created = 0
            question_order = 1
            
            # Parse question data from form
            questions_data = {}
            for key, value in request.POST.items():
                if key.startswith('questions[') and '][' in key:
                    # Parse question field: questions[1][content] -> question_id=1, field=content
                    parts = key.replace('questions[', '').replace(']', '').split('[')
                    if len(parts) >= 2:
                        question_id = parts[0]
                        field = parts[1]
                        
                        if question_id not in questions_data:
                            questions_data[question_id] = {}
                        
                        if field == 'options':
                            # Handle options array: questions[1][options][0] -> option_index=0
                            if len(parts) >= 3:
                                option_index = parts[2]
                                if 'options' not in questions_data[question_id]:
                                    questions_data[question_id]['options'] = {}
                                questions_data[question_id]['options'][option_index] = value
                        else:
                            questions_data[question_id][field] = value
            
            # Validate that at least one question exists
            if not questions_data:
                messages.error(request, 'Please add at least one question to the exam.')
                context = {'now': timezone.now().strftime('%Y-%m-%dT%H:%M')}
                return render(request, 'exams/exam_create.html', context)
            
            # Create questions
            for question_id, question_data in questions_data.items():
                if 'content' in question_data and 'type' in question_data:
                    # Create base question
                    question = Question.objects.create(
                        exam=exam,
                        question_type=question_data['type'],
                        title=f"Question {question_order}",
                        content=question_data['content'],
                        points=float(question_data.get('points', 5)),
                        order=question_order
                    )
                    
                    # Handle MCQ questions
                    if question_data['type'] == 'mcq' and 'options' in question_data:
                        # Create MCQ details
                        mcq_question = MCQQuestion.objects.create(
                            question=question,
                            allow_multiple_answers=False,
                            randomize_options=randomize_options
                        )
                        
                        # Create options
                        correct_option_index = question_data.get('correct', '0')
                        for option_index, option_text in question_data['options'].items():
                            if option_text.strip():  # Only create non-empty options
                                MCQOption.objects.create(
                                    mcq_question=mcq_question,
                                    content=option_text.strip(),
                                    is_correct=(option_index == correct_option_index),
                                    order=int(option_index) + 1
                                )
                    
                    # Handle Descriptive questions
                    elif question_data['type'] == 'descriptive':
                        word_limit = None
                        if question_data.get('word_limit'):
                            try:
                                word_limit = int(question_data['word_limit'])
                            except (ValueError, TypeError):
                                pass
                        
                        DescriptiveQuestion.objects.create(
                            question=question,
                            word_limit=word_limit,
                            sample_answer="",
                            grading_rubric={}
                        )
                    
                    questions_created += 1
                    question_order += 1
            
            # Update exam total marks
            exam.update_total_marks()
            
            success_message = f'Exam "{title}" created successfully with {questions_created} questions!'
            messages.success(request, success_message)
            return redirect('exams_web:exam_detail', exam_id=exam.id)
            
        except Exception as e:
            messages.error(request, f'Error creating exam: {str(e)}')
    
    context = {
        'now': timezone.now().strftime('%Y-%m-%dT%H:%M'),
    }
    
    return render(request, 'exams/exam_create.html', context)


@login_required
def exam_take_view(request, exam_id):
    """
    Take an exam (candidate only).
    """
    if request.user.role != 'candidate':
        messages.error(request, 'Only candidates can take exams.')
        return redirect('exams_web:exam_list')
    
    exam = get_object_or_404(Exam, id=exam_id)
    
    # Check if exam is available
    if not exam.is_active:
        messages.error(request, 'This exam is not currently available.')
        return redirect('exams_web:exam_detail', exam_id=exam_id)
    
    # Check if user already has a session
    existing_session = ExamSession.objects.filter(
        exam=exam,
        candidate=request.user
    ).first()
    
    if existing_session:
        if existing_session.status in ['submitted', 'auto_submitted']:
            messages.info(request, 'You have already completed this exam.')
            return redirect('exams_web:exam_detail', exam_id=exam_id)
        elif existing_session.status == 'in_progress':
            # Resume existing session
            return redirect('exams_web:exam_session', session_id=existing_session.id)
        elif existing_session.status == 'paused':
            # Resume paused session
            return redirect('exams_web:exam_session', session_id=existing_session.id)
    
    # Get client IP address
    def get_client_ip(request):
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR')
        return ip
    
    # Create new session
    session = ExamSession.objects.create(
        exam=exam,
        candidate=request.user,
        status='in_progress',
        start_time=timezone.now(),
        ip_address=get_client_ip(request),
        user_agent=request.META.get('HTTP_USER_AGENT', ''),
        location_data={}
    )
    
    # Create proctoring session if exam is proctored
    if exam.is_proctored:
        from proctoring.models import ProctoringSession
        ProctoringSession.objects.get_or_create(
            exam_session=session,
            defaults={
                'status': 'active',
                'started_at': timezone.now(),
                'monitoring_config': {
                    'video_recording': True,
                    'audio_recording': exam.require_microphone,
                    'screen_recording': True,
                    'browser_monitoring': True,
                    'face_detection': exam.require_webcam,
                }
            }
        )
    
    return redirect('exams_web:exam_session', session_id=session.id)


@login_required
def exam_session_view(request, session_id):
    """
    Exam taking interface.
    """
    session = get_object_or_404(ExamSession, id=session_id)
    
    # Check permissions
    can_access = (
        request.user == session.candidate or  # Candidate can access their own session
        (request.user.role == 'examiner' and session.exam.created_by == request.user) or  # Examiner can access sessions for their exams
        request.user.role == 'admin'  # Admin can access any session
    )
    
    if not can_access:
        messages.error(request, 'You do not have permission to access this exam session.')
        return redirect('exams_web:exam_list')
    
    # Check if session is still valid
    if session.status == 'completed':
        messages.info(request, 'This exam session has been completed.')
        return redirect('exams_web:exam_detail', exam_id=session.exam.id)
    
    # Get questions for the session with related data
    questions = session.exam.questions.filter(is_active=True).select_related(
        'mcq_details', 'descriptive_details', 'coding_details'
    ).prefetch_related('mcq_details__options').order_by('order')
    
    # Apply randomization if needed
    if session.exam.randomize_questions:
        questions = list(questions)
        import random
        random.shuffle(questions)
    
    # Calculate time remaining
    elapsed_time = timezone.now() - session.start_time
    total_duration = timedelta(minutes=session.exam.duration_minutes)
    time_remaining = total_duration - elapsed_time
    
    if time_remaining.total_seconds() <= 0:
        # Time's up, auto-submit
        session.status = 'submitted'
        session.end_time = timezone.now()
        session.save()
        messages.warning(request, 'Time has expired. Your exam has been automatically submitted.')
        return redirect('exams_web:exam_results', session_id=session.id)
    
    # Determine if user is monitoring or taking the exam
    is_monitoring = request.user != session.candidate
    
    context = {
        'session': session,
        'exam': session.exam,
        'questions': questions,
        'time_remaining_seconds': int(time_remaining.total_seconds()),
        'current_question_index': 0,  # Will be managed by JavaScript
        'is_monitoring': is_monitoring,
        'can_interact': not is_monitoring,  # Only candidates can interact with the exam
    }
    
    return render(request, 'exams/exam_session.html', context)


@login_required
def exam_dashboard_view(request):
    """
    Exam dashboard showing overview and statistics.
    """
    context = {}
    
    if request.user.role == 'candidate':
        # Candidate dashboard
        available_exams = Exam.objects.filter(
            status='active',
            start_time__lte=timezone.now(),
            end_time__gte=timezone.now()
        ).count()
        
        completed_exams = ExamSession.objects.filter(
            candidate=request.user,
            status='completed'
        ).count()
        
        in_progress_exams = ExamSession.objects.filter(
            candidate=request.user,
            status='in_progress'
        ).count()
        
        recent_sessions = ExamSession.objects.filter(
            candidate=request.user
        ).select_related('exam').order_by('-created_at')[:5]
        
        context.update({
            'available_exams': available_exams,
            'completed_exams': completed_exams,
            'in_progress_exams': in_progress_exams,
            'recent_sessions': recent_sessions,
        })
    
    elif request.user.role == 'examiner':
        # Examiner dashboard
        my_exams = Exam.objects.filter(created_by=request.user)
        
        total_exams = my_exams.count()
        active_exams = my_exams.filter(status='active').count()
        draft_exams = my_exams.filter(status='draft').count()
        
        total_sessions = ExamSession.objects.filter(
            exam__created_by=request.user
        ).count()
        
        recent_exams = my_exams.order_by('-created_at')[:5]
        
        context.update({
            'total_exams': total_exams,
            'active_exams': active_exams,
            'draft_exams': draft_exams,
            'total_sessions': total_sessions,
            'recent_exams': recent_exams,
        })
    
    elif request.user.role == 'admin':
        # Admin dashboard
        total_exams = Exam.objects.count()
        active_exams = Exam.objects.filter(status='active').count()
        total_sessions = ExamSession.objects.count()
        total_candidates = ExamSession.objects.values('candidate').distinct().count()
        
        recent_exams = Exam.objects.select_related('created_by').order_by('-created_at')[:5]
        
        context.update({
            'total_exams': total_exams,
            'active_exams': active_exams,
            'total_sessions': total_sessions,
            'total_candidates': total_candidates,
            'recent_exams': recent_exams,
        })
    
    return render(request, 'exams/exam_dashboard.html', context)


# API endpoints for AJAX calls
@login_required
def exam_list_api(request):
    """
    API endpoint for exam list (for AJAX calls).
    """
    exams = Exam.objects.all()
    
    # Apply filters based on user role
    if request.user.role == 'candidate':
        exams = exams.filter(
            status='active',
            start_time__lte=timezone.now(),
            end_time__gte=timezone.now()
        )
    elif request.user.role == 'examiner':
        exams = exams.filter(created_by=request.user)
    
    serializer = ExamSerializer(exams, many=True)
    return JsonResponse({'exams': serializer.data})


@login_required
def exam_results_view(request, session_id):
    """
    Display exam results for a completed session.
    """
    session = get_object_or_404(ExamSession, id=session_id)
    
    # Check permissions
    if request.user != session.candidate and request.user.role not in ['examiner', 'admin']:
        messages.error(request, 'You do not have permission to view these results.')
        return redirect('exams_web:exam_list')
    
    # Check if session is completed
    if session.status not in ['submitted', 'auto_submitted']:
        messages.error(request, 'This exam session is not yet completed.')
        return redirect('exams_web:exam_detail', exam_id=session.exam.id)
    
    # Calculate results (simplified for demo)
    exam = session.exam
    questions = exam.questions.all().order_by('order')
    
    # Mock results for demonstration
    import random
    total_questions = questions.count()
    
    # Fix: Ensure min_correct is not greater than total_questions
    min_correct = max(0, min(int(total_questions * 0.4), total_questions - 1))
    max_correct = max(min_correct, total_questions)
    correct_answers = random.randint(min_correct, max_correct) if total_questions > 0 else 0
    
    score = (correct_answers / total_questions) * 100 if total_questions > 0 else 0
    passing_score = (exam.passing_marks / exam.total_marks) * 100 if exam.total_marks > 0 else 60
    
    # Generate mock question results
    question_results = []
    for i, question in enumerate(questions):
        is_correct = i < correct_answers
        status = 'correct' if is_correct else 'incorrect'
        earned_points = question.points if is_correct else 0
        
        # Mock answers
        if question.question_type == 'mcq' and question.mcq_details:
            options = list(question.mcq_details.options.all())
            if options:
                correct_option = next((opt for opt in options if opt.is_correct), options[0])
                user_option = correct_option if is_correct else random.choice(options)
                
                result = {
                    'question': question,
                    'status': status,
                    'earned_points': earned_points,
                    'user_answer': user_option.id,
                    'user_answer_text': user_option.content,
                    'correct_answer_text': correct_option.content,
                }
            else:
                result = {
                    'question': question,
                    'status': 'incorrect',
                    'earned_points': 0,
                    'user_answer': None,
                    'user_answer_text': 'No answer provided',
                    'correct_answer_text': 'No options available',
                }
        else:
            # Descriptive question
            result = {
                'question': question,
                'status': status,
                'earned_points': earned_points,
                'user_answer': 'Sample descriptive answer...' if is_correct else 'Incomplete answer',
                'feedback': 'Good answer!' if is_correct else 'Needs improvement in key concepts.',
            }
        
        question_results.append(result)
    
    # Calculate time taken (mock)
    # Fix: Ensure min_time is not greater than duration_minutes
    min_time = min(20, exam.duration_minutes - 5) if exam.duration_minutes > 5 else 1
    max_time = max(min_time, exam.duration_minutes)
    time_taken = f"{random.randint(min_time, max_time)} minutes"
    
    context = {
        'session': session,
        'exam': exam,
        'score': score,
        'passing_score': passing_score,
        'correct_answers': correct_answers,
        'total_questions': total_questions,
        'time_taken': time_taken,
        'question_results': question_results,
    }
    
    return render(request, 'exams/exam_results.html', context)