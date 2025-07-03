"""
简单测试Django Chat API
"""
import requests
import json
import time

# Django API地址
BASE_URL = "http://localhost:8000/api/chat"


def simple_chat_test():
    """简单的聊天测试"""
    print("简单聊天测试")
    print("=" * 50)

    # 测试消息
    messages = [
        "你好",
        "1+1等于几？",
        "用一句话介绍你自己"
    ]

    conversation_id = None

    for i, message in enumerate(messages, 1):
        print(f"\n测试 {i}: {message}")
        print("-" * 30)

        chat_data = {
            "message": message,
            "model": "deepseek-R1:14b"
        }

        if conversation_id:
            chat_data["conversation_id"] = conversation_id

        try:
            start_time = time.time()
            response = requests.post(
                f"{BASE_URL}/conversations/chat/",
                json=chat_data,
                timeout=120
            )
            elapsed_time = time.time() - start_time

            print(f"状态码: {response.status_code}")
            print(f"响应时间: {elapsed_time:.2f}秒")

            if response.status_code == 200:
                data = response.json()

                # 保存会话ID
                if not conversation_id:
                    conversation_id = data.get('conversation_id')
                    print(f"会话ID: {conversation_id}")

                # 显示AI回复
                ai_response = data.get('message', {}).get('content', '无内容')
                print(f"AI回复: {ai_response[:200]}{'...' if len(ai_response) > 200 else ''}")

            else:
                print("错误响应:")
                try:
                    error_data = response.json()
                    print(json.dumps(error_data, indent=2, ensure_ascii=False))
                except:
                    print(f"原始响应: {response.text[:500]}")
                break

        except requests.exceptions.Timeout:
            print("请求超时（120秒）")
            break
        except Exception as e:
            print(f"错误: {e}")
            break

        # 稍微等待一下
        time.sleep(1)

    print("\n" + "=" * 50)
    print("测试完成")


def test_stream_simple():
    """简单的流式测试"""
    print("\n\n流式聊天测试")
    print("=" * 50)

    chat_data = {
        "message": "数到5",
        "model": "deepseek-R1:14b",
        "stream": True
    }

    try:
        response = requests.post(
            f"{BASE_URL}/conversations/chat/",
            json=chat_data,
            stream=True,
            timeout=60
        )

        print("接收流式响应:")
        for line in response.iter_lines():
            if line:
                line_str = line.decode('utf-8')
                if line_str.startswith('data: '):
                    try:
                        data = json.loads(line_str[6:])
                        if data.get('type') == 'content':
                            print(data.get('content', ''), end='', flush=True)
                        elif data.get('type') == 'done':
                            print(f"\n完成")
                            break
                        elif data.get('type') == 'error':
                            print(f"\n错误: {data.get('error')}")
                            break
                    except:
                        pass

    except Exception as e:
        print(f"流式测试错误: {e}")


if __name__ == "__main__":
    # 先测试普通聊天
    simple_chat_test()

    # 再测试流式聊天
    # test_stream_simple()  # 可选