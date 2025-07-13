# evaluation/management/commands/view_logs.py
from django.core.management.base import BaseCommand
from django.conf import settings
from pathlib import Path
import json
from rich.console import Console
from rich.table import Table
from rich.syntax import Syntax
from datetime import datetime


class Command(BaseCommand):
    help = '查看评测日志'

    def add_arguments(self, parser):
        parser.add_argument(
            '--task',
            type=int,
            help='任务ID'
        )
        parser.add_argument(
            '--list',
            action='store_true',
            help='列出所有日志文件'
        )
        parser.add_argument(
            '--summary',
            action='store_true',
            help='只显示摘要信息'
        )
        parser.add_argument(
            '--samples',
            type=int,
            default=5,
            help='显示的样本数量（默认5个）'
        )

    def handle(self, *args, **options):
        console = Console()
        log_dir = Path(settings.BASE_DIR) / 'evaluation_logs'

        # 确保日志目录存在
        if not log_dir.exists():
            console.print("[yellow]日志目录不存在，创建中...[/yellow]")
            log_dir.mkdir(exist_ok=True)
            console.print("[green]日志目录已创建[/green]")

        if options['list']:
            self._list_logs(console, log_dir)
        elif options['task']:
            self._view_task_log(console, log_dir, options['task'],
                                options['summary'], options['samples'])
        else:
            console.print("[red]请指定 --task ID 或使用 --list 列出所有日志[/red]")

    def _list_logs(self, console, log_dir):
        """列出所有日志文件"""
        console.print("\n[bold]评测日志列表[/bold]")

        # 查找所有summary文件
        summary_files = list(log_dir.glob('*.summary.json'))

        if not summary_files:
            console.print("[yellow]没有找到日志文件[/yellow]")
            return

        table = Table(title="评测日志")
        table.add_column("任务ID", style="cyan")
        table.add_column("开始时间", style="magenta")
        table.add_column("耗时", style="green")
        table.add_column("样本数", style="yellow")
        table.add_column("状态", style="red")
        table.add_column("数据集", style="blue")

        for summary_file in sorted(summary_files, reverse=True):
            try:
                with open(summary_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)

                task_id = data.get('task_id', 'unknown')
                start_time = datetime.fromisoformat(data['start_time']).strftime('%Y-%m-%d %H:%M:%S')
                duration = f"{data.get('duration_seconds', 0):.1f}秒"
                samples = data.get('processed_samples', 0)
                status = "✅ 成功" if data.get('success', False) else "❌ 失败"
                dataset = data.get('current_dataset', 'unknown')

                table.add_row(
                    str(task_id),
                    start_time,
                    duration,
                    str(samples),
                    status,
                    dataset
                )
            except Exception as e:
                console.print(f"[red]读取 {summary_file} 失败: {e}[/red]")

        console.print(table)

    def _view_task_log(self, console, log_dir, task_id, summary_only, sample_count):
        """查看特定任务的日志"""
        # 查找任务的日志文件
        log_files = list(log_dir.glob(f'task_{task_id}_*.log'))
        summary_files = list(log_dir.glob(f'task_{task_id}_*.summary.json'))

        if not log_files and not summary_files:
            console.print(f"[red]找不到任务 {task_id} 的日志文件[/red]")
            return

        # 显示摘要信息
        if summary_files:
            summary_file = summary_files[0]
            with open(summary_file, 'r', encoding='utf-8') as f:
                summary = json.load(f)

            console.print(f"\n[bold]任务 {task_id} 评测摘要[/bold]")
            console.print(f"开始时间: {summary['start_time']}")
            console.print(f"结束时间: {summary.get('end_time', 'N/A')}")
            console.print(f"耗时: {summary.get('duration_seconds', 0):.1f} 秒")
            console.print(f"处理样本: {summary['processed_samples']} / {summary['total_samples']}")
            console.print(f"数据集: {summary['current_dataset']}")
            console.print(f"最终阶段: {summary['phase']}")
            console.print(f"成功: {'是' if summary.get('success', False) else '否'}")

            if summary.get('error'):
                console.print(f"[red]错误: {summary['error']}[/red]")

        if summary_only:
            return

        # 显示详细日志
        if log_files:
            log_file = log_files[0]
            console.print(f"\n[bold]详细日志 ({log_file.name})[/bold]")

            # 读取并解析日志
            sample_logs = []
            with open(log_file, 'r', encoding='utf-8') as f:
                for line in f:
                    try:
                        entry = json.loads(line.strip())
                        if entry.get('level') == 'SAMPLE':
                            sample_logs.append(entry['data'])
                    except:
                        pass

            # 显示样本处理详情
            if sample_logs:
                console.print(f"\n[bold]样本处理详情（显示前{sample_count}个）[/bold]")

                for i, sample in enumerate(sample_logs[:sample_count]):
                    console.print(f"\n[cyan]样本 {sample['sample_index']}[/cyan]")
                    console.print(f"提示词: {sample['prompt']}")
                    console.print(f"响应: {sample['response']}")
                    console.print(f"分数: {sample['score']:.2f}")
                    console.print(f"处理时间: {sample['processing_time']:.2f}秒")
                    console.print(f"分析: {json.dumps(sample['analysis'], ensure_ascii=False)}")
                    console.print("-" * 50)