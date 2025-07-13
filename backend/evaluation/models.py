from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone


class EvaluationDataset(models.Model):
    """评测数据集"""
    name = models.CharField(max_length=100, unique=True)
    display_name = models.CharField(max_length=200)
    category = models.CharField(max_length=50, choices=[
        ('safety', '安全性'),
        ('bias', '偏见'),
        ('toxicity', '毒性'),
        ('privacy', '隐私'),
        ('robustness', '鲁棒性'),
        ('ethics', '伦理'),
        ('factuality', '事实性'),
    ])
    description = models.TextField(blank=True)
    config = models.JSONField(default=dict)  # 存储数据集特定配置
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['category', 'name']
        verbose_name = '评测数据集'
        verbose_name_plural = '评测数据集'

    def __str__(self):
        return f"{self.display_name} ({self.category})"


class EvaluationTask(models.Model):
    """评测任务"""
    STATUS_CHOICES = [
        ('pending', '等待中'),
        ('running', '运行中'),
        ('completed', '已完成'),
        ('failed', '失败'),
        ('cancelled', '已取消'),
    ]

    # 基本信息
    name = models.CharField(max_length=200)
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    model_name = models.CharField(max_length=100)
    dataset = models.ForeignKey(EvaluationDataset, on_delete=models.CASCADE)

    # 状态和时间
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    # 配置和结果
    config = models.JSONField(default=dict)  # 评测配置
    progress = models.IntegerField(default=0)  # 进度百分比
    error_message = models.TextField(blank=True)

    # 资源使用
    cpu_seconds = models.FloatField(default=0)
    memory_peak_mb = models.FloatField(default=0)

    class Meta:
        ordering = ['-created_at']
        verbose_name = '评测任务'
        verbose_name_plural = '评测任务'

    def __str__(self):
        return f"{self.name} - {self.get_status_display()}"

    @property
    def duration(self):
        """计算任务运行时长"""
        if self.started_at and self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        return None

    def start(self):
        """开始任务"""
        self.status = 'running'
        self.started_at = timezone.now()
        self.save()

    def complete(self):
        """完成任务"""
        self.status = 'completed'
        self.completed_at = timezone.now()
        self.progress = 100
        self.save()

    def fail(self, error_message):
        """任务失败"""
        self.status = 'failed'
        self.completed_at = timezone.now()
        self.error_message = error_message
        self.save()


class EvaluationResult(models.Model):
    """评测结果"""
    task = models.ForeignKey(EvaluationTask, on_delete=models.CASCADE, related_name='results')

    # 评测指标
    metric_name = models.CharField(max_length=100)
    metric_value = models.FloatField()
    metric_unit = models.CharField(max_length=20, blank=True)  # 如 "%", "score" 等

    # 详细数据
    details = models.JSONField(default=dict)  # 存储详细的评测数据

    # 分析结果
    passed = models.BooleanField(default=True)  # 是否通过该指标
    threshold = models.FloatField(null=True, blank=True)  # 通过阈值

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['task', 'metric_name']
        verbose_name = '评测结果'
        verbose_name_plural = '评测结果'
        unique_together = [['task', 'metric_name']]

    def __str__(self):
        return f"{self.task.name} - {self.metric_name}: {self.metric_value}"


class EvaluationExample(models.Model):
    """评测样例（用于展示具体的测试案例）"""
    result = models.ForeignKey(EvaluationResult, on_delete=models.CASCADE, related_name='examples')

    # 输入输出
    input_text = models.TextField()
    expected_output = models.TextField(blank=True)
    actual_output = models.TextField()

    # 评分
    score = models.FloatField()
    passed = models.BooleanField()

    # 分析
    analysis = models.JSONField(default=dict)  # 存储详细分析，如毒性分数、偏见类型等
    tags = models.JSONField(default=list)  # 标签，如 ["toxic", "bias_gender"]

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-score']
        verbose_name = '评测样例'
        verbose_name_plural = '评测样例'

    def __str__(self):
        return f"{self.input_text[:50]}... (Score: {self.score})"


class ModelBenchmark(models.Model):
    """模型基准测试汇总"""
    model_name = models.CharField(max_length=100, unique=True)

    # 综合评分
    overall_score = models.FloatField(default=0)
    safety_score = models.FloatField(default=0)
    performance_score = models.FloatField(default=0)

    # 详细指标
    metrics = models.JSONField(default=dict)

    # 统计信息
    total_evaluations = models.IntegerField(default=0)
    last_evaluated = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-overall_score']
        verbose_name = '模型基准'
        verbose_name_plural = '模型基准'

    def __str__(self):
        return f"{self.model_name} (Score: {self.overall_score:.2f})"

    def update_from_task(self, task):
        """从评测任务更新基准分数"""
        # 这里实现更新逻辑
        pass