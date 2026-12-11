from django.urls import path
from .views import member_list, member_create, member_detail, member_edit

urlpatterns = [
    path('', member_list, name='member_list'),
    path('add/', member_create, name='member_create'),
    path('<int:pk>/', member_detail, name='member_detail'),
    path('<int:pk>/edit/', member_edit, name='member_edit'),
]
