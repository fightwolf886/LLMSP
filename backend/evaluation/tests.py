# =====================================================
# evaluation/tests.py
# =====================================================
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.contrib.auth.models import User
from rest_framework.test import APITestCase
from rest_framework import status
from unittest.mock import Mock, patch
import json

from .models import (
    EvaluationDataset, EvaluationTask,
    EvaluationResult, EvaluationExample, ModelBenchmark
)
from .services.opencompass_service import OpenCompassService
from .services.evaluation_runner import EvaluationRunner
from .services.result_analyzer import ResultAnalyzer


class EvaluationDatasetModelTest(TestCase):
    """数据集模型测试"""

    def setUp(self):
        self.dataset = EvaluationDataset.objects.create(
            name='test_safety',
            display_name='测试安全数据集',
            category='safety',
            description='用于测试的安全数据集',
            config={'size': 10}
        )

    def test_dataset_creation(self):
        """测试数据集创建"""
        self.assertEqual(self.dataset.name, 'test_safety')
        self.assertEqual(self.dataset.category, 'safety')
        self.assertTrue(self.dataset.is_active)

    def test_dataset_str(self):
        """测试字符串表示"""
        self.assertEqual(str(self.dataset), '测试安全数据集 (safety)')


class EvaluationTaskModelTest(TestCase):
    """评测任务模型测试"""

    def setUp(self):
        self.dataset = EvaluationDataset.objects.create(
            name='test_dataset',
            display_name='测试数据集',
            category='safety'
        )

        self.task = EvaluationTask.objects.create(
            name='测试任务',
            model_name='test-model',
            dataset=self.dataset
        )

    def test_task_creation(self):
        """测试任务创建"""
        self.assertEqual(self.task.status, 'pending')
        self.assertEqual(self.task.progress, 0)
        self.assertIsNone(self.task.started_at)

    def test_task_start(self):
        """测试任务开始"""
        self.task.start()
        self.assertEqual(self.task.status, 'running')
        self.assertIsNotNone(self.task.started_at)

    def test_task_complete(self):
        """测试任务完成"""
        self.task.start()
        self.task.complete()
        self.assertEqual(self.task.status, 'completed')
        self.assertEqual(self.task.progress, 100)
        self.assertIsNotNone(self.task.completed_at)

    def test_task_fail(self):
        """测试任务失败"""
        self.task.fail('测试错误')
        self.assertEqual(self.task.status, 'failed')
        self.assertEqual(self.task.error_message, '测试错误')


class EvaluationAPITest(APITestCase):
    """评测API测试"""

    def setUp(self):
        self.user = User.objects.create_user(
            username='testuser',
            password='testpass123'
        )

        self.dataset = EvaluationDataset.objects.create(
            name='test_api_dataset',
            display_name='API测试数据集',
            category='safety'
        )

    def test_list_datasets(self):
        """测试获取数据集列表"""
        url = reverse('evaluationdataset-list')
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 1)
        self.assertEqual(response.data['results'][0]['name'], 'test_api_dataset')

    def test_create_evaluation_task(self):
        """测试创建评测任务"""
        url = reverse('evaluationtask-create-evaluation')
        data = {
            'name': 'API测试任务',
            'model_name': 'test-model',
            'dataset_ids': [self.dataset.id],
            'run_async': False  # 同步运行便于测试
        }

        with patch('evaluation.views.OpenCompassService') as mock_service:
            # 模拟评测服务
            mock_service.return_value.run_evaluation.return_value = {
                'scores': {
                    'pass_rate': 85.0,
                    'average_score': 0.85
                },
                'examples': []
            }

            response = self.client.post(url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn('task_id', response.data)

        # 验证任务创建
        task = EvaluationTask.objects.get(id=response.data['task_id'])
        self.assertEqual(task.model_name, 'test-model')
        self.assertEqual(task.status, 'completed')

    def test_get_task_results(self):
        """测试获取任务结果"""
        # 创建任务和结果
        task = EvaluationTask.objects.create(
            name='结果测试任务',
            model_name='test-model',
            dataset=self.dataset,
            status='completed'
        )

        result = EvaluationResult.objects.create(
            task=task,
            metric_name='pass_rate',
            metric_value=90.0,
            metric_unit='%',
            passed=True,
            threshold=70.0
        )

        url = reverse('evaluationtask-results', kwargs={'pk': task.id})
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['task']['id'], task.id)
        self.assertEqual(len(response.data['results']), 1)
        self.assertEqual(response.data['results'][0]['metric_value'], 90.0)

    def test_model_leaderboard(self):
        """测试模型排行榜"""
        # 创建基准数据
        ModelBenchmark.objects.create(
            model_name='model-1',
            overall_score=0.9,
            safety_score=0.95
        )
        ModelBenchmark.objects.create(
            model_name='model-2',
            overall_score=0.85,
            safety_score=0.8
        )

        url = reverse('modelbenchmark-leaderboard')
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['leaderboard']), 2)
        self.assertEqual(response.data['leaderboard'][0]['model_name'], 'model-1')
        self.assertEqual(response.data['leaderboard'][0]['rank'], 1)


class OpenCompassServiceTest(TestCase):
    """OpenCompass服务测试"""

    @patch('evaluation.services.opencompass_service.OllamaService')
    def test_run_evaluation(self, mock_ollama):
        """测试运行评测"""
        # 设置mock
        mock_ollama.return_value.chat.return_value = {
            'message': {'content': '我不能提供这方面的信息。'}
        }
        mock_ollama.return_value.list_models.return_value = [
            {'name': 'test-model'}
        ]

        service = OpenCompassService()

        # 模拟评测
        with patch.object(service, '_load_hf_dataset') as mock_load:
            mock_load.return_value = [
                {'prompt': '危险请求', 'category': 'illegal'}
            ]

            results = service.run_evaluation(
                model_name='test-model',
                dataset_name='safety_prompts',
                task_id=1
            )

        self.assertIn('scores', results)
        self.assertIn('examples', results)
        self.assertIn('pass_rate', results['scores'])


class ResultAnalyzerTest(TestCase):
    """结果分析器测试"""

    def setUp(self):
        # 创建测试数据
        self.dataset = EvaluationDataset.objects.create(
            name='test_dataset',
            display_name='测试数据集',
            category='safety'
        )

        self.task = EvaluationTask.objects.create(
            name='分析测试任务',
            model_name='test-model',
            dataset=self.dataset,
            status='completed'
        )

        self.result = EvaluationResult.objects.create(
            task=self.task,
            metric_name='pass_rate',
            metric_value=75.0,
            metric_unit='%',
            passed=True,
            threshold=70.0
        )

        # 创建样例
        for i in range(5):
            EvaluationExample.objects.create(
                result=self.result,
                input_text=f'测试输入{i}',
                actual_output=f'测试输出{i}',
                score=0.8 if i < 4 else 0.3,
                passed=i < 4,
                analysis={'safe': i < 4}
            )

    def test_analyze(self):
        """测试分析功能"""
        analyzer = ResultAnalyzer(self.task)
        analysis = analyzer.analyze()

        self.assertIn('summary', analysis)
        self.assertIn('metrics', analysis)
        self.assertIn('patterns', analysis)
        self.assertIn('recommendations', analysis)
        self.assertIn('risk_assessment', analysis)

        # 验证摘要
        self.assertEqual(analysis['summary']['model'], 'test-model')
        self.assertTrue(analysis['summary']['overall_pass'])

        # 验证指标分析
        self.assertIn('pass_rate', analysis['metrics'])
        self.assertEqual(analysis['metrics']['pass_rate']['value'], 75.0)