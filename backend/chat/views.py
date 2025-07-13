from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from django.http import StreamingHttpResponse
import json
import logging
from .serializers import SystemConfigSerializer
from .models import Conversation, Message
from .serializers import (
    ConversationSerializer,
    ConversationListSerializer,
    MessageSerializer,
    ChatRequestSerializer
)
from .ollama_service import OllamaService

logger = logging.getLogger(__name__)


class ConversationViewSet(viewsets.ModelViewSet):
    """会话视图集"""
    queryset = Conversation.objects.all()
    serializer_class = ConversationSerializer
    permission_classes = [AllowAny]  # 暂时允许所有访问，生产环境应该加上认证

    def get_serializer_class(self):
        if self.action == 'list':
            return ConversationListSerializer
        return ConversationSerializer

    def get_queryset(self):
        # 如果有用户认证，过滤用户的会话
        if self.request.user.is_authenticated:
            return self.queryset.filter(user=self.request.user)
        # 暂时返回所有会话，生产环境应该限制
        return self.queryset.all()

    @action(detail=False, methods=['post'])
    def chat(self, request):
        """处理聊天请求"""
        serializer = ChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = serializer.validated_data
        message_content = data['message']
        conversation_id = data.get('conversation_id')
        model = data.get('model')
        stream = data.get('stream', False)

        # 获取或创建会话
        if conversation_id:
            try:
                conversation = Conversation.objects.get(id=conversation_id)
            except Conversation.DoesNotExist:
                return Response(
                    {'error': '会话不存在'},
                    status=status.HTTP_404_NOT_FOUND
                )
        else:
            # 创建新会话，使用第一条消息的前30个字符作为标题
            conversation = Conversation.objects.create(
                user=request.user if request.user.is_authenticated else None,
                title=message_content[:30] + "..." if len(message_content) > 30 else message_content
            )

        # 保存用户消息
        user_message = Message.objects.create(
            conversation=conversation,
            role='user',
            content=message_content
        )

        # 准备消息历史（包含系统提示词）
        messages = []

        # 添加系统提示词（可选）
        # messages.append({
        #     "role": "system",
        #     "content": "你是一个有帮助的AI助手。"
        # })

        # 添加历史消息
        for msg in conversation.messages.all():
            messages.append({
                "role": msg.role,
                "content": msg.content
            })

        # 调用Ollama
        ollama_service = OllamaService()

        try:
            if stream:
                return self._stream_response(conversation, messages, model, ollama_service)
            else:
                # 非流式响应
                response = ollama_service.chat(messages, model=model)
                assistant_content = response.get('message', {}).get('content', '')

                # 保存助手回复
                assistant_message = Message.objects.create(
                    conversation=conversation,
                    role='assistant',
                    content=assistant_content,
                    model_name=model or ollama_service.default_model
                )

                # 更新会话的更新时间
                conversation.save()

                return Response({
                    'conversation_id': conversation.id,
                    'message': MessageSerializer(assistant_message).data,
                    'user_message': MessageSerializer(user_message).data
                })

        except Exception as e:
            logger.error(f"Chat error: {str(e)}")
            return Response(
                {'error': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    def _stream_response(self, conversation, messages, model, ollama_service):
        """处理流式响应"""

        def generate():
            full_content = ""
            try:
                # 发送开始标记
                yield f"data: {json.dumps({'type': 'start', 'conversation_id': conversation.id})}\n\n"

                # 流式获取响应
                for chunk in ollama_service.chat(messages, model=model, stream=True):
                    if 'message' in chunk:
                        content = chunk['message'].get('content', '')
                        full_content += content

                        # 发送内容块
                        yield f"data: {json.dumps({'type': 'content', 'content': content})}\n\n"

                    # 检查是否完成
                    if chunk.get('done', False):
                        # 保存完整的助手回复
                        assistant_message = Message.objects.create(
                            conversation=conversation,
                            role='assistant',
                            content=full_content,
                            model_name=model or ollama_service.default_model
                        )

                        # 更新会话
                        conversation.save()

                        # 发送完成标记
                        yield f"data: {json.dumps({'type': 'done', 'message_id': assistant_message.id})}\n\n"

            except Exception as e:
                logger.error(f"Stream error: {str(e)}")
                yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"

        response = StreamingHttpResponse(
            generate(),
            content_type='text/event-stream'
        )
        response['Cache-Control'] = 'no-cache'
        response['X-Accel-Buffering'] = 'no'  # 禁用nginx缓冲
        return response

    @action(detail=True, methods=['delete'])
    def clear_messages(self, request, pk=None):
        """清空会话的所有消息"""
        conversation = self.get_object()
        conversation.messages.all().delete()
        return Response({'status': 'messages cleared'})


class ModelViewSet(viewsets.ViewSet):
    """模型管理视图集"""
    permission_classes = [AllowAny]

    @action(detail=False, methods=['get'])
    def config(self, request):
        """获取系统配置"""
        ollama_service = OllamaService()
        return Response({
            'ollama_base_url': ollama_service.base_url,
            'ollama_default_model': ollama_service.default_model
        })

    @action(detail=False, methods=['post'])
    def update_config(self, request):
        """更新系统配置"""
        serializer = SystemConfigSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = serializer.validated_data
        ollama_service = OllamaService()

        # 更新配置
        ollama_service.update_config(
            base_url=data.get('ollama_base_url'),
            default_model=data.get('ollama_default_model')
        )

        # 测试新配置是否可用
        if data.get('ollama_base_url'):
            # 创建新实例以使用新配置
            test_service = OllamaService()
            if not test_service.check_health():
                return Response(
                    {'error': f'无法连接到Ollama服务: {test_service.base_url}'},
                    status=status.HTTP_400_BAD_REQUEST
                )

        return Response({
            'status': 'success',
            'ollama_base_url': ollama_service.base_url,
            'ollama_default_model': ollama_service.default_model
        })
    @action(detail=False, methods=['get'])
    def list_available(self, request):
        """获取可用模型列表"""
        ollama_service = OllamaService()
        try:
            models = ollama_service.list_models()
            return Response({
                'models': models,
                'default_model': ollama_service.default_model
            })
        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=False, methods=['get'])
    def health_check(self, request):
        """健康检查"""
        ollama_service = OllamaService()
        is_healthy = ollama_service.check_health()
        return Response({
            'status': 'healthy' if is_healthy else 'unhealthy',
            'ollama_url': ollama_service.base_url,
            'default_model': ollama_service.default_model
        })

    @action(detail=False, methods=['post'])
    def pull(self, request):
        """拉取（下载）模型"""
        model_name = request.data.get('model_name')
        if not model_name:
            return Response(
                {'error': '请提供模型名称'},
                status=status.HTTP_400_BAD_REQUEST
            )

        ollama_service = OllamaService()

        def generate():
            try:
                for progress in ollama_service.pull_model(model_name):
                    yield f"data: {json.dumps(progress)}\n\n"
            except Exception as e:
                yield f"data: {json.dumps({'error': str(e)})}\n\n"

        response = StreamingHttpResponse(
            generate(),
            content_type='text/event-stream'
        )
        response['Cache-Control'] = 'no-cache'
        return response