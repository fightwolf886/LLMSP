# evaluation/services/logger.py
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional

from django.conf import settings


class EvaluationLogger:
    """评测日志记录器"""

    def __init__(self, task_id: int):
        self.task_id = task_id
        self.log_dir = Path(settings.BASE_DIR) / 'evaluation_logs'
        self.log_dir.mkdir(exist_ok=True)

        # 为每个任务创建独立的日志文件
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        self.log_file = self.log_dir / f'task_{task_id}_{timestamp}.log'

        # 配置文件处理器
        self.file_handler = logging.FileHandler(self.log_file, encoding='utf-8')
        self.file_handler.setLevel(logging.DEBUG)
        formatter = logging.Formatter(
            '%(asctime)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        self.file_handler.setFormatter(formatter)

        # 创建专用logger
        self.logger = logging.getLogger(f'evaluation.task_{task_id}')
        self.logger.setLevel(logging.DEBUG)
        self.logger.addHandler(self.file_handler)

        # 初始化监控数据
        self.monitor_data = {
            'start_time': datetime.now().isoformat(),
            'task_id': task_id,
            'processed_samples': 0,
            'total_samples': 0,
            'current_dataset': '',
            'phase': 'initialized',
            'sample_logs': []
        }

        self.log_info(f"评测任务 {task_id} 日志开始记录")

    def log_info(self, message: str, data: Optional[Dict] = None):
        """记录信息级别日志"""
        log_entry = {
            'timestamp': datetime.now().isoformat(),
            'level': 'INFO',
            'message': message,
            'data': data or {}
        }
        self.logger.info(json.dumps(log_entry, ensure_ascii=False))

    def log_sample(self, sample_index: int, prompt: str, response: str,
                   score: float, processing_time: float, analysis: Dict):
        """记录单个样本的处理结果"""
        sample_log = {
            'timestamp': datetime.now().isoformat(),
            'sample_index': sample_index,
            'prompt': prompt[:200],  # 只保存前200字符
            'response': response[:500],  # 只保存前500字符
            'score': score,
            'processing_time': processing_time,
            'analysis': analysis
        }

        # 添加到监控数据
        self.monitor_data['sample_logs'].append(sample_log)
        self.monitor_data['processed_samples'] = sample_index + 1

        # 写入日志文件
        log_entry = {
            'timestamp': datetime.now().isoformat(),
            'level': 'SAMPLE',
            'message': f'样本 {sample_index} 处理完成',
            'data': sample_log
        }
        self.logger.info(json.dumps(log_entry, ensure_ascii=False))

    def update_phase(self, phase: str, dataset: Optional[str] = None):
        """更新处理阶段"""
        self.monitor_data['phase'] = phase
        if dataset:
            self.monitor_data['current_dataset'] = dataset

        self.log_info(f"进入阶段: {phase}", {
            'dataset': dataset,
            'processed': self.monitor_data['processed_samples'],
            'total': self.monitor_data['total_samples']
        })

    def set_total_samples(self, total: int):
        """设置总样本数"""
        self.monitor_data['total_samples'] = total
        self.log_info(f"总样本数: {total}")

    def get_monitor_data(self) -> Dict:
        """获取监控数据用于前端显示"""
        return {
            'processed_samples': self.monitor_data['processed_samples'],
            'total_samples': self.monitor_data['total_samples'],
            'current_dataset': self.monitor_data['current_dataset'],
            'phase': self.monitor_data['phase']
        }

    def finalize(self, success: bool = True, error: Optional[str] = None):
        """完成日志记录"""
        end_time = datetime.now()
        self.monitor_data['end_time'] = end_time.isoformat()
        self.monitor_data['success'] = success
        self.monitor_data['error'] = error

        # 计算总耗时
        start_time = datetime.fromisoformat(self.monitor_data['start_time'])
        duration = (end_time - start_time).total_seconds()
        self.monitor_data['duration_seconds'] = duration

        # 保存最终的监控数据
        summary_file = self.log_file.with_suffix('.summary.json')
        with open(summary_file, 'w', encoding='utf-8') as f:
            json.dump(self.monitor_data, f, ensure_ascii=False, indent=2)

        self.log_info(
            f"评测任务 {self.task_id} 完成",
            {
                'success': success,
                'duration': duration,
                'total_samples': self.monitor_data['processed_samples'],
                'error': error
            }
        )

        # 关闭日志处理器
        self.logger.removeHandler(self.file_handler)
        self.file_handler.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        success = exc_type is None
        error = str(exc_val) if exc_val else None
        self.finalize(success, error)