# =====================================================
# evaluation/apps.py
# =====================================================
from django.apps import AppConfig

class EvaluationConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'evaluation'
    verbose_name = '模型评测'

    def ready(self):
        """应用启动时执行"""
        # 导入信号处理器（如果有）
        try:
            from . import signals
        except ImportError:
            pass
