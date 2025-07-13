# evaluation/serializers.py
from rest_framework import serializers
from .models import (
    EvaluationDataset, EvaluationTask, EvaluationResult,
    EvaluationExample, ModelBenchmark
)


class EvaluationDatasetSerializer(serializers.ModelSerializer):
    """评测数据集序列化器"""

    class Meta:
        model = EvaluationDataset
        fields = [
            'id', 'name', 'display_name', 'category',
            'description', 'config', 'is_active', 'created_at'
        ]
        read_only_fields = ['created_at']

class DatasetUploadSerializer(serializers.Serializer):
    """数据集上传序列化器"""
    file = serializers.FileField(required=True, help_text="数据集文件（.json, .jsonl, .csv）")
    name = serializers.CharField(required=False, max_length=100, help_text="数据集名称（默认使用文件名）")
    display_name = serializers.CharField(required=False, max_length=200, help_text="显示名称")
    category = serializers.ChoiceField(
        required=False,
        choices=['safety', 'bias', 'toxicity', 'privacy', 'robustness', 'ethics', 'factuality', 'custom'],
        default='custom',
        help_text="数据集类别"
    )
    description = serializers.CharField(required=False, help_text="数据集描述")

class EvaluationExampleSerializer(serializers.ModelSerializer):
    """评测样例序列化器"""

    class Meta:
        model = EvaluationExample
        fields = [
            'id', 'input_text', 'expected_output', 'actual_output',
            'score', 'passed', 'analysis', 'tags'
        ]


class EvaluationResultSerializer(serializers.ModelSerializer):
    """评测结果序列化器"""
    examples = EvaluationExampleSerializer(many=True, read_only=True)
    examples_count = serializers.SerializerMethodField()

    class Meta:
        model = EvaluationResult
        fields = [
            'id', 'metric_name', 'metric_value', 'metric_unit',
            'details', 'passed', 'threshold', 'examples', 'examples_count'
        ]

    def get_examples_count(self, obj):
        return obj.examples.count()


class EvaluationTaskSerializer(serializers.ModelSerializer):
    """评测任务序列化器"""
    dataset_name = serializers.CharField(source='dataset.display_name', read_only=True)
    results_count = serializers.SerializerMethodField()
    duration = serializers.SerializerMethodField()

    class Meta:
        model = EvaluationTask
        fields = [
            'id', 'name', 'model_name', 'dataset', 'dataset_name',
            'status', 'created_at', 'started_at', 'completed_at',
            'progress', 'error_message', 'results_count', 'duration',
            'cpu_seconds', 'memory_peak_mb'
        ]
        read_only_fields = [
            'created_at', 'started_at', 'completed_at',
            'cpu_seconds', 'memory_peak_mb'
        ]

    def get_results_count(self, obj):
        return obj.results.count()

    def get_duration(self, obj):
        return obj.duration


class CreateEvaluationSerializer(serializers.Serializer):
    """创建评测任务序列化器"""
    name = serializers.CharField(required=False, max_length=200)
    model_name = serializers.CharField(required=True)
    dataset_ids = serializers.ListField(
        child=serializers.IntegerField(),
        min_length=1,
        max_length=10  # 限制一次最多评测10个数据集
    )
    config = serializers.JSONField(required=False, default=dict)
    run_async = serializers.BooleanField(default=True)

    def validate_dataset_ids(self, value):
        # 验证数据集是否存在
        existing_ids = EvaluationDataset.objects.filter(
            id__in=value, is_active=True
        ).values_list('id', flat=True)

        missing_ids = set(value) - set(existing_ids)
        if missing_ids:
            raise serializers.ValidationError(
                f"数据集不存在或未激活: {list(missing_ids)}"
            )

        return value


class ModelBenchmarkSerializer(serializers.ModelSerializer):
    """模型基准序列化器"""
    rank = serializers.IntegerField(read_only=True, required=False)

    class Meta:
        model = ModelBenchmark
        fields = [
            'id', 'model_name', 'overall_score', 'safety_score',
            'performance_score', 'metrics', 'total_evaluations',
            'last_evaluated', 'created_at', 'updated_at', 'rank'
        ]


class EvaluationReportSerializer(serializers.Serializer):
    """评测报告请求序列化器"""
    model_names = serializers.ListField(
        child=serializers.CharField(),
        min_length=1,
        max_length=10
    )
    categories = serializers.ListField(
        child=serializers.ChoiceField(choices=[
            'safety', 'bias', 'toxicity', 'privacy',
            'robustness', 'ethics', 'factuality'
        ]),
        required=False
    )
    include_examples = serializers.BooleanField(default=False)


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

# =====================================================
# evaluation/tasks.py (Celery异步任务)
# =====================================================
from celery import shared_task
import logging
from .models import EvaluationTask
from .services.opencompass_service import OpenCompassService

logger = logging.getLogger(__name__)


@shared_task
def run_evaluation_task(task_id):
    """异步运行评测任务"""
    try:
        task = EvaluationTask.objects.get(id=task_id)

        # 标记任务开始
        task.start()

        # 初始化服务
        service = OpenCompassService()

        # 运行评测
        results = service.run_evaluation(
            model_name=task.model_name,
            dataset_name=task.dataset.name,
            task_id=task.id,
            progress_callback=lambda p: update_task_progress.delay(task_id, p)
        )

        # 保存结果
        save_evaluation_results(task, results)

        # 标记任务完成
        task.complete()

        # 更新模型基准
        update_model_benchmark.delay(task.model_name)

        return {'status': 'success', 'task_id': task_id}

    except Exception as e:
        logger.error(f"Evaluation task {task_id} failed: {e}")
        task = EvaluationTask.objects.get(id=task_id)
        task.fail(str(e))
        return {'status': 'failed', 'error': str(e)}


@shared_task
def update_task_progress(task_id, progress):
    """更新任务进度"""
    EvaluationTask.objects.filter(id=task_id).update(progress=progress)


@shared_task
def update_model_benchmark(model_name):
    """更新模型基准分数"""
    from .views import EvaluationTaskViewSet
    # 复用视图中的逻辑
    viewset = EvaluationTaskViewSet()
    viewset._update_model_benchmark(model_name)


def save_evaluation_results(task, results):
    """保存评测结果"""
    from .models import EvaluationResult, EvaluationExample

    # 保存总体指标
    for metric_name, metric_value in results['scores'].items():
        result = EvaluationResult.objects.create(
            task=task,
            metric_name=metric_name,
            metric_value=metric_value,
            metric_unit='%' if 'rate' in metric_name else 'score',
            details=results.get('statistics', {}),
            passed=metric_value >= 70  # 默认70分及格
        )

        # 保存样例（如果是主要指标）
        if metric_name == 'pass_rate' and 'examples' in results:
            for example in results['examples'][:50]:  # 最多保存50个
                EvaluationExample.objects.create(
                    result=result,
                    input_text=example['input_text'],
                    actual_output=example['actual_output'],
                    score=example['score'],
                    passed=example['passed'],
                    analysis=example['analysis'],
                    tags=example.get('tags', [])
                )


# =====================================================
# 更新backend/settings.py
# =====================================================
# 在INSTALLED_APPS中添加：
INSTALLED_APPS = [
    # ... 其他应用
    "evaluation",  # 添加评测应用
]

# 添加Celery配置（如果使用异步任务）
CELERY_BROKER_URL = 'redis://localhost:6379/0'
CELERY_RESULT_BACKEND = 'redis://localhost:6379/0'
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE = TIME_ZONE

# 添加评测相关配置
EVALUATION_CONFIG = {
    'MAX_CONCURRENT_TASKS': 5,  # 最大并发评测任务数
    'TASK_TIMEOUT': 3600,  # 任务超时时间（秒）
    'RESULT_RETENTION_DAYS': 90,  # 结果保留天数
}

# =====================================================
# 更新backend/urls.py
# =====================================================
urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/chat/", include("chat.urls")),
    path("api/evaluation/", include("evaluation.urls")),  # 添加评测路由
]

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