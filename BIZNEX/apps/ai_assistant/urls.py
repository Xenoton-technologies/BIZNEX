from django.urls import path
from . import views

urlpatterns = [
    path('', views.assistant_page, name='ai_assistant'),
    path('send/', views.send_message, name='ai_send_message'),
    path('conversations/new/', views.new_conversation, name='ai_new_conversation'),
    path('<int:conversation_id>/clear/', views.clear_conversation, name='ai_clear_conversation'),
    path('<int:conversation_id>/delete/', views.delete_conversation, name='ai_delete_conversation'),
]