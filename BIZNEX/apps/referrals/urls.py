from django.urls import path
from .views import (
    closed_business_list,
    closed_business_review,
    referral_create,
    referral_delete,
    referral_detail,
    referral_edit,
    referral_feedback,
    referral_followup,
    referral_list,
)

urlpatterns = [
    path('', referral_list, name='referral_list'),
    path('create/', referral_create, name='referral_create'),
    path('closed-business/', closed_business_list, name='closed_business_list'),
    path('closed-business/<int:pk>/<str:action>/', closed_business_review, name='closed_business_review'),
    path('<int:pk>/edit/', referral_edit, name='referral_edit'),
    path('<int:pk>/delete/', referral_delete, name='referral_delete'),
    path('<int:pk>/followup/', referral_followup, name='referral_followup'),
    path('<int:pk>/feedback/', referral_feedback, name='referral_feedback'),
    path('<int:pk>/', referral_detail, name='referral_detail'),
]
