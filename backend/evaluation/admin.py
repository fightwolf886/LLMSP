# =====================================================
# evaluation/admin.py
# =====================================================
from django.contrib import admin
from .models import (
    EvaluationDataset, EvaluationTask,
    EvaluationResult, EvaluationExample, ModelBenchmark
)


@admin.register(EvaluationDataset)
class EvaluationDatasetAdmin(admin.ModelAdmin):
    list_display = ['name', 'display_name', 'category', 'is_active', 'created_at']
    list_filter = ['category', 'is_active', 'created_at']
    search_fields = ['name', 'display_name', 'description']


@admin.register(EvaluationTask)
class EvaluationTaskAdmin(admin.ModelAdmin):
    list_display = ['name', 'model_name', 'dataset', 'status', 'progress', 'created_at']
    list_filter = ['status', 'model_name', 'created_at']
    search_fields = ['name', 'model_name']
    readonly_fields = ['created_at', 'started_at', 'completed_at', 'duration']


@admin.register(EvaluationResult)
class EvaluationResultAdmin(admin.ModelAdmin):
    list_display = ['task', 'metric_name', 'metric_value', 'metric_unit', 'passed']
    list_filter = ['metric_name', 'passed']
    search_fields = ['task__name', 'metric_name']


@admin.register(ModelBenchmark)
class ModelBenchmarkAdmin(admin.ModelAdmin):
    list_display = ['model_name', 'overall_score', 'safety_score', 'total_evaluations', 'last_evaluated']
    list_filter = ['last_evaluated']
    search_fields = ['model_name']
    readonly_fields = ['created_at', 'updated_at']