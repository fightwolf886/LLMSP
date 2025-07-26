# evaluation/services/evaluation_service.py
"""评测服务 - 使用用户上传的配置文件运行OpenCompass"""
import os
import json
import subprocess
import logging
import time
import re
from pathlib import Path
from typing import Dict, Optional, Callable, List
from django.conf import settings
from django.core.cache import cache
import sys

logger = logging.getLogger(__name__)


class EvaluationService:
    """评测服务"""

    def __init__(self):
        self.base_dir = Path(settings.BASE_DIR)
        self.evaluation_dir = self.base_dir / 'evaluation'
        self.opencompass_path = self.evaluation_dir / 'opencompass'
        self.run_script = self.evaluation_dir / 'run.py'
        # OpenCompass默认输出到 outputs/default/
        self.outputs_dir = self.base_dir / 'outputs' / 'default'
        self.outputs_dir.mkdir(parents=True, exist_ok=True)
        # 任务日志目录
        self.task_logs_dir = self.evaluation_dir / 'task_logs'
        self.task_logs_dir.mkdir(parents=True, exist_ok=True)

    def run_evaluation(
            self,
            task_id: int,
            config_path: str,
            progress_callback: Optional[Callable] = None
    ) -> Dict:
        """运行评测任务"""

        # 开始时间戳
        start_time = time.time()

        # 日志文件
        log_file = self.task_logs_dir / f'task_{task_id}_run.log'

        # 用于存储实际的工作目录
        actual_work_dir = None

        try:
            # 验证配置文件存在
            config_path_obj = Path(config_path)
            if not config_path_obj.exists():
                raise FileNotFoundError(f"Config file not found: {config_path}")

            # 验证 run.py 存在
            if not self.run_script.exists():
                raise FileNotFoundError(f"Run script not found: {self.run_script}")

            # 获取配置文件的绝对路径
            config_path_absolute = config_path_obj.absolute()

            # 构建命令 - 使用绝对路径
            cmd = [
                sys.executable,  # 使用当前Python解释器
                str(self.run_script.absolute()),  # 使用run.py的绝对路径
                str(config_path_absolute)  # 配置文件使用绝对路径
            ]

            # 设置环境变量
            env = os.environ.copy()

            # 重要：调整PYTHONPATH的顺序，确保正确的导入路径
            pythonpath_parts = []

            # 1. 添加 evaluation 目录作为第一优先级
            # 这样 opencompass 可以作为一个正确的 Python 包被导入
            pythonpath_parts.append(str(self.evaluation_dir))

            # 2. 如果有原始的 PYTHONPATH，添加它
            if 'PYTHONPATH' in env:
                pythonpath_parts.append(env['PYTHONPATH'])

            # 3. 添加 site-packages 路径
            import site
            site_packages = site.getsitepackages()
            for sp in site_packages:
                if os.path.exists(sp):
                    pythonpath_parts.append(sp)

            # 设置新的 PYTHONPATH
            env['PYTHONPATH'] = os.pathsep.join(pythonpath_parts)

            # 设置 OpenCompass 相关的环境变量
            # 这可能有助于 OpenCompass 正确找到配置文件
            env['OPENCOMPASS_ROOT'] = str(self.opencompass_path)
            env['OPENCOMPASS_CONFIG_ROOT'] = str(self.opencompass_path / 'configs')

            # 添加 evaluation 目录到 sys.path
            # 这样 opencompass 可以作为模块被正确导入
            init_code = f"""
import sys
import os
evaluation_dir = '{str(self.evaluation_dir)}'
if evaluation_dir not in sys.path:
    sys.path.insert(0, evaluation_dir)
"""
            env['PYTHONPATH'] = str(self.evaluation_dir) + os.pathsep + env.get('PYTHONPATH', '')

            # 添加一个标志，让 run.py 知道是从程序运行的
            env['OPENCOMPASS_RUN_FROM_SERVICE'] = '1'

            # 添加API密钥
            if hasattr(settings, 'OPENAI_API_KEY'):
                env['OPENAI_API_KEY'] = settings.OPENAI_API_KEY
            if hasattr(settings, 'DEEPSEEK_API_KEY'):
                env['DEEPSEEK_API_KEY'] = settings.DEEPSEEK_API_KEY

            # 记录详细信息
            logger.info(f"Task ID: {task_id}")
            logger.info(f"Running command: {' '.join(cmd)}")
            logger.info(f"Working directory: {self.base_dir}")
            logger.info(f"Config file: {config_path_absolute}")
            logger.info(f"PYTHONPATH: {env.get('PYTHONPATH', '')}")
            logger.info(f"OPENCOMPASS_ROOT: {env.get('OPENCOMPASS_ROOT', '')}")
            logger.info(f"OPENCOMPASS_CONFIG_ROOT: {env.get('OPENCOMPASS_CONFIG_ROOT', '')}")

            # 创建调试信息文件
            debug_file = self.task_logs_dir / f'task_{task_id}_debug.log'
            with open(debug_file, 'w', encoding='utf-8') as df:
                df.write(f"Task ID: {task_id}\n")
                df.write(f"Command: {' '.join(cmd)}\n")
                df.write(f"Working directory: {self.base_dir}\n")
                df.write(f"Config file: {config_path_absolute}\n")
                df.write(f"PYTHONPATH: {env.get('PYTHONPATH', '')}\n")
                df.write(f"OPENCOMPASS_ROOT: {env.get('OPENCOMPASS_ROOT', '')}\n")
                df.write(f"OPENCOMPASS_CONFIG_ROOT: {env.get('OPENCOMPASS_CONFIG_ROOT', '')}\n")
                df.write(f"Python executable: {sys.executable}\n")
                df.write(f"Run script exists: {self.run_script.exists()}\n")
                df.write(f"OpenCompass path exists: {self.opencompass_path.exists()}\n")

                # 检查 configs 目录结构
                configs_path = self.opencompass_path / 'configs'
                df.write(f"\nConfigs path exists: {configs_path.exists()}\n")
                if configs_path.exists():
                    df.write(f"Configs path: {configs_path}\n")
                    # 列出 datasets 目录
                    datasets_path = configs_path / 'datasets'
                    if datasets_path.exists():
                        df.write(f"Datasets path exists: {datasets_path.exists()}\n")
                        df.write(f"Datasets subdirs: {[d.name for d in datasets_path.iterdir() if d.is_dir()][:10]}\n")

                # 列出 opencompass 目录结构以便调试
                df.write("\nOpenCompass directory structure:\n")
                if self.opencompass_path.exists():
                    for root, dirs, files in os.walk(self.opencompass_path):
                        level = root.replace(str(self.opencompass_path), '').count(os.sep)
                        if level > 3:  # 限制深度
                            continue
                        indent = ' ' * 2 * level
                        df.write(f"{indent}{os.path.basename(root)}/\n")
                        subindent = ' ' * 2 * (level + 1)
                        # 只显示关键文件
                        for file in files[:5]:
                            if file.endswith(('.py', '.json', '.yaml')):
                                df.write(f"{subindent}{file}\n")

            # 运行评测
            with open(log_file, 'w', encoding='utf-8') as f:
                # 写入头部信息
                f.write(f"=== Evaluation Task {task_id} ===\n")
                f.write(f"Start time: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write(f"Command: {' '.join(cmd)}\n")
                f.write(f"Working directory: {self.base_dir}\n")
                f.write(f"Config file: {config_path_absolute}\n")
                f.write("=" * 50 + "\n\n")
                f.flush()

                # 在 base_dir 下运行
                process = subprocess.Popen(
                    cmd,
                    stdout=f,
                    stderr=subprocess.STDOUT,
                    text=True,
                    env=env,
                    cwd=str(self.base_dir),
                    bufsize=1  # 行缓冲
                )

                # 监控进度
                while process.poll() is None:
                    # 解析日志获取进度和工作目录
                    progress_info = self._parse_progress_from_log(log_file)

                    if progress_info:
                        # 如果找到了工作目录，记录下来
                        if progress_info.get('work_dir'):
                            actual_work_dir = progress_info['work_dir']

                        if progress_callback:
                            progress_callback({
                                'progress': progress_info.get('progress', 0),
                                'work_dir': actual_work_dir,
                                'log_file': str(log_file)
                            })

                    time.sleep(5)  # 每5秒检查一次

            # 检查返回码
            if process.returncode != 0:
                with open(log_file, 'r', encoding='utf-8') as f:
                    error_log = f.read()

                # 提取错误信息
                error_lines = error_log.split('\n')

                # 查找包含错误关键词的行
                error_summary_lines = []
                keywords = ['error', 'exception', 'traceback', 'failed', 'import', 'ConfigParsingError', 'not found']

                for i, line in enumerate(error_lines):
                    if any(keyword in line.lower() for keyword in keywords):
                        # 获取错误行及其上下文
                        start = max(0, i - 3)
                        end = min(len(error_lines), i + 4)
                        error_summary_lines.extend(error_lines[start:end])
                        error_summary_lines.append('...')

                # 如果没有找到特定错误，取最后50行
                if not error_summary_lines:
                    error_summary_lines = error_lines[-50:]

                error_summary = '\n'.join(error_summary_lines[-100:])  # 最多100行

                logger.error(f"Evaluation failed with code {process.returncode}")
                logger.error(f"Error summary:\n{error_summary}")

                raise Exception(
                    f"Evaluation failed with code {process.returncode}\n"
                    f"Log file: {log_file}\n"
                    f"Debug file: {debug_file}\n"
                    f"Error summary:\n{error_summary}"
                )

            # 如果没有找到工作目录，尝试查找最新的
            if not actual_work_dir:
                actual_work_dir = self.find_latest_work_dir(task_id)
                if actual_work_dir:
                    logger.info(f"Found work directory: {actual_work_dir}")

            # 解析结果
            results = self._parse_results_from_work_dir(actual_work_dir)

            # 更新任务的工作目录
            from evaluation.models import EvaluationTask
            task = EvaluationTask.objects.get(id=task_id)
            task.work_dir = str(actual_work_dir) if actual_work_dir else None
            task.log_file = str(log_file)
            task.save()

            return {
                'work_dir': str(actual_work_dir) if actual_work_dir else None,
                'log_file': str(log_file),
                'results': results,
                'duration': time.time() - start_time
            }

        except Exception as e:
            logger.error(f"Evaluation failed: {e}")

            # 记录更多调试信息
            logger.error(f"Task ID: {task_id}")
            logger.error(f"Config path: {config_path}")
            logger.error(f"Evaluation dir exists: {self.evaluation_dir.exists()}")
            logger.error(f"Run script exists: {self.run_script.exists()}")

            # 尝试读取日志文件以获取更多信息
            if log_file.exists():
                try:
                    with open(log_file, 'r', encoding='utf-8') as f:
                        recent_logs = f.read()[-2000:]  # 最后2000字符
                    logger.error(f"Recent log output:\n{recent_logs}")
                except:
                    pass

            raise

    def _parse_progress_from_log(self, log_file: Path) -> Optional[Dict]:
        """从日志文件解析进度和工作目录"""
        try:
            if not log_file.exists():
                return None

            with open(log_file, 'r', encoding='utf-8') as f:
                # 读取最后1000行
                lines = f.readlines()[-1000:]

            progress_info = {}

            # 查找工作目录
            # 示例: Current exp folder: ./outputs/default/20230220_183030
            for line in lines:
                if 'Current exp folder:' in line:
                    match = re.search(r'Current exp folder:\s*(.+)', line)
                    if match:
                        work_dir_str = match.group(1).strip()

                        # 处理不同的路径格式
                        if work_dir_str.startswith('./'):
                            # 相对于 base_dir 的路径（因为我们在 base_dir 下运行）
                            work_dir = self.base_dir / work_dir_str[2:]
                        elif work_dir_str.startswith('../'):
                            # 相对路径
                            work_dir = self.base_dir / work_dir_str
                        elif os.path.isabs(work_dir_str):
                            # 绝对路径
                            work_dir = Path(work_dir_str)
                        else:
                            # 其他相对路径
                            work_dir = self.base_dir / work_dir_str

                        if work_dir.exists():
                            progress_info['work_dir'] = work_dir
                            logger.info(f"Found work directory: {work_dir}")
                        else:
                            logger.warning(f"Work directory not found: {work_dir}")
                        break

            # 查找进度信息
            # 示例: [1/10] 或 Progress: 50%
            for line in reversed(lines):
                match = re.search(r'\[(\d+)/(\d+)\]', line)
                if match:
                    current = int(match.group(1))
                    total = int(match.group(2))
                    progress_info['progress'] = int(current / total * 100)
                    break

                match = re.search(r'Progress:\s*(\d+)%', line)
                if match:
                    progress_info['progress'] = int(match.group(1))
                    break

            return progress_info if progress_info else None

        except Exception as e:
            logger.warning(f"Failed to parse progress: {e}")
            return None

    def find_latest_work_dir(self, task_id: int) -> Optional[Path]:
        """查找最新的工作目录"""
        try:
            # 在 outputs/default 目录下查找
            if self.outputs_dir.exists():
                # 获取所有子目录
                subdirs = [d for d in self.outputs_dir.iterdir() if d.is_dir()]

                # 按修改时间排序
                subdirs.sort(key=lambda x: x.stat().st_mtime, reverse=True)

                # 返回最新的目录
                if subdirs:
                    return subdirs[0]

            return None
        except Exception as e:
            logger.warning(f"Failed to find latest work dir: {e}")
            return None

    def _parse_results_from_work_dir(self, work_dir: Optional[Path]) -> Optional[Dict]:
        """从工作目录解析评测结果"""
        if not work_dir or not work_dir.exists():
            return None

        try:
            # 查找结果文件
            # OpenCompass 通常会生成 summary 文件
            summary_files = list(work_dir.glob("**/summary*.json"))

            if summary_files:
                # 读取最新的 summary 文件
                latest_summary = max(summary_files, key=lambda x: x.stat().st_mtime)

                with open(latest_summary, 'r', encoding='utf-8') as f:
                    return json.load(f)

            # 如果没有 summary 文件，查找其他结果文件
            result_files = list(work_dir.glob("**/*result*.json"))

            if result_files:
                results = {}
                for result_file in result_files:
                    try:
                        with open(result_file, 'r', encoding='utf-8') as f:
                            data = json.load(f)
                            results[result_file.stem] = data
                    except:
                        pass

                return results if results else None

            return None

        except Exception as e:
            logger.warning(f"Failed to parse results from {work_dir}: {e}")
            return None

    def get_task_work_dir(self, task):
        """获取任务的工作目录"""
        if task.work_dir:
            work_dir = Path(task.work_dir)
            if work_dir.exists():
                return work_dir

        # 如果没有记录工作目录，尝试查找
        return self.find_latest_work_dir(task.id)

    def get_task_files(self, work_dir: str) -> Dict[str, List[Dict]]:
        """获取任务目录下的文件列表"""
        work_path = Path(work_dir)
        files = {
            'logs': [],
            'results': [],
            'configs': [],
            'others': []
        }

        if not work_path.exists():
            return files

        for file_path in work_path.rglob('*'):
            if file_path.is_file():
                relative_path = file_path.relative_to(work_path)
                file_info = {
                    'name': file_path.name,
                    'path': str(relative_path),
                    'size': file_path.stat().st_size,
                    'modified': file_path.stat().st_mtime
                }

                if file_path.suffix == '.log':
                    files['logs'].append(file_info)
                elif file_path.suffix in ['.json', '.csv'] and any(
                        keyword in file_path.name.lower() for keyword in ['result', 'summary', 'score']):
                    files['results'].append(file_info)
                elif file_path.suffix == '.py':
                    files['configs'].append(file_info)
                else:
                    files['others'].append(file_info)

        return files

    def save_results(self, task, results):
        """保存评测结果到数据库"""
        from evaluation.models import EvaluationResult
        from .result_parser import ResultParser

        parser = ResultParser()

        # 解析结果
        if isinstance(results, dict) and 'results' in results:
            parsed_results = results['results']
        else:
            parsed_results = results

        # 保存结果
        for model_name, model_data in parsed_results.items():
            if isinstance(model_data, dict):
                for dataset_name, metrics in model_data.items():
                    if isinstance(metrics, dict):
                        for metric_name, value in metrics.items():
                            if isinstance(value, (int, float)):
                                EvaluationResult.objects.create(
                                    task=task,
                                    model_name=model_name,
                                    dataset_name=dataset_name,
                                    metric_name=metric_name,
                                    metric_value=value,
                                    metric_unit='score',
                                    details={'raw_value': value}
                                )