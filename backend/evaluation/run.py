#!/usr/bin/env python
"""OpenCompass 评测运行脚本 - 简化版本"""
import sys
import os

# 获取脚本路径
script_dir = os.path.dirname(os.path.abspath(__file__))

# 方案1：如果 HuggingFace datasets 已安装，先尝试直接导入它
try:
    # 保存原始 sys.path
    original_path = sys.path.copy()

    # 临时移除可能包含 opencompass 的路径
    temp_path = []
    for p in sys.path:
        if 'opencompass' not in p and script_dir not in p:
            temp_path.append(p)
    sys.path = temp_path

    # 导入 HuggingFace datasets
    import datasets as _hf_datasets

    # 恢复 sys.path
    sys.path = original_path

    # 将 HuggingFace datasets 注册到 sys.modules
    sys.modules['datasets'] = _hf_datasets
    print(f"Successfully loaded HuggingFace datasets from: {_hf_datasets.__file__}")

except ImportError as e:
    print(f"Warning: Could not import HuggingFace datasets: {e}")
    print("Some features may not work. Install with: pip install datasets")

# 方案2：设置 OpenCompass 路径
opencompass_path = os.path.join(script_dir, 'opencompass')

# 确保 OpenCompass 在 Python 路径中，但不要放在最前面
if opencompass_path not in sys.path:
    sys.path.append(opencompass_path)

# 设置环境变量
if 'PYTHONPATH' not in os.environ:
    os.environ['PYTHONPATH'] = opencompass_path
else:
    os.environ['PYTHONPATH'] = opencompass_path + os.pathsep + os.environ['PYTHONPATH']

print(f"Working directory: {os.getcwd()}")
print(f"OpenCompass path: {opencompass_path}")

# 现在导入 OpenCompass
try:
    from opencompass.cli.main import main

    print("Successfully imported opencompass.cli.main")
except ImportError as e:
    print(f"Failed to import opencompass: {e}")
    print(f"Current sys.path: {sys.path[:5]}")  # 只显示前5个
    raise

if __name__ == '__main__':
    print("\nStarting OpenCompass evaluation...")
    main()