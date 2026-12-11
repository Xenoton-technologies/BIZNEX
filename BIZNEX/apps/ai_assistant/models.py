from django.conf import settings
from django.db import models
from apps.organizations.models import Organization


class AIConversation(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ai_conversations')
    organization = models.ForeignKey(Organization, on_delete=models.SET_NULL, null=True, blank=True)
    title = models.CharField(max_length=200, default='New conversation')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']


class AIMessage(models.Model):
    ROLE_CHOICES = [('user', 'User'), ('assistant', 'Assistant'), ('system', 'System')]
    conversation = models.ForeignKey(AIConversation, on_delete=models.CASCADE, related_name='messages')
    role = models.CharField(max_length=10, choices=ROLE_CHOICES)
    content = models.TextField()
    action_type = models.CharField(max_length=100, blank=True)
    action_status = models.CharField(max_length=20, blank=True)
    action_payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']


class AIActionLog(models.Model):
    conversation = models.ForeignKey(AIConversation, on_delete=models.CASCADE, related_name='action_logs')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action_type = models.CharField(max_length=100)
    status = models.CharField(max_length=20)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class AIUsageLog(models.Model):
    conversation = models.ForeignKey(AIConversation, on_delete=models.CASCADE, related_name='usage_logs')
    provider = models.CharField(max_length=100)
    model = models.CharField(max_length=150, blank=True)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)