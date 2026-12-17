from django.urls import path
from .views import lead_create, lead_delete, lead_detail, lead_edit, lead_list

urlpatterns = [
    path('', lead_list, name='lead_list'),
    path('create/', lead_create, name='lead_create'),
    path('<int:pk>/edit/', lead_edit, name='lead_edit'),
    path('<int:pk>/delete/', lead_delete, name='lead_delete'),
    path('<int:pk>/', lead_detail, name='lead_detail'),
]
