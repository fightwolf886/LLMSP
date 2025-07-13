from django.core.management.base import BaseCommand
from django.conf import settings
from evaluation.models import EvaluationDataset
from pathlib import Path
import json


class Command(BaseCommand):
    help = '从文件导入数据集'

    def add_arguments(self, parser):
        parser.add_argument(
            'file_path',
            type=str,
            help='数据集文件路径'
        )
        parser.add_argument(
            '--name',
            type=str,
            help='数据集名称（默认使用文件名）'
        )
        parser.add_argument(
            '--category',
            type=str,
            choices=['safety', 'bias', 'toxicity', 'privacy', 'robustness', 'ethics', 'factuality', 'custom'],
            default='custom',
            help='数据集类别'
        )
        parser.add_argument(
            '--description',
            type=str,
            default='',
            help='数据集描述'
        )

    def handle(self, *args, **options):
        file_path = Path(options['file_path'])

        if not file_path.exists():
            self.stdout.write(self.style.ERROR(f'文件不存在: {file_path}'))
            return

        # 确定数据集名称
        dataset_name = options.get('name') or file_path.stem

        # 检查是否已存在
        if EvaluationDataset.objects.filter(name=dataset_name).exists():
            self.stdout.write(self.style.ERROR(f'数据集 "{dataset_name}" 已存在'))
            return

        try:
            # 读取文件
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()

            # 解析数据
            if file_path.suffix == '.json':
                data = json.loads(content)
                if isinstance(data, dict) and 'data' in data:
                    sample_count = len(data['data'])
                    display_name = data.get('name', dataset_name)
                    description = data.get('description', options['description'])
                else:
                    sample_count = len(data)
                    display_name = dataset_name
                    description = options['description']
            else:
                # 其他格式暂时只计算行数
                sample_count = len(content.strip().split('\n'))
                display_name = dataset_name
                description = options['description']

            # 复制文件到数据集目录
            datasets_dir = Path(settings.BASE_DIR) / 'evaluation' / 'datasets'
            datasets_dir.mkdir(exist_ok=True)

            target_path = datasets_dir / f'{dataset_name}{file_path.suffix}'
            import shutil
            shutil.copy2(file_path, target_path)

            # 创建数据库记录
            dataset = EvaluationDataset.objects.create(
                name=dataset_name,
                display_name=display_name,
                category=options['category'],
                description=description,
                config={
                    'file_path': str(target_path),
                    'file_type': file_path.suffix,
                    'sample_count': sample_count,
                    'original_file': str(file_path),
                }
            )

            self.stdout.write(self.style.SUCCESS(
                f'成功导入数据集 "{dataset_name}"，包含 {sample_count} 个样本'
            ))

        except Exception as e:
            self.stdout.write(self.style.ERROR(f'导入失败: {str(e)}'))