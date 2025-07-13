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




