"""
直接测试Ollama服务的脚本
使用方法：python test_ollama_direct.py
"""
import requests
import json

# Ollama服务地址
OLLAMA_URL = "http://172.27.187.5:11434"


def test_ollama_health():
    """测试Ollama服务是否运行"""
    print("1. 测试Ollama服务连接...")
    try:
        response = requests.get(OLLAMA_URL, timeout=5)
        print(f"状态码: {response.status_code}")
        print(f"服务状态: {'正常' if response.status_code == 200 else '异常'}")
    except Exception as e:
        print(f"连接失败: {e}")
    print("-" * 50)


def test_list_models():
    """获取Ollama模型列表"""
    print("2. 获取模型列表...")
    try:
        response = requests.get(f"{OLLAMA_URL}/api/tags")
        if response.status_code == 200:
            data = response.json()
            models = data.get('models', [])
            print(f"找到 {len(models)} 个模型:")
            for model in models:
                print(f"  - {model['name']} (大小: {model.get('size', 'unknown')})")
        else:
            print(f"获取失败，状态码: {response.status_code}")
    except Exception as e:
        print(f"错误: {e}")
    print("-" * 50)


def test_chat():
    """测试聊天功能"""
    print("3. 测试聊天功能...")

    # 选择一个模型（你需要根据实际情况修改）
    model = "deepseek-r1:14b"  # 或者使用你安装的其他模型

    payload = {
        "model": model,
        "messages": [
            {"role": "user", "content": "你好，请用中文回答。1+1等于几？"}
        ],
        "stream": False
    }

    try:
        print(f"使用模型: {model}")
        print("发送消息: 你好，请用中文回答。1+1等于几？")

        response = requests.post(
            f"{OLLAMA_URL}/api/chat",
            json=payload,
            timeout=30
        )

        if response.status_code == 200:
            data = response.json()
            content = data.get('message', {}).get('content', '')
            print(f"AI回复: {content}")
        else:
            print(f"请求失败，状态码: {response.status_code}")
            print(f"响应: {response.text}")
    except Exception as e:
        print(f"错误: {e}")
    print("-" * 50)


def test_generate():
    """测试生成功能"""
    print("4. 测试生成功能...")

    model = "qwen2.5:latest"  # 或者使用你安装的其他模型

    payload = {
        "model": model,
        "prompt": "写一句中文的问候语:",
        "stream": False
    }

    try:
        print(f"使用模型: {model}")
        print("提示词: 写一句中文的问候语:")

        response = requests.post(
            f"{OLLAMA_URL}/api/generate",
            json=payload,
            timeout=30
        )

        if response.status_code == 200:
            data = response.json()
            content = data.get('response', '')
            print(f"生成结果: {content}")
        else:
            print(f"请求失败，状态码: {response.status_code}")
    except Exception as e:
        print(f"错误: {e}")
    print("-" * 50)


def main():
    """主函数"""
    print("=" * 50)
    print(f"Ollama 服务直接测试")
    print(f"服务地址: {OLLAMA_URL}")
    print("=" * 50)

    # 依次运行测试
    test_ollama_health()
    test_list_models()
    test_chat()
    test_generate()

    print("\n如果以上测试都通过，说明Ollama服务正常运行。")
    print("接下来你需要：")
    print("1. 确保Django的settings.py中OLLAMA_BASE_URL设置为:", OLLAMA_URL)
    print("2. 启动Django服务: python manage.py runserver")
    print("3. 使用test_chat_api.py测试Django API")


if __name__ == "__main__":
    main()