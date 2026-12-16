from django.urls import path
from .views import (
    closed_business_list,
    closed_business_review,
    referral_create,
    referral_detail,
    referral_list,
)

urlpatterns = [
    path('', referral_list, name='referral_list'),
    path('create/', referral_create, name='referral_create'),
    path('closed-business/', closed_business_list, name='closed_business_list'),
    path('closed-business/<int:pk>/<str:action>/', closed_business_review, name='closed_business_review'),
    path('<int:pk>/', referral_detail, name='referral_detail'),
]
