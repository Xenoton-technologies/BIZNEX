from django.urls import path
from .views import (
    availability_delete,
    availability_edit,
    learning_credit_list,
    learning_credit_review,
    member_availability,
    member_create,
    member_delete,
    member_detail,
    member_edit,
    member_list,
    member_showcase,
)

urlpatterns = [
    path('', member_list, name='member_list'),
    path('add/', member_create, name='member_create'),
    path('availability/', member_availability, name='member_availability'),
    path('availability/<int:pk>/edit/', availability_edit, name='availability_edit'),
    path('availability/<int:pk>/delete/', availability_delete, name='availability_delete'),
    path('learning-credits/', learning_credit_list, name='learning_credit_list'),
    path('learning-credits/<int:pk>/<str:action>/', learning_credit_review, name='learning_credit_review'),
    path('<int:pk>/showcase/', member_showcase, name='member_showcase'),
    path('<int:pk>/edit/', member_edit, name='member_edit'),
    path('<int:pk>/delete/', member_delete, name='member_delete'),
    path('<int:pk>/', member_detail, name='member_detail'),
]
