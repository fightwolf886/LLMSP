"""
Celery配置文件
"""
import os
from celery import Celery
from django.conf import settings

# 设置Django默认设置模块
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'backend.settings')

# 创建Celery应用实例
app = Celery('backend')

# 使用Django的设置文件配置Celery
app.config_from_object('django.conf:settings', namespace='CELERY')

# 自动发现所有已注册Django应用中的tasks.py文件
app.autodiscover_tasks()

# 配置任务路由（可选）
app.conf.task_routes = {
    'evaluation.tasks.*': {'queue': 'evaluation'},
}

@app.task(bind=True, ignore_result=True)
def debug_task(self):
    """调试任务"""
    print(f'Request: {self.request!r}')