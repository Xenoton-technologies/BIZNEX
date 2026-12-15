from django.urls import path
from .views import event_list, event_create, event_detail, public_visitor_registration, visitor_create, visitor_edit

urlpatterns = [
    path('register/<uuid:token>/', public_visitor_registration, name='public_visitor_registration'),
    path('', event_list, name='event_list'),
    path('create/', event_create, name='event_create'),
    path('<int:pk>/', event_detail, name='event_detail'),
    path('visitor/add/', visitor_create, name='visitor_create'),
    path('visitor/<int:pk>/edit/', visitor_edit, name='visitor_edit'),
]
