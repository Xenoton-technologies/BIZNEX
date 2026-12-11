from django.urls import path
from .views import lead_list, lead_create, lead_detail

urlpatterns = [
    path('', lead_list, name='lead_list'),
    path('create/', lead_create, name='lead_create'),
    path('<int:pk>/', lead_detail, name='lead_detail'),
]
