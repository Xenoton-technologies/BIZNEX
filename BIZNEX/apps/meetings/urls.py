from django.urls import path
from .views import (
    meeting_attendance,
    meeting_calendar,
    meeting_cancel,
    meeting_checkin,
    meeting_create,
    meeting_edit,
    meeting_list,
    meeting_qr,
    one_to_one_history,
    task_delete,
    task_list,
    task_toggle,
)

urlpatterns = [
    path('', meeting_list, name='meeting_list'),
    path('one-to-ones/', one_to_one_history, name='one_to_one_history'),
    path('checkin/', meeting_checkin, name='meeting_checkin'),
    path('tasks/', task_list, name='task_list'),
    path('tasks/<int:pk>/toggle/', task_toggle, name='task_toggle'),
    path('tasks/<int:pk>/delete/', task_delete, name='task_delete'),
    path('create/', meeting_create, name='meeting_create'),
    path('calendar/', meeting_calendar, name='meeting_calendar'),
    path('<int:pk>/qr/', meeting_qr, name='meeting_qr'),
    path('<int:pk>/edit/', meeting_edit, name='meeting_edit'),
    path('<int:pk>/cancel/', meeting_cancel, name='meeting_cancel'),
    path('<int:pk>/attendance/', meeting_attendance, name='meeting_attendance'),
]
