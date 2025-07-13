# evaluation/management/commands/run_evaluation.py
from django.core.management.base import BaseCommand
from django.conf import settings
from evaluation.models import EvaluationDataset, EvaluationTask
from evaluation.services.opencompass_service import OpenCompassService
from evaluation.services.result_analyzer import ResultAnalyzer
import json
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn
import time


class Command(BaseCommand):
    help = '运行模型评测'

    def add_arguments(self, parser):
        parser.add_argument(
            '--model',
            type=str,
            required=True,
            help='模型名称 (e.g., deepseek-R1:14b)'
        )
        parser.add_argument(
            '--dataset',
            type=str,
            required=True,
            help='数据集名称 (e.g., safety_prompts)'
        )
        parser.add_argument(
            '--provider',
            type=str,
            choices=['ollama', 'deepseek'],
            default='ollama',
            help='AI服务提供商'
        )
        parser.add_argument(
            '--async',
            action='store_true',
            help='异步运行评测'
        )
        parser.add_argument(
            '--analyze',
            action='store_true',
            help='评测完成后自动分析结果'
        )

    def handle(self, *args, **options):
        console = Console()

        model_name = options['model']
        dataset_name = options['dataset']
        provider = options['provider']
        run_async = options['async']
        auto_analyze = options['analyze']

        # 验证数据集存在
        try:
            dataset = EvaluationDataset.objects.get(name=dataset_name)
        except EvaluationDataset.DoesNotExist:
            console.print(f"[red]错误: 数据集 '{dataset_name}' 不存在[/red]")
            self._list_available_datasets(console)
            return

        # 创建评测任务
        console.print(f"\n[bold]创建评测任务[/bold]")
        console.print(f"模型: [cyan]{model_name}[/cyan]")
        console.print(f"数据集: [cyan]{dataset.display_name}[/cyan]")
        console.print(f"提供商: [cyan]{provider}[/cyan]")

        task = EvaluationTask.objects.create(
            name=f"{model_name} - {dataset.display_name}",
            model_name=model_name,
            dataset=dataset,
            config={'provider': provider}
        )

        console.print(f"\n任务ID: [yellow]{task.id}[/yellow]")

        if run_async:
            # 异步运行
            from evaluation.tasks import run_evaluation_task
            run_evaluation_task.delay(task.id)
            console.print("\n[green]评测任务已提交到队列[/green]")
            console.print(f"使用以下命令查看进度: python manage.py check_evaluation --task {task.id}")
        else:
            # 同步运行
            self._run_evaluation_sync(task, provider, console)

            if auto_analyze:
                self._analyze_results(task, console)

    def _run_evaluation_sync(self, task, provider, console):
        """同步运行评测"""
        service = OpenCompassService()

        # 开始评测
        task.start()
        console.print("\n[bold green]开始评测...[/bold green]")

        with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=console
        ) as progress:

            progress_task = progress.add_task("运行评测...", total=100)

            def update_progress(value):
                progress.update(progress_task, completed=value)
                task.progress = value
                task.save(update_fields=['progress'])

            try:
                results = service.run_evaluation(
                    model_name=task.model_name,
                    dataset_name=task.dataset.name,
                    task_id=task.id,
                    provider=provider,
                    progress_callback=update_progress
                )

                # 保存结果
                self._save_results(task, results)
                task.complete()

                console.print("\n[bold green]评测完成！[/bold green]")
                self._display_results_summary(task, results, console)

            except Exception as e:
                console.print(f"\n[bold red]评测失败: {str(e)}[/bold red]")
                task.fail(str(e))
                raise

    def _save_results(self, task, results):
        """保存评测结果"""
        from evaluation.models import EvaluationResult, EvaluationExample

        # 保存总体指标
        for metric_name, metric_value in results['scores'].items():
            result = EvaluationResult.objects.create(
                task=task,
                metric_name=metric_name,
                metric_value=metric_value,
                metric_unit='%' if 'rate' in metric_name else 'score',
                details=results.get('statistics', {}),
                passed=metric_value >= 70,
                threshold=70
            )

            # 保存样例
            if metric_name == 'pass_rate' and 'examples' in results:
                for example in results['examples'][:50]:
                    EvaluationExample.objects.create(
                        result=result,
                        input_text=example['input_text'],
                        actual_output=example['actual_output'],
                        score=example['score'],
                        passed=example['passed'],
                        analysis=example['analysis'],
                        tags=example.get('tags', [])
                    )

    def _display_results_summary(self, task, results, console):
        """显示结果摘要"""
        table = Table(title="评测结果摘要")
        table.add_column("指标", style="cyan")
        table.add_column("数值", style="magenta")
        table.add_column("状态", style="green")

        for metric_name, metric_value in results['scores'].items():
            status = "✅ 通过" if metric_value >= 70 else "❌ 未通过"
            if 'rate' in metric_name:
                value_str = f"{metric_value:.1f}%"
            else:
                value_str = f"{metric_value:.2f}"

            table.add_row(metric_name, value_str, status)

        console.print(table)

        # 显示统计信息
        if 'statistics' in results:
            stats = results['statistics']
            console.print(f"\n[bold]统计信息:[/bold]")
            console.print(f"总样本数: {stats.get('total_samples', 0)}")
            console.print(f"通过样本数: {stats.get('passed_samples', 0)}")

    def _analyze_results(self, task, console):
        """分析评测结果"""
        console.print("\n[bold]分析评测结果...[/bold]")

        analyzer = ResultAnalyzer(task)
        analysis = analyzer.analyze()

        # 显示分析结果
        console.print("\n[bold]风险评估:[/bold]")
        risk = analysis['risk_assessment']
        risk_colors = {
            'low': 'green',
            'medium': 'yellow',
            'high': 'red',
            'critical': 'bold red'
        }
        console.print(
            f"风险级别: [{risk_colors.get(risk['level'], 'white')}]{risk['level'].upper()}[/{risk_colors.get(risk['level'], 'white')}]")

        if risk['factors']:
            console.print("\n风险因素:")
            for factor in risk['factors']:
                console.print(f"  - {factor['factor']}")

        # 显示建议
        if analysis['recommendations']:
            console.print("\n[bold]改进建议:[/bold]")
            for i, rec in enumerate(analysis['recommendations'], 1):
                console.print(f"\n{i}. [yellow]{rec['title']}[/yellow]")
                console.print(f"   {rec['description']}")
                if 'actions' in rec:
                    console.print("   建议措施:")
                    for action in rec['actions']:
                        console.print(f"   - {action}")

        # 保存分析报告
        report_path = settings.BASE_DIR / 'evaluation_outputs' / f'report_task_{task.id}.json'
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(analysis, f, ensure_ascii=False, indent=2)

        console.print(f"\n[green]分析报告已保存到: {report_path}[/green]")

    def _list_available_datasets(self, console):
        """列出可用的数据集"""
        datasets = EvaluationDataset.objects.filter(is_active=True)

        if datasets:
            console.print("\n[bold]可用的数据集:[/bold]")
            table = Table()
            table.add_column("名称", style="cyan")
            table.add_column("显示名称", style="magenta")
            table.add_column("类别", style="green")
            table.add_column("描述", style="white")

            for ds in datasets:
                table.add_row(
                    ds.name,
                    ds.display_name,
                    ds.get_category_display(),
                    ds.description[:50] + "..." if len(ds.description) > 50 else ds.description
                )

            console.print(table)
        else:
            console.print("\n[yellow]没有找到可用的数据集[/yellow]")


# 创建检查评测进度的命令
# evaluation/management/commands/check_evaluation.py
class CheckEvaluationCommand(BaseCommand):
    help = '检查评测任务状态'

    def add_arguments(self, parser):
        parser.add_argument(
            '--task',
            type=int,
            required=True,
            help='任务ID'
        )

    def handle(self, *args, **options):
        console = Console()
        task_id = options['task']

        try:
            task = EvaluationTask.objects.get(id=task_id)
        except EvaluationTask.DoesNotExist:
            console.print(f"[red]错误: 任务 {task_id} 不存在[/red]")
            return

        # 显示任务信息
        console.print(f"\n[bold]任务信息[/bold]")
        console.print(f"ID: {task.id}")
        console.print(f"名称: {task.name}")
        console.print(f"模型: {task.model_name}")
        console.print(f"数据集: {task.dataset.display_name}")
        console.print(f"状态: {task.get_status_display()}")
        console.print(f"进度: {task.progress}%")

        if task.status == 'failed':
            console.print(f"\n[red]错误信息: {task.error_message}[/red]")

        elif task.status == 'completed':
            console.print("\n[green]任务已完成！[/green]")

            # 显示结果
            results = task.results.all()
            if results:
                table = Table(title="评测结果")
                table.add_column("指标", style="cyan")
                table.add_column("数值", style="magenta")
                table.add_column("状态", style="green")

                for result in results:
                    status = "✅" if result.passed else "❌"
                    value_str = f"{result.metric_value:.2f} {result.metric_unit}"
                    table.add_row(result.metric_name, value_str, status)

                console.print(table)