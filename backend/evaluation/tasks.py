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
