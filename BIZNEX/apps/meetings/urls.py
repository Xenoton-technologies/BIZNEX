from django.urls import path
from .views import meeting_list, meeting_create, meeting_calendar, meeting_edit, meeting_cancel
urlpatterns = [
    path('', meeting_list, name='meeting_list'),
    path('create/', meeting_create, name='meeting_create'),
    path('calendar/', meeting_calendar, name='meeting_calendar'),
    path('<int:pk>/edit/', meeting_edit, name='meeting_edit'),
    path('<int:pk>/cancel/', meeting_cancel, name='meeting_cancel'),
]
