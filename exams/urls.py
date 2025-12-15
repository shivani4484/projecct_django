"""
URL configuration for exam APIs.
"""

from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_nested import routers
from .views import ExamViewSet, QuestionViewSet, ExamSessionViewSet

app_name = 'exams'

# Create main router
router = DefaultRouter()
router.register(r'exams', ExamViewSet, basename='exam')
router.register(r'sessions', ExamSessionViewSet, basename='session')

# Create nested router for questions under exams
exams_router = routers.NestedDefaultRouter(router, r'exams', lookup='exam')
exams_router.register(r'questions', QuestionViewSet, basename='exam-questions')

urlpatterns = [
    path('', include(router.urls)),
    path('', include(exams_router.urls)),
]