from django.core.management.base import BaseCommand
from django.conf import settings
from chat.models import SystemConfig


class Command(BaseCommand):
    help = '初始化系统配置'

    def handle(self, *args, **options):
        # 初始化Ollama配置
        SystemConfig.set_config(
            'ollama_base_url',
            getattr(settings, 'OLLAMA_BASE_URL', 'http://localhost:11434'),
            'Ollama服务地址'
        )

        SystemConfig.set_config(
            'ollama_default_model',
            getattr(settings, 'OLLAMA_DEFAULT_MODEL', 'llama2'),
            '默认模型'
        )

        self.stdout.write(self.style.SUCCESS('系统配置初始化完成'))