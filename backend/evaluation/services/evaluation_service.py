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
        self.evaluation_dir = self.base_dir / 'evaluation'  # 添加这个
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

            # 重要：调整PYTHONPATH的顺序，确保系统包优先
            pythonpath_parts = []

            # 1. 首先添加原始的PYTHONPATH（如果有）
            if 'PYTHONPATH' in env:
                pythonpath_parts.append(env['PYTHONPATH'])

            # 2. 添加 site-packages 路径（确保系统包优先）
            import site
            site_packages = site.getsitepackages()
            for sp in site_packages:
                if os.path.exists(sp):
                    pythonpath_parts.append(sp)

            # 3. 最后才添加 opencompass 路径
            pythonpath_parts.append(str(self.opencompass_path))

            # 设置新的 PYTHONPATH
            env['PYTHONPATH'] = os.pathsep.join(pythonpath_parts)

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
            logger.info(f"Working directory: {self.base_dir}")  # 改为使用 base_dir
            logger.info(f"Config file: {config_path_absolute}")
            logger.info(f"PYTHONPATH: {env.get('PYTHONPATH', '')}")

            # 创建调试信息文件
            debug_file = self.task_logs_dir / f'task_{task_id}_debug.log'
            with open(debug_file, 'w', encoding='utf-8') as df:
                df.write(f"Task ID: {task_id}\n")
                df.write(f"Command: {' '.join(cmd)}\n")
                df.write(f"Working directory: {self.base_dir}\n")
                df.write(f"Config file: {config_path_absolute}\n")
                df.write(f"PYTHONPATH: {env.get('PYTHONPATH', '')}\n")
                df.write(f"Python executable: {sys.executable}\n")
                df.write(f"Run script exists: {self.run_script.exists()}\n")
                df.write(f"OpenCompass path exists: {self.opencompass_path.exists()}\n")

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

                # 重要改变：在 base_dir 而不是 evaluation_dir 下运行
                process = subprocess.Popen(
                    cmd,
                    stdout=f,
                    stderr=subprocess.STDOUT,
                    text=True,
                    env=env,
                    cwd=str(self.base_dir),  # 改为在项目根目录运行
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
                keywords = ['error', 'exception', 'traceback', 'failed', 'import']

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
                            # 相对于 evaluation 目录的路径
                            work_dir = self.evaluation_dir / work_dir_str[2:]
                        elif work_dir_str.startswith('../'):
                            # 相对于 backend 目录的路径
                            work_dir = self.base_dir / work_dir_str[3:]
                        elif os.path.isabs(work_dir_str):
                            # 绝对路径
                            work_dir = Path(work_dir_str)
                        else:
                            # 其他相对路径，假设相对于 evaluation 目录
                            work_dir = self.evaluation_dir / work_dir_str

                        # 如果路径不存在，尝试其他可能的位置
                        if not work_dir.exists():
                            # 尝试相对于 base_dir
                            alt_work_dir = self.base_dir / work_dir_str.lstrip('./')
                            if alt_work_dir.exists():
                                work_dir = alt_work_dir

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