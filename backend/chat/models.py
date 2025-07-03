from django.db import models
from django.contrib.auth.models import User


class Conversation(models.Model):
    """会话模型"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True, related_name='conversations')
    title = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']
        verbose_name = '会话'
        verbose_name_plural = '会话'

    def __str__(self):
        return self.title or f"会话 {self.id}"


class Message(models.Model):
    """消息模型"""
    ROLE_CHOICES = [
        ('user', '用户'),
        ('assistant', '助手'),
        ('system', '系统'),
    ]

    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name='messages'
    )
    role = models.CharField(max_length=10, choices=ROLE_CHOICES)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    # 可选：存储模型相关信息
    model_name = models.CharField(max_length=100, blank=True)
    tokens_used = models.IntegerField(default=0)

    class Meta:
        ordering = ['created_at']
        verbose_name = '消息'
        verbose_name_plural = '消息'

    def __str__(self):
        return f"{self.get_role_display()}: {self.content[:50]}..."