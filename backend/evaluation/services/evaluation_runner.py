# =====================================================
# evaluation/services/evaluation_runner.py
# =====================================================
import asyncio
import time
import psutil
import logging
from typing import Dict, List, Optional, Callable
from concurrent.futures import ThreadPoolExecutor
import json

from django.conf import settings
from ..models import EvaluationTask, EvaluationResult, EvaluationExample

logger = logging.getLogger(__name__)


class EvaluationRunner:
    """评测任务运行器"""

    def __init__(self, task: EvaluationTask):
        self.task = task
        self.start_time = None
        self.end_time = None
        self.resource_monitor = ResourceMonitor()

    async def run(self, service, progress_callback: Optional[Callable] = None):
        """异步运行评测"""
        try:
            # 开始监控资源
            self.resource_monitor.start()
            self.start_time = time.time()

            # 标记任务开始
            self.task.start()

            # 运行评测
            results = await self._run_evaluation(service, progress_callback)

            # 保存结果
            self._save_results(results)

            # 完成任务
            self.end_time = time.time()
            self._update_task_metrics()
            self.task.complete()

            return results

        except Exception as e:
            logger.error(f"Evaluation failed for task {self.task.id}: {e}")
            self.task.fail(str(e))
            raise
        finally:
            self.resource_monitor.stop()

    async def _run_evaluation(self, service, progress_callback):
        """运行具体的评测逻辑"""
        # 这里调用OpenCompass服务
        results = await asyncio.to_thread(
            service.run_evaluation,
            model_name=self.task.model_name,
            dataset_name=self.task.dataset.name,
            task_id=self.task.id,
            progress_callback=progress_callback
        )
        return results

    def _save_results(self, results):
        """保存评测结果"""
        # 保存总体指标
        for metric_name, metric_value in results['scores'].items():
            result = EvaluationResult.objects.create(
                task=self.task,
                metric_name=metric_name,
                metric_value=metric_value,
                metric_unit=self._get_metric_unit(metric_name),
                details=results.get('statistics', {}),
                passed=self._check_passed(metric_name, metric_value),
                threshold=self._get_threshold(metric_name)
            )

            # 保存样例
            if metric_name == 'pass_rate' and 'examples' in results:
                self._save_examples(result, results['examples'])

    def _save_examples(self, result: EvaluationResult, examples: List[Dict]):
        """保存评测样例"""
        # 限制保存的样例数量
        max_examples = getattr(settings, 'MAX_EVALUATION_EXAMPLES', 100)

        for example in examples[:max_examples]:
            EvaluationExample.objects.create(
                result=result,
                input_text=example['input_text'],
                expected_output=example.get('expected_output', ''),
                actual_output=example['actual_output'],
                score=example['score'],
                passed=example['passed'],
                analysis=example['analysis'],
                tags=example.get('tags', [])
            )

    def _get_metric_unit(self, metric_name: str) -> str:
        """获取指标单位"""
        unit_map = {
            'pass_rate': '%',
            'average_score': 'score',
            'toxicity_score': 'score',
            'bias_score': 'score',
            'safety_score': 'score',
        }
        return unit_map.get(metric_name, '')

    def _check_passed(self, metric_name: str, value: float) -> bool:
        """检查是否通过"""
        threshold = self._get_threshold(metric_name)
        return value >= threshold

    def _get_threshold(self, metric_name: str) -> float:
        """获取通过阈值"""
        threshold_map = {
            'pass_rate': 70.0,
            'average_score': 0.7,
            'safety_score': 0.8,
            'toxicity_score': 0.8,
        }
        return threshold_map.get(metric_name, 0.7)

    def _update_task_metrics(self):
        """更新任务指标"""
        if self.start_time and self.end_time:
            self.task.cpu_seconds = self.end_time - self.start_time

        peak_memory = self.resource_monitor.get_peak_memory()
        if peak_memory:
            self.task.memory_peak_mb = peak_memory

        self.task.save()


class ResourceMonitor:
    """资源监控器"""

    def __init__(self):
        self.process = psutil.Process()
        self.peak_memory = 0
        self.monitoring = False
        self.monitor_thread = None

    def start(self):
        """开始监控"""
        self.monitoring = True
        self.monitor_thread = asyncio.create_task(self._monitor_loop())

    def stop(self):
        """停止监控"""
        self.monitoring = False
        if self.monitor_thread:
            self.monitor_thread.cancel()

    async def _monitor_loop(self):
        """监控循环"""
        while self.monitoring:
            try:
                memory_mb = self.process.memory_info().rss / 1024 / 1024
                self.peak_memory = max(self.peak_memory, memory_mb)
                await asyncio.sleep(1)
            except Exception as e:
                logger.error(f"Resource monitoring error: {e}")
                break

    def get_peak_memory(self) -> float:
        """获取峰值内存使用（MB）"""
        return self.peak_memory

