import os
from celery import Celery
from django.conf import settings

# 设置Django settings模块
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'backend.settings')

# 创建Celery实例
app = Celery('backend')

# 从Django settings中读取配置
app.config_from_object('django.conf:settings', namespace='CELERY')

# 自动发现所有app中的tasks
app.autodiscover_tasks()

# 配置任务路由（可选）
app.conf.task_routes = {
    'evaluation.tasks.run_evaluation_task': {'queue': 'evaluation'},
    'evaluation.tasks.update_model_benchmark': {'queue': 'analysis'},
}

# 配置任务时间限制
app.conf.task_time_limit = 3600  # 1小时
app.conf.task_soft_time_limit = 3300  # 55分钟

# 配置结果过期时间
app.conf.result_expires = 86400  # 24小时

# 配置并发数
app.conf.worker_concurrency = 4

# 配置任务预取
app.conf.worker_prefetch_multiplier = 1

@app.task(bind=True)
def debug_task(self):
    """调试任务"""
    print(f'Request: {self.request!r}')


# 配置定时任务（如果需要）
from celery.schedules import crontab

app.conf.beat_schedule = {
    # 每天凌晨2点清理过期的评测结果
    'cleanup-old-results': {
        'task': 'evaluation.tasks.cleanup_old_results',
        'schedule': crontab(hour=2, minute=0),
    },
    # 每小时更新模型基准分数
    'update-benchmarks': {
        'task': 'evaluation.tasks.update_all_benchmarks',
        'schedule': crontab(minute=0),
    },
}