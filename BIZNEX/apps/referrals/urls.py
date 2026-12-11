from django.urls import path
from .views import referral_list, referral_create, referral_detail

urlpatterns = [
    path('', referral_list, name='referral_list'),
    path('create/', referral_create, name='referral_create'),
    path('<int:pk>/', referral_detail, name='referral_detail'),
]
