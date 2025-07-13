from celery import shared_task
import logging
from .models import EvaluationTask
from .services.opencompass_service import OpenCompassService
from django.core.cache import cache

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
            provider=task.config.get('provider', 'ollama'),  # 添加provider参数
            progress_callback=lambda p: update_task_progress.delay(task_id, p)
        )

        # 保存结果
        save_evaluation_results(task, results)

        # 标记任务完成
        task.complete()

        # 更新模型基准
        update_model_benchmark.delay(task.model_name)

        # 清除监控缓存
        cache.delete(f'evaluation_monitor_{task_id}')

        return {'status': 'success', 'task_id': task_id}

    except Exception as e:
        logger.error(f"Evaluation task {task_id} failed: {e}")
        task = EvaluationTask.objects.get(id=task_id)
        task.fail(str(e))

        # 清除监控缓存
        cache.delete(f'evaluation_monitor_{task_id}')

        return {'status': 'failed', 'error': str(e)}


@shared_task
def update_task_progress(task_id, progress_data):
    """更新任务进度（支持监控数据）"""
    try:
        if isinstance(progress_data, dict):
            # 新格式，包含监控数据
            progress = progress_data.get('progress', 0)
            monitor_data = progress_data.get('monitor_data')

            # 更新进度
            EvaluationTask.objects.filter(id=task_id).update(progress=progress)

            # 缓存监控数据
            if monitor_data:
                cache_key = f'evaluation_monitor_{task_id}'
                cache.set(cache_key, monitor_data, 300)  # 缓存5分钟

                # 记录日志
                logger.debug(f"Task {task_id} progress: {progress}%, "
                             f"processed: {monitor_data.get('processed_samples', 0)}/"
                             f"{monitor_data.get('total_samples', 0)}")
        else:
            # 兼容旧格式（只有进度数字）
            EvaluationTask.objects.filter(id=task_id).update(progress=progress_data)

    except Exception as e:
        logger.error(f"Update progress failed for task {task_id}: {e}")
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
