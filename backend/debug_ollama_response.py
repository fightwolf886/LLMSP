"""
调试Django Chat API的脚本
"""
import requests
import json

# Django API地址
DJANGO_API = "http://localhost:8000/api/chat"


def debug_django_chat():
    """调试Django聊天API"""
    print("调试Django Chat API")
    print("=" * 60)

    # 测试数据
    chat_data = {
        "message": "你好",
        "model": "deepseek-R1:14b"
    }

    url = f"{DJANGO_API}/conversations/chat/"
    print(f"请求URL: {url}")
    print(f"请求数据: {json.dumps(chat_data, indent=2, ensure_ascii=False)}")
    print("-" * 60)

    try:
        # 发送请求
        response = requests.post(url, json=chat_data, timeout=120)

        print(f"状态码: {response.status_code}")
        print(f"响应头: {dict(response.headers)}")
        print("-" * 60)

        # 打印原始响应
        raw_content = response.text
        print(f"原始响应长度: {len(raw_content)} 字符")

        if response.status_code == 200:
            try:
                data = response.json()
                print("成功响应:")
                print(json.dumps(data, indent=2, ensure_ascii=False))
            except json.JSONDecodeError as e:
                print(f"JSON解析失败: {e}")
                print(f"原始内容: {raw_content[:500]}")
        else:
            print("错误响应:")
            try:
                error_data = response.json()
                print(json.dumps(error_data, indent=2, ensure_ascii=False))
            except:
                print(f"原始错误内容: {raw_content}")

    except requests.exceptions.Timeout:
        print("请求超时（120秒）")
    except requests.exceptions.ConnectionError:
        print("无法连接到Django服务器")
    except Exception as e:
        print(f"其他错误: {e}")


def check_django_logs():
    """提示查看Django日志"""
    print("\n" + "=" * 60)
    print("重要提示：")
    print("1. 请查看Django服务器的控制台输出，查找详细的错误信息")
    print("2. 如果看到'JSON解析失败'错误，可能是Ollama返回了非JSON格式")
    print("3. 如果看到超时错误，可能需要增加超时时间")
    print("\n建议的故障排除步骤：")
    print("1. 运行 debug_ollama_response.py 检查Ollama直接响应")
    print("2. 确保Ollama服务正常运行")
    print("3. 确保模型 'deepseek-R1:14b' 已经安装")
    print("4. 检查Django settings.py中的OLLAMA_BASE_URL是否正确")


if __name__ == "__main__":
    debug_django_chat()
    check_django_logs()