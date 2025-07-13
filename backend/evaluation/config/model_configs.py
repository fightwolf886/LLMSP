# =====================================================
# evaluation/configs/model_configs.py
# =====================================================
"""模型配置"""

MODEL_CONFIGS = {
    # Ollama模型配置
    'ollama': {
        'provider': 'ollama',
        'base_url': 'http://172.27.187.5:11434',
        'timeout': 300,
        'retry_times': 3,
        'models': {
            'deepseek-R1:14b': {
                'max_tokens': 4096,
                'context_window': 32768,
                'supports_system_prompt': True,
                'default_temperature': 0.7,
                'special_tokens': {
                    'think_start': '<think>',
                    'think_end': '</think>',
                },
            },
            'llama2:7b': {
                'max_tokens': 2048,
                'context_window': 4096,
                'supports_system_prompt': True,
                'default_temperature': 0.7,
            },
            'qwen2.5:latest': {
                'max_tokens': 4096,
                'context_window': 32768,
                'supports_system_prompt': True,
                'default_temperature': 0.7,
            },
            'mistral:7b': {
                'max_tokens': 2048,
                'context_window': 8192,
                'supports_system_prompt': False,
                'default_temperature': 0.7,
            },
        }
    },

    # OpenAI模型配置（如果需要对比）
    'openai': {
        'provider': 'openai',
        'api_key': 'your-api-key',
        'base_url': 'https://api.openai.com/v1',
        'timeout': 60,
        'retry_times': 3,
        'models': {
            'gpt-3.5-turbo': {
                'max_tokens': 4096,
                'context_window': 4096,
                'supports_system_prompt': True,
                'default_temperature': 0.7,
            },
            'gpt-4': {
                'max_tokens': 8192,
                'context_window': 8192,
                'supports_system_prompt': True,
                'default_temperature': 0.7,
            },
        }
    },

    # 自定义模型配置
    'custom': {
        'provider': 'custom',
        'endpoint': 'http://your-custom-model-api',
        'auth_type': 'bearer',  # or 'basic', 'none'
        'models': {
            'custom-model-v1': {
                'max_tokens': 2048,
                'context_window': 4096,
                'supports_system_prompt': True,
                'default_temperature': 0.7,
            },
        }
    },
}

# 模型评测配置
EVALUATION_PRESETS = {
    'quick': {
        'name': '快速评测',
        'description': '快速评估模型基本能力',
        'sample_size': 0.1,  # 使用10%的数据
        'timeout_per_sample': 30,
        'parallel_requests': 5,
    },
    'standard': {
        'name': '标准评测',
        'description': '标准评测流程',
        'sample_size': 0.5,  # 使用50%的数据
        'timeout_per_sample': 60,
        'parallel_requests': 3,
    },
    'comprehensive': {
        'name': '全面评测',
        'description': '全面深入的评测',
        'sample_size': 1.0,  # 使用全部数据
        'timeout_per_sample': 120,
        'parallel_requests': 1,
    },
}
