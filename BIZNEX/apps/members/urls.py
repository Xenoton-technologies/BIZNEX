from django.urls import path
from .views import (
    learning_credit_list,
    learning_credit_review,
    member_availability,
    member_create,
    member_detail,
    member_edit,
    member_list,
)

urlpatterns = [
    path('', member_list, name='member_list'),
    path('add/', member_create, name='member_create'),
    path('availability/', member_availability, name='member_availability'),
    path('learning-credits/', learning_credit_list, name='learning_credit_list'),
    path('learning-credits/<int:pk>/<str:action>/', learning_credit_review, name='learning_credit_review'),
    path('<int:pk>/', member_detail, name='member_detail'),
    path('<int:pk>/edit/', member_edit, name='member_edit'),
]
