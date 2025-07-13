from django.test import TestCase, TransactionTestCase
from django.contrib.auth.models import User
from django.urls import reverse
from django.core.cache import cache
from rest_framework.test import APITestCase
from rest_framework import status
from unittest.mock import patch, MagicMock, Mock
import json
from datetime import datetime, timedelta

from .models import Conversation, Message, SystemConfig
from .serializers import (
    ConversationSerializer,
    MessageSerializer,
    ChatRequestSerializer,
    SystemConfigSerializer
)
from .ollama_service import OllamaService
from .deepseek_service import DeepSeekService


class ModelTestCase(TestCase):
    """测试模型"""

    def setUp(self):
        self.user = User.objects.create_user(
            username='testuser',
            password='testpass'
        )

    def test_conversation_creation(self):
        """测试会话创建"""
        conversation = Conversation.objects.create(
            user=self.user,
            title="测试会话"
        )

        self.assertEqual(conversation.title, "测试会话")
        self.assertEqual(conversation.user, self.user)
        self.assertTrue(conversation.created_at)
        self.assertTrue(conversation.updated_at)

    def test_conversation_str(self):
        """测试会话字符串表示"""
        conversation = Conversation.objects.create(
            title="测试会话"
        )
        self.assertEqual(str(conversation), "测试会话")

        # 测试无标题的情况
        conversation2 = Conversation.objects.create()
        self.assertEqual(str(conversation2), f"会话 {conversation2.id}")

    def test_message_creation(self):
        """测试消息创建"""
        conversation = Conversation.objects.create(
            user=self.user,
            title="测试会话"
        )

        message = Message.objects.create(
            conversation=conversation,
            role='user',
            content='你好，这是测试消息',
            model_name='llama2'
        )

        self.assertEqual(message.conversation, conversation)
        self.assertEqual(message.role, 'user')
        self.assertEqual(message.content, '你好，这是测试消息')
        self.assertEqual(message.model_name, 'llama2')

    def test_message_ordering(self):
        """测试消息排序"""
        conversation = Conversation.objects.create()

        msg1 = Message.objects.create(
            conversation=conversation,
            role='user',
            content='第一条消息'
        )

        msg2 = Message.objects.create(
            conversation=conversation,
            role='assistant',
            content='第二条消息'
        )

        messages = list(conversation.messages.all())
        self.assertEqual(messages[0], msg1)
        self.assertEqual(messages[1], msg2)

    def test_system_config(self):
        """测试系统配置"""
        # 测试设置配置
        SystemConfig.set_config('test_key', 'test_value', '测试配置')

        # 测试获取配置
        value = SystemConfig.get_config('test_key')
        self.assertEqual(value, 'test_value')

        # 测试获取不存在的配置
        default_value = SystemConfig.get_config('non_existent', 'default')
        self.assertEqual(default_value, 'default')

        # 测试更新配置
        SystemConfig.set_config('test_key', 'new_value')
        value = SystemConfig.get_config('test_key')
        self.assertEqual(value, 'new_value')


class SerializerTestCase(TestCase):
    """测试序列化器"""

    def setUp(self):
        self.user = User.objects.create_user(
            username='testuser',
            password='testpass'
        )
        self.conversation = Conversation.objects.create(
            user=self.user,
            title="测试会话"
        )
        self.message = Message.objects.create(
            conversation=self.conversation,
            role='user',
            content='测试消息内容'
        )

    def test_message_serializer(self):
        """测试消息序列化器"""
        serializer = MessageSerializer(self.message)
        data = serializer.data

        self.assertEqual(data['role'], 'user')
        self.assertEqual(data['content'], '测试消息内容')
        self.assertIn('created_at', data)

    def test_conversation_serializer(self):
        """测试会话序列化器"""
        serializer = ConversationSerializer(self.conversation)
        data = serializer.data

        self.assertEqual(data['title'], '测试会话')
        self.assertEqual(data['message_count'], 1)
        self.assertIsNotNone(data['last_message'])
        self.assertEqual(len(data['messages']), 1)

    def test_chat_request_serializer(self):
        """测试聊天请求序列化器"""
        # 测试有效数据
        data = {
            'message': '你好',
            'provider': 'ollama'
        }
        serializer = ChatRequestSerializer(data=data)
        self.assertTrue(serializer.is_valid())

        # 测试无效数据（空消息）
        data = {'message': '   '}
        serializer = ChatRequestSerializer(data=data)
        self.assertFalse(serializer.is_valid())

    def test_system_config_serializer(self):
        """测试系统配置序列化器"""
        data = {
            'ollama_base_url': 'http://localhost:11434',
            'deepseek_api_key': 'test_key',
            'default_provider': 'ollama'
        }
        serializer = SystemConfigSerializer(data=data)
        self.assertTrue(serializer.is_valid())

        # 测试无效URL
        data = {'ollama_base_url': 'invalid_url'}
        serializer = SystemConfigSerializer(data=data)
        self.assertFalse(serializer.is_valid())


class APITestCase(APITestCase):
    """测试API端点"""

    def setUp(self):
        self.user = User.objects.create_user(
            username='testuser',
            password='testpass'
        )
        # 清除缓存
        cache.clear()

    def test_conversation_list(self):
        """测试获取会话列表"""
        # 创建测试数据
        Conversation.objects.create(title="会话1")
        Conversation.objects.create(title="会话2")

        url = reverse('conversation-list')
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 2)

    def test_conversation_create(self):
        """测试创建会话"""
        url = reverse('conversation-list')
        data = {'title': '新会话'}

        response = self.client.post(url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['title'], '新会话')

    def test_conversation_detail(self):
        """测试获取会话详情"""
        conversation = Conversation.objects.create(title="测试会话")
        Message.objects.create(
            conversation=conversation,
            role='user',
            content='测试消息'
        )

        url = reverse('conversation-detail', kwargs={'pk': conversation.id})
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['title'], '测试会话')
        self.assertEqual(len(response.data['messages']), 1)

    def test_conversation_delete(self):
        """测试删除会话"""
        conversation = Conversation.objects.create(title="待删除会话")

        url = reverse('conversation-detail', kwargs={'pk': conversation.id})
        response = self.client.delete(url)

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Conversation.objects.filter(id=conversation.id).exists())

    @patch('chat.views.OllamaService')
    def test_chat_endpoint(self, mock_ollama_class):
        """测试聊天端点"""
        # 设置mock
        mock_ollama = MagicMock()
        mock_ollama_class.return_value = mock_ollama
        mock_ollama.default_model = 'llama2'
        mock_ollama.chat.return_value = {
            'message': {'role': 'assistant', 'content': 'AI回复'},
            'model': 'llama2'
        }

        url = reverse('conversation-chat')
        data = {
            'message': '你好',
            'provider': 'ollama'
        }

        response = self.client.post(url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('conversation_id', response.data)
        self.assertEqual(response.data['message']['content'], 'AI回复')

        # 验证创建了会话和消息
        conversation = Conversation.objects.get(id=response.data['conversation_id'])
        self.assertEqual(conversation.messages.count(), 2)  # 用户消息和AI回复

    @patch('chat.views.OllamaService')
    def test_chat_with_existing_conversation(self, mock_ollama_class):
        """测试使用已存在会话的聊天"""
        # 创建会话
        conversation = Conversation.objects.create(title="已存在会话")

        # 设置mock
        mock_ollama = MagicMock()
        mock_ollama_class.return_value = mock_ollama
        mock_ollama.default_model = 'llama2'
        mock_ollama.chat.return_value = {
            'message': {'role': 'assistant', 'content': 'AI回复'}
        }

        url = reverse('conversation-chat')
        data = {
            'message': '继续对话',
            'conversation_id': conversation.id,
            'provider': 'ollama'
        }

        response = self.client.post(url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['conversation_id'], conversation.id)

    def test_chat_with_invalid_conversation(self):
        """测试使用无效会话ID"""
        url = reverse('conversation-chat')
        data = {
            'message': '测试',
            'conversation_id': 99999
        }

        response = self.client.post(url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_clear_messages(self):
        """测试清空会话消息"""
        conversation = Conversation.objects.create(title="测试会话")
        Message.objects.create(conversation=conversation, role='user', content='消息1')
        Message.objects.create(conversation=conversation, role='assistant', content='消息2')

        url = reverse('conversation-clear-messages', kwargs={'pk': conversation.id})
        response = self.client.delete(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(conversation.messages.count(), 0)

    @patch('chat.views.OllamaService')
    def test_model_list_available(self, mock_ollama_class):
        """测试获取可用模型列表"""
        mock_ollama = MagicMock()
        mock_ollama_class.return_value = mock_ollama
        mock_ollama.list_models.return_value = [
            {'name': 'llama2', 'size': '3.8GB'},
            {'name': 'mistral', 'size': '4.1GB'}
        ]
        mock_ollama.default_model = 'llama2'

        url = reverse('model-list-available')
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['models']), 2)
        self.assertEqual(response.data['provider'], 'ollama')

    @patch('chat.views.OllamaService')
    @patch('chat.views.DeepSeekService')
    def test_health_check(self, mock_deepseek_class, mock_ollama_class):
        """测试健康检查"""
        # 设置Ollama mock
        mock_ollama = MagicMock()
        mock_ollama_class.return_value = mock_ollama
        mock_ollama.check_health.return_value = True
        mock_ollama.base_url = 'http://localhost:11434'
        mock_ollama.default_model = 'llama2'

        # 设置DeepSeek mock
        mock_deepseek = MagicMock()
        mock_deepseek_class.return_value = mock_deepseek
        mock_deepseek.check_health.return_value = True
        mock_deepseek.base_url = 'https://api.deepseek.com'
        mock_deepseek.default_model = 'deepseek-chat'
        mock_deepseek.api_key = 'test_key'

        url = reverse('model-health-check')
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['ollama']['status'], 'healthy')
        self.assertEqual(response.data['deepseek']['status'], 'healthy')

    @patch('chat.views.OllamaService')
    def test_model_config(self, mock_ollama_class):
        """测试获取模型配置"""
        # 设置mock
        mock_ollama = MagicMock()
        mock_ollama_class.return_value = mock_ollama
        mock_ollama.base_url = 'http://localhost:11434'
        mock_ollama.default_model = 'llama2'

        url = reverse('model-config')
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('ollama', response.data)
        self.assertIn('deepseek', response.data)


class ServiceTestCase(TestCase):
    """测试AI服务"""

    def setUp(self):
        cache.clear()

    @patch('requests.post')
    def test_ollama_chat(self, mock_post):
        """测试Ollama聊天服务"""
        # 设置mock响应
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.ok = True
        mock_response.text = json.dumps({
            'message': {'role': 'assistant', 'content': '你好！'},
            'model': 'llama2'
        })
        mock_response.json.return_value = {
            'message': {'role': 'assistant', 'content': '你好！'},
            'model': 'llama2'
        }
        mock_post.return_value = mock_response

        service = OllamaService()
        response = service.chat([{'role': 'user', 'content': '你好'}])

        self.assertEqual(response['message']['content'], '你好！')
        mock_post.assert_called_once()

    @patch('requests.get')
    def test_ollama_health_check(self, mock_get):
        """测试Ollama健康检查"""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_get.return_value = mock_response

        service = OllamaService()
        result = service.check_health()

        self.assertTrue(result)

    @patch('requests.get')
    def test_ollama_list_models(self, mock_get):
        """测试Ollama获取模型列表"""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            'models': [
                {'name': 'llama2', 'size': '3.8GB'},
                {'name': 'mistral', 'size': '4.1GB'}
            ]
        }
        mock_get.return_value = mock_response

        service = OllamaService()
        models = service.list_models()

        self.assertEqual(len(models), 2)
        self.assertEqual(models[0]['name'], 'llama2')

    def test_ollama_clean_deepseek_response(self):
        """测试清理DeepSeek R1格式响应"""
        service = OllamaService()

        # 测试包含<think>标签的内容
        content = "<think>这是思考过程</think>这是最终答案"
        cleaned = service._clean_deepseek_response(content)
        self.assertEqual(cleaned, "这是最终答案")

        # 测试多个<think>标签
        content = "<think>思考1</think>答案1<think>思考2</think>答案2"
        cleaned = service._clean_deepseek_response(content)
        self.assertEqual(cleaned, "答案1答案2")

        # 测试没有<think>标签
        content = "这是普通回复"
        cleaned = service._clean_deepseek_response(content)
        self.assertEqual(cleaned, "这是普通回复")

    @patch('openai.OpenAI')
    def test_deepseek_chat(self, mock_openai_class):
        """测试DeepSeek聊天服务"""
        # 设置mock
        mock_client = MagicMock()
        mock_openai_class.return_value = mock_client

        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = '你好！'
        mock_response.model = 'deepseek-chat'
        mock_response.usage.prompt_tokens = 10
        mock_response.usage.completion_tokens = 5
        mock_response.usage.total_tokens = 15

        mock_client.chat.completions.create.return_value = mock_response

        # 设置API密钥
        SystemConfig.set_config('deepseek_api_key', 'test_key')

        service = DeepSeekService()
        response = service.chat([{'role': 'user', 'content': '你好'}])

        self.assertEqual(response['message']['content'], '你好！')
        self.assertEqual(response['usage']['total_tokens'], 15)

    def test_deepseek_list_models(self):
        """测试DeepSeek获取模型列表"""
        service = DeepSeekService()
        models = service.list_models()

        self.assertTrue(len(models) > 0)
        model_names = [m['name'] for m in models]
        self.assertIn('deepseek-chat', model_names)
        self.assertIn('deepseek-reasoner', model_names)

    def test_deepseek_estimate_tokens(self):
        """测试DeepSeek token估算"""
        service = DeepSeekService()

        # 测试英文
        tokens = service.estimate_tokens("Hello world")
        self.assertGreater(tokens, 0)

        # 测试中文
        tokens = service.estimate_tokens("你好世界")
        self.assertGreater(tokens, 0)

        # 测试混合
        tokens = service.estimate_tokens("Hello 你好")
        self.assertGreater(tokens, 0)


class AsyncTaskTestCase(TransactionTestCase):
    """测试异步任务"""

    @patch('chat.tasks.OllamaService')
    def test_process_ai_chat_async(self, mock_ollama_class):
        """测试异步处理聊天"""
        from .tasks import process_ai_chat_async

        # 创建测试数据
        conversation = Conversation.objects.create(title="测试会话")
        Message.objects.create(
            conversation=conversation,
            role='user',
            content='你好'
        )

        # 设置mock
        mock_ollama = MagicMock()
        mock_ollama_class.return_value = mock_ollama
        mock_ollama.chat.return_value = {
            'message': {'content': 'AI回复'},
            'model': 'llama2'
        }
        mock_ollama.default_model = 'llama2'

        # 执行任务
        messages = [{'role': 'user', 'content': '你好'}]
        result = process_ai_chat_async(conversation.id, messages)

        self.assertEqual(result['status'], 'success')
        self.assertIn('message_id', result)

        # 验证消息已保存
        self.assertEqual(conversation.messages.count(), 2)

    def test_export_conversation_history(self):
        """测试导出会话历史"""
        from .tasks import export_conversation_history

        # 创建测试数据
        conversation = Conversation.objects.create(title="测试会话")
        Message.objects.create(
            conversation=conversation,
            role='user',
            content='用户消息'
        )
        Message.objects.create(
            conversation=conversation,
            role='assistant',
            content='AI回复'
        )

        # 测试JSON导出
        result = export_conversation_history(conversation.id, format='json')
        self.assertIn('content', result)
        self.assertIn('filename', result)

        # 测试Markdown导出
        result = export_conversation_history(conversation.id, format='markdown')
        self.assertIn('content', result)
        self.assertIn('.md', result['filename'])

    def test_cleanup_old_conversations(self):
        """测试清理旧会话"""
        from .tasks import cleanup_old_conversations

        # 创建旧会话
        old_conversation = Conversation.objects.create(title="旧会话")
        old_conversation.updated_at = datetime.now() - timedelta(days=35)
        old_conversation.save()

        # 创建新会话
        new_conversation = Conversation.objects.create(title="新会话")

        # 执行清理
        result = cleanup_old_conversations(days=30)

        self.assertEqual(result['deleted_count'], 1)
        self.assertFalse(Conversation.objects.filter(id=old_conversation.id).exists())
        self.assertTrue(Conversation.objects.filter(id=new_conversation.id).exists())


class IntegrationTestCase(APITestCase):
    """集成测试"""

    def setUp(self):
        cache.clear()

    @patch('chat.views.OllamaService')
    def test_complete_chat_flow(self, mock_ollama_class):
        """测试完整的聊天流程"""
        # 设置mock
        mock_ollama = MagicMock()
        mock_ollama_class.return_value = mock_ollama
        mock_ollama.default_model = 'llama2'
        mock_ollama.chat.side_effect = [
            {'message': {'content': '你好！我是AI助手。'}},
            {'message': {'content': '我可以帮你解答问题。'}}
        ]

        # 1. 创建新会话并发送第一条消息
        url = reverse('conversation-chat')
        response = self.client.post(url, {
            'message': '你好',
            'provider': 'ollama'
        }, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        conversation_id = response.data['conversation_id']

        # 2. 继续对话
        response = self.client.post(url, {
            'message': '你能做什么？',
            'conversation_id': conversation_id,
            'provider': 'ollama'
        }, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # 3. 获取会话详情
        url = reverse('conversation-detail', kwargs={'pk': conversation_id})
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['messages']), 4)  # 2个用户消息 + 2个AI回复

        # 4. 清空消息
        url = reverse('conversation-clear-messages', kwargs={'pk': conversation_id})
        response = self.client.delete(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # 5. 验证消息已清空
        conversation = Conversation.objects.get(id=conversation_id)
        self.assertEqual(conversation.messages.count(), 0)