"""
URL configuration for evaluation app.
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter

from .views import (
    ExamResultViewSet, AnswerEvaluationViewSet, GradingQueueViewSet,
    ShortlistCriteriaViewSet, EvaluationReportViewSet
)

app_name = 'evaluation'

router = DefaultRouter()
router.register(r'results', ExamResultViewSet, basename='examresult')
router.register(r'answer-evaluations', AnswerEvaluationViewSet, basename='answerevaluation')
router.register(r'grading-queue', GradingQueueViewSet, basename='gradingqueue')
router.register(r'shortlist-criteria', ShortlistCriteriaViewSet, basename='shortlistcriteria')
router.register(r'reports', EvaluationReportViewSet, basename='evaluationreport')

urlpatterns = [
    path('', include(router.urls)),
]