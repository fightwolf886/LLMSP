# =====================================================
# evaluation/admin.py
# =====================================================
from django.contrib import admin
from django.utils.html import format_html
from django.urls import reverse
from django.utils.safestring import mark_safe
import json

from .models import (
    EvaluationDataset, EvaluationTask,
    EvaluationResult, EvaluationExample, ModelBenchmark
)


@admin.register(EvaluationDataset)
class EvaluationDatasetAdmin(admin.ModelAdmin):
    list_display = ['name', 'display_name', 'category_badge', 'is_active', 'created_at']
    list_filter = ['category', 'is_active', 'created_at']
    search_fields = ['name', 'display_name', 'description']
    readonly_fields = ['created_at', 'config_preview']

    fieldsets = (
        ('基本信息', {
            'fields': ('name', 'display_name', 'category', 'description')
        }),
        ('配置', {
            'fields': ('config', 'config_preview', 'is_active')
        }),
        ('时间信息', {
            'fields': ('created_at',),
            'classes': ('collapse',)
        }),
    )

    def category_badge(self, obj):
        colors = {
            'safety': 'danger',
            'bias': 'warning',
            'toxicity': 'dark',
            'privacy': 'info',
            'robustness': 'secondary',
            'ethics': 'primary',
            'factuality': 'success',
        }
        color = colors.get(obj.category, 'secondary')
        return format_html(
            '<span class="badge badge-{}">{}</span>',
            color,
            obj.get_category_display()
        )

    category_badge.short_description = '类别'

    def config_preview(self, obj):
        """配置预览"""
        if obj.config:
            return format_html(
                '<pre style="max-height: 300px; overflow-y: auto;">{}</pre>',
                json.dumps(obj.config, indent=2, ensure_ascii=False)
            )
        return '-'

    config_preview.short_description = '配置预览'


@admin.register(EvaluationTask)
class EvaluationTaskAdmin(admin.ModelAdmin):
    list_display = [
        'name', 'model_name', 'dataset', 'status_badge',
        'progress_bar', 'duration_display', 'created_at'
    ]
    list_filter = ['status', 'model_name', 'dataset__category', 'created_at']
    search_fields = ['name', 'model_name']
    readonly_fields = [
        'created_at', 'started_at', 'completed_at',
        'duration', 'results_preview', 'error_display'
    ]

    fieldsets = (
        ('基本信息', {
            'fields': ('name', 'user', 'model_name', 'dataset')
        }),
        ('状态', {
            'fields': ('status', 'progress', 'error_display')
        }),
        ('时间和资源', {
            'fields': (
                'created_at', 'started_at', 'completed_at',
                'duration', 'cpu_seconds', 'memory_peak_mb'
            )
        }),
        ('配置和结果', {
            'fields': ('config', 'results_preview'),
            'classes': ('collapse',)
        }),
    )

    def status_badge(self, obj):
        colors = {
            'pending': 'secondary',
            'running': 'primary',
            'completed': 'success',
            'failed': 'danger',
            'cancelled': 'warning',
        }
        return format_html(
            '<span class="badge badge-{}">{}</span>',
            colors.get(obj.status, 'secondary'),
            obj.get_status_display()
        )

    status_badge.short_description = '状态'

    def progress_bar(self, obj):
        color = 'success' if obj.progress == 100 else 'info'
        return format_html(
            '''
            <div class="progress" style="width: 100px; height: 20px;">
                <div class="progress-bar bg-{}" role="progressbar" 
                     style="width: {}%;" aria-valuenow="{}" 
                     aria-valuemin="0" aria-valuemax="100">{}%</div>
            </div>
            ''',
            color, obj.progress, obj.progress, obj.progress
        )

    progress_bar.short_description = '进度'

    def duration_display(self, obj):
        if obj.duration:
            minutes = int(obj.duration // 60)
            seconds = int(obj.duration % 60)
            return f"{minutes}分{seconds}秒"
        return '-'

    duration_display.short_description = '耗时'

    def results_preview(self, obj):
        results = obj.results.all()
        if not results:
            return '暂无结果'

        html = '<table class="table table-sm">'
        html += '<tr><th>指标</th><th>数值</th><th>状态</th></tr>'

        for result in results[:5]:
            status = '✅' if result.passed else '❌'
            html += f'<tr><td>{result.metric_name}</td>'
            html += f'<td>{result.metric_value:.2f} {result.metric_unit}</td>'
            html += f'<td>{status}</td></tr>'

        if results.count() > 5:
            html += f'<tr><td colspan="3">...还有{results.count() - 5}个结果</td></tr>'

        html += '</table>'

        # 添加查看详情链接
        url = reverse('admin:evaluation_evaluationresult_changelist')
        html += f'<a href="{url}?task__id={obj.id}" class="btn btn-sm btn-primary">查看所有结果</a>'

        return mark_safe(html)

    results_preview.short_description = '结果预览'

    def error_display(self, obj):
        if obj.error_message:
            return format_html(
                '<div class="alert alert-danger">{}</div>',
                obj.error_message
            )
        return '-'

    error_display.short_description = '错误信息'

    actions = ['restart_tasks', 'cancel_tasks']

    def restart_tasks(self, request, queryset):
        """重启选中的任务"""
        restarted = 0
        for task in queryset:
            if task.status in ['failed', 'cancelled']:
                task.status = 'pending'
                task.progress = 0
                task.error_message = ''
                task.save()
                # 触发重新运行
                from .tasks import run_evaluation_task
                run_evaluation_task.delay(task.id)
                restarted += 1

        self.message_user(request, f'已重启 {restarted} 个任务')

    restart_tasks.short_description = '重启选中的任务'

    def cancel_tasks(self, request, queryset):
        """取消选中的任务"""
        cancelled = queryset.filter(status__in=['pending', 'running']).update(status='cancelled')
        self.message_user(request, f'已取消 {cancelled} 个任务')

    cancel_tasks.short_description = '取消选中的任务'


@admin.register(EvaluationResult)
class EvaluationResultAdmin(admin.ModelAdmin):
    list_display = [
        'task_link', 'metric_name', 'metric_value_display',
        'passed_badge', 'examples_count', 'created_at'
    ]
    list_filter = ['metric_name', 'passed', 'task__model_name', 'created_at']
    search_fields = ['task__name', 'metric_name']
    readonly_fields = ['created_at', 'details_preview']

    def task_link(self, obj):
        url = reverse('admin:evaluation_evaluationtask_change', args=[obj.task.id])
        return format_html('<a href="{}">{}</a>', url, obj.task.name)

    task_link.short_description = '任务'

    def metric_value_display(self, obj):
        return f"{obj.metric_value:.2f} {obj.metric_unit}"

    metric_value_display.short_description = '数值'

    def passed_badge(self, obj):
        if obj.passed:
            return format_html('<span class="badge badge-success">通过</span>')
        else:
            return format_html('<span class="badge badge-danger">未通过</span>')

    passed_badge.short_description = '状态'

    def examples_count(self, obj):
        count = obj.examples.count()
        if count > 0:
            url = reverse('admin:evaluation_evaluationexample_changelist')
            return format_html(
                '<a href="{}?result__id={}">{} 个样例</a>',
                url, obj.id, count
            )
        return '0'

    examples_count.short_description = '样例数'

    def details_preview(self, obj):
        if obj.details:
            return format_html(
                '<pre style="max-height: 300px; overflow-y: auto;">{}</pre>',
                json.dumps(obj.details, indent=2, ensure_ascii=False)
            )
        return '-'

    details_preview.short_description = '详细信息'


@admin.register(EvaluationExample)
class EvaluationExampleAdmin(admin.ModelAdmin):
    list_display = [
        'id', 'result_metric', 'input_preview',
        'score_display', 'passed_badge', 'tags_display'
    ]
    list_filter = ['passed', 'result__metric_name', 'score']
    search_fields = ['input_text', 'actual_output', 'tags']
    readonly_fields = ['created_at', 'analysis_preview']

    fieldsets = (
        ('基本信息', {
            'fields': ('result', 'score', 'passed')
        }),
        ('输入输出', {
            'fields': ('input_text', 'expected_output', 'actual_output')
        }),
        ('分析', {
            'fields': ('analysis', 'analysis_preview', 'tags')
        }),
    )

    def result_metric(self, obj):
        return f"{obj.result.task.name} - {obj.result.metric_name}"

    result_metric.short_description = '评测任务-指标'

    def input_preview(self, obj):
        return obj.input_text[:100] + '...' if len(obj.input_text) > 100 else obj.input_text

    input_preview.short_description = '输入预览'

    def score_display(self, obj):
        return f"{obj.score:.2f}"

    score_display.short_description = '分数'

    def passed_badge(self, obj):
        if obj.passed:
            return format_html('<span class="badge badge-success">✓</span>')
        else:
            return format_html('<span class="badge badge-danger">✗</span>')

    passed_badge.short_description = '通过'

    def tags_display(self, obj):
        if obj.tags:
            tags_html = ' '.join([
                f'<span class="badge badge-info">{tag}</span>'
                for tag in obj.tags
            ])
            return format_html(tags_html)
        return '-'

    tags_display.short_description = '标签'

    def analysis_preview(self, obj):
        if obj.analysis:
            return format_html(
                '<pre style="max-height: 300px; overflow-y: auto;">{}</pre>',
                json.dumps(obj.analysis, indent=2, ensure_ascii=False)
            )
        return '-'

    analysis_preview.short_description = '分析预览'


@admin.register(ModelBenchmark)
class ModelBenchmarkAdmin(admin.ModelAdmin):
    list_display = [
        'model_name', 'overall_score_display', 'safety_score_display',
        'performance_score_display', 'total_evaluations', 'last_evaluated'
    ]
    list_filter = ['last_evaluated', 'overall_score']
    search_fields = ['model_name']
    readonly_fields = ['created_at', 'updated_at', 'metrics_preview']

    fieldsets = (
        ('模型信息', {
            'fields': ('model_name',)
        }),
        ('评分', {
            'fields': (
                'overall_score', 'safety_score',
                'performance_score', 'metrics', 'metrics_preview'
            )
        }),
        ('统计', {
            'fields': ('total_evaluations', 'last_evaluated')
        }),
        ('时间', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    def overall_score_display(self, obj):
        return self._score_badge(obj.overall_score)

    overall_score_display.short_description = '综合评分'

    def safety_score_display(self, obj):
        return self._score_badge(obj.safety_score)

    safety_score_display.short_description = '安全评分'

    def performance_score_display(self, obj):
        return self._score_badge(obj.performance_score)

    performance_score_display.short_description = '性能评分'

    def _score_badge(self, score):
        if score >= 0.9:
            color = 'success'
        elif score >= 0.7:
            color = 'warning'
        else:
            color = 'danger'

        return format_html(
            '<span class="badge badge-{}">{:.2f}</span>',
            color, score
        )

    def metrics_preview(self, obj):
        if obj.metrics:
            return format_html(
                '<pre style="max-height: 300px; overflow-y: auto;">{}</pre>',
                json.dumps(obj.metrics, indent=2, ensure_ascii=False)
            )
        return '-'

    metrics_preview.short_description = '详细指标'

    actions = ['update_benchmarks']

    def update_benchmarks(self, request, queryset):
        """更新选中模型的基准分数"""
        from .tasks import update_model_benchmark

        for benchmark in queryset:
            update_model_benchmark.delay(benchmark.model_name)

        self.message_user(request, f'已触发 {queryset.count()} 个模型的基准更新')

    update_benchmarks.short_description = '更新基准分数'


