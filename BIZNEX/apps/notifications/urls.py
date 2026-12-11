from django.urls import path
from .views import notification_list, notification_read, notification_count, notification_mark_all

urlpatterns = [
    path('', notification_list, name='notification_list'),
    path('count/', notification_count, name='notification_count'),
    path('mark-all/', notification_mark_all, name='notification_mark_all'),
    path('<int:pk>/read/', notification_read, name='notification_read'),
]
