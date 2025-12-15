"""
Web-based views for user registration, login, and dashboard.
"""

from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db.models import Count
import json

User = get_user_model()


def register_view(request):
    """
    Web-based user registration view.
    """
    if request.method == 'POST':
        try:
            # Get form data
            username = request.POST.get('username')
            email = request.POST.get('email')
            password = request.POST.get('password')
            confirm_password = request.POST.get('confirm_password')
            role = request.POST.get('role', 'candidate')
            
            # Basic validation
            if not all([username, email, password, confirm_password]):
                messages.error(request, 'All fields are required.')
                return render(request, 'auth/register.html')
            
            if password != confirm_password:
                messages.error(request, 'Passwords do not match.')
                return render(request, 'auth/register.html')
            
            if len(password) < 8:
                messages.error(request, 'Password must be at least 8 characters long.')
                return render(request, 'auth/register.html')
            
            # Check if user already exists
            if User.objects.filter(username=username).exists():
                messages.error(request, 'Username already exists.')
                return render(request, 'auth/register.html')
            
            if User.objects.filter(email=email).exists():
                messages.error(request, 'Email already exists.')
                return render(request, 'auth/register.html')
            
            # Create user
            user = User.objects.create_user(
                username=username,
                email=email,
                password=password,
                role=role,
                is_verified=True  # Auto-verify for demo purposes
            )
            
            messages.success(request, 'Registration successful! You can now log in.')
            return redirect('login')
            
        except Exception as e:
            messages.error(request, f'Registration failed: {str(e)}')
            return render(request, 'auth/register.html')
    
    return render(request, 'auth/register.html')


def login_view(request):
    """
    Web-based user login view.
    """
    if request.user.is_authenticated:
        return redirect('dashboard')
    
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        
        if not username or not password:
            messages.error(request, 'Username and password are required.')
            return render(request, 'auth/login.html')
        
        # Try to authenticate with username
        user = authenticate(request, username=username, password=password)
        
        # If username auth fails, try with email
        if not user:
            try:
                user_obj = User.objects.get(email=username)
                user = authenticate(request, username=user_obj.username, password=password)
            except User.DoesNotExist:
                pass
        
        if user:
            if user.is_active:
                login(request, user)
                messages.success(request, f'Welcome back, {user.username}!')
                
                # Redirect based on user role
                if user.role == 'admin':
                    return redirect('/admin/')
                else:
                    return redirect('dashboard')
            else:
                messages.error(request, 'Your account is disabled.')
        else:
            messages.error(request, 'Invalid username/email or password.')
    
    return render(request, 'auth/login.html')


def logout_view(request):
    """
    User logout view.
    """
    logout(request)
    messages.success(request, 'You have been logged out successfully.')
    return redirect('home')


@login_required
def dashboard_view(request):
    """
    User dashboard view.
    """
    user = request.user
    
    # Get user-specific data based on role
    context = {
        'user': user,
        'role': user.role,
    }
    
    if user.role == 'candidate':
        # Get candidate-specific data
        from exams.models import ExamSession, Exam
        
        # Available exams
        available_exams = Exam.objects.filter(
            status='active'
        ).order_by('-created_at')[:5]
        
        # Recent exam sessions
        recent_sessions = ExamSession.objects.filter(
            candidate=user
        ).order_by('-created_at')[:5]
        
        context.update({
            'available_exams': available_exams,
            'recent_sessions': recent_sessions,
        })
        
        return render(request, 'dashboard/candidate.html', context)
    
    elif user.role == 'examiner':
        # Get examiner-specific data
        from exams.models import Exam, ExamSession
        
        # Exams created by this examiner
        my_exams = Exam.objects.filter(
            created_by=user
        ).order_by('-created_at')[:5]
        
        # Recent exam sessions for my exams
        recent_sessions = ExamSession.objects.filter(
            exam__created_by=user
        ).order_by('-created_at')[:5]
        
        context.update({
            'my_exams': my_exams,
            'recent_sessions': recent_sessions,
        })
        
        return render(request, 'dashboard/examiner.html', context)
    
    elif user.role == 'admin':
        # Redirect admins to custom admin dashboard
        return redirect('admin_dashboard')
    
    # Default dashboard
    return render(request, 'dashboard/default.html', context)


def profile_view(request):
    """
    User profile view.
    """
    if not request.user.is_authenticated:
        return redirect('login')
    
    if request.method == 'POST':
        user = request.user
        
        # Update profile information
        first_name = request.POST.get('first_name', '')
        last_name = request.POST.get('last_name', '')
        email = request.POST.get('email', '')
        
        if email and email != user.email:
            if User.objects.filter(email=email).exclude(id=user.id).exists():
                messages.error(request, 'Email already exists.')
            else:
                user.email = email
        
        user.first_name = first_name
        user.last_name = last_name
        user.save()
        
        messages.success(request, 'Profile updated successfully.')
    
    return render(request, 'auth/profile.html', {'user': request.user})


@login_required
def admin_dashboard_view(request):
    """
    Admin dashboard with system statistics.
    """
    if request.user.role != 'admin':
        messages.error(request, 'Access denied. Admin privileges required.')
        return redirect('dashboard')
    
    # Import models
    from exams.models import Exam, ExamSession
    
    # Calculate statistics
    total_users = User.objects.count()
    total_exams = Exam.objects.count()
    active_sessions = ExamSession.objects.filter(status='in_progress').count()
    
    # Calculate completion rate
    total_sessions = ExamSession.objects.count()
    completed_sessions = ExamSession.objects.filter(
        status__in=['submitted', 'auto_submitted']
    ).count()
    completion_rate = round((completed_sessions / total_sessions * 100) if total_sessions > 0 else 0)
    
    context = {
        'total_users': total_users,
        'total_exams': total_exams,
        'active_sessions': active_sessions,
        'completion_rate': completion_rate,
    }
    
    return render(request, 'admin_dashboard.html', context)