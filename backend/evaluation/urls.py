# evaluation/urls.py
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    EvaluationDatasetViewSet,
    EvaluationConfigViewSet,
    EvaluationTaskViewSet,
    ModelBenchmarkViewSet
)

router = DefaultRouter()
router.register(r'datasets', EvaluationDatasetViewSet)
router.register(r'configs', EvaluationConfigViewSet)
router.register(r'tasks', EvaluationTaskViewSet)
router.register(r'benchmarks', ModelBenchmarkViewSet)

urlpatterns = [
    path('', include(router.urls)),
]