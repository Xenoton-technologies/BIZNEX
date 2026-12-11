from django.contrib import admin
from .models import AIConversation, AIMessage, AIActionLog, AIUsageLog


@admin.register(AIConversation)
class AIConversationAdmin(admin.ModelAdmin):
    list_display = ('owner', 'organization', 'title', 'updated_at')


@admin.register(AIMessage)
class AIMessageAdmin(admin.ModelAdmin):
    list_display = ('conversation', 'role', 'action_type', 'action_status', 'created_at')


@admin.register(AIActionLog)
class AIActionLogAdmin(admin.ModelAdmin):
    list_display = ('conversation', 'actor', 'action_type', 'status', 'created_at')


@admin.register(AIUsageLog)
class AIUsageLogAdmin(admin.ModelAdmin):
    list_display = ('conversation', 'provider', 'model', 'input_tokens', 'output_tokens')