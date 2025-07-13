# =====================================================
# evaluation/urls.py
# =====================================================
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    EvaluationDatasetViewSet, EvaluationTaskViewSet,
    ModelBenchmarkViewSet, EvaluationReportViewSet
)

router = DefaultRouter()
router.register(r'datasets', EvaluationDatasetViewSet)
router.register(r'tasks', EvaluationTaskViewSet)
router.register(r'benchmarks', ModelBenchmarkViewSet)
router.register(r'reports', EvaluationReportViewSet, basename='report')

urlpatterns = [
    path('', include(router.urls)),
]
