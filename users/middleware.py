"""
Custom middleware for the Proctored Exam Platform.
"""

from django.shortcuts import redirect
from django.urls import reverse
from django.http import HttpResponse
import re


class APIRedirectMiddleware:
    """
    Middleware to redirect API URLs to web interface URLs.
    This helps users who accidentally try to access API endpoints in browser.
    """
    
    def __init__(self, get_response):
        self.get_response = get_response
        
    def __call__(self, request):
        # Check if user is trying to access API endpoints in browser
        if request.path.startswith('/api/v1/') and self.is_browser_request(request):
            return self.redirect_to_web_interface(request)
            
        response = self.get_response(request)
        return response
    
    def is_browser_request(self, request):
        """Check if request is from a browser (not API client)."""
        accept_header = request.META.get('HTTP_ACCEPT', '')
        user_agent = request.META.get('HTTP_USER_AGENT', '')
        
        # Browser requests typically accept text/html
        is_browser = 'text/html' in accept_header
        # API clients typically don't have these user agents
        is_api_client = any(client in user_agent.lower() for client in [
            'curl', 'wget', 'postman', 'insomnia', 'httpie'
        ])
        
        return is_browser and not is_api_client
    
    def redirect_to_web_interface(self, request):
        """Redirect API URLs to corresponding web interface URLs."""
        path = request.path
        
        # Redirect /api/v1/exams/ID/ to /exams/ID/
        exam_match = re.match(r'/api/v1/exams/(\d+)/?', path)
        if exam_match:
            exam_id = exam_match.group(1)
            return redirect(f'/exams/{exam_id}/')
        
        # Redirect /api/v1/exams/ to /exams/
        if path.startswith('/api/v1/exams'):
            return redirect('/exams/')
        
        # Redirect /api/v1/ to home with helpful message
        if path == '/api/v1/' or path == '/api/v1':
            return redirect('/?api_redirect=1')
        
        # For other API endpoints, show helpful error page
        return HttpResponse(
            self.get_api_redirect_page(request),
            content_type='text/html',
            status=404
        )
    
    def get_api_redirect_page(self, request):
        """Generate helpful redirect page for API endpoints."""
        return f"""
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>API Endpoint Accessed in Browser</title>
            <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css" rel="stylesheet">
            <style>
                body {{
                    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                    min-height: 100vh;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    margin: 0;
                    color: white;
                }}
                .container {{
                    max-width: 600px;
                    text-align: center;
                    padding: 2rem;
                }}
                .icon {{
                    font-size: 4rem;
                    margin-bottom: 1rem;
                    opacity: 0.8;
                }}
                h1 {{
                    font-size: 2rem;
                    margin-bottom: 1rem;
                }}
                p {{
                    font-size: 1.1rem;
                    margin-bottom: 2rem;
                    opacity: 0.9;
                    line-height: 1.6;
                }}
                .redirect-box {{
                    background: rgba(255, 255, 255, 0.1);
                    backdrop-filter: blur(10px);
                    border-radius: 12px;
                    padding: 1.5rem;
                    margin: 2rem 0;
                    border: 1px solid rgba(255, 255, 255, 0.2);
                }}
                .url-example {{
                    font-family: 'Monaco', 'Menlo', monospace;
                    background: rgba(255, 255, 255, 0.2);
                    padding: 0.5rem 1rem;
                    border-radius: 6px;
                    margin: 0.5rem 0;
                    font-size: 0.9rem;
                }}
                .btn {{
                    display: inline-flex;
                    align-items: center;
                    gap: 0.5rem;
                    padding: 1rem 2rem;
                    background: white;
                    color: #667eea;
                    text-decoration: none;
                    border-radius: 8px;
                    font-weight: 600;
                    margin: 0.5rem;
                    transition: all 0.3s ease;
                }}
                .btn:hover {{
                    transform: translateY(-2px);
                    box-shadow: 0 8px 15px rgba(0, 0, 0, 0.2);
                    text-decoration: none;
                    color: #5a67d8;
                }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="icon">
                    <i class="fas fa-code"></i>
                </div>
                <h1>API Endpoint Detected</h1>
                <p>
                    You're trying to access an API endpoint in your browser. 
                    This platform uses Django templates for the web interface.
                </p>
                
                <div class="redirect-box">
                    <h3>You tried to access:</h3>
                    <div class="url-example">{request.path}</div>
                    
                    <h3>Try these instead:</h3>
                    <div class="url-example">http://127.0.0.1:8000/exams/</div>
                    <div class="url-example">http://127.0.0.1:8000/exams/1/</div>
                </div>
                
                <a href="/" class="btn">
                    <i class="fas fa-home"></i>
                    Go to Home Page
                </a>
                <a href="/exams/" class="btn">
                    <i class="fas fa-list"></i>
                    Browse Exams
                </a>
                <a href="/start/" class="btn">
                    <i class="fas fa-question-circle"></i>
                    Getting Started Guide
                </a>
            </div>
        </body>
        </html>
        """


class SecurityHeadersMiddleware:
    """
    Add security headers to responses.
    """
    
    def __init__(self, get_response):
        self.get_response = get_response
        
    def __call__(self, request):
        response = self.get_response(request)
        
        # Add security headers
        response['X-Content-Type-Options'] = 'nosniff'
        response['X-Frame-Options'] = 'DENY'
        response['X-XSS-Protection'] = '1; mode=block'
        response['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        
        return response