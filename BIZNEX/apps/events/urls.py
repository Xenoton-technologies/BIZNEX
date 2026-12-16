from django.urls import path
from .views import (
    event_create,
    event_detail,
    event_list,
    public_visitor_registration,
    visitor_convert_to_lead,
    visitor_create,
    visitor_edit,
)

urlpatterns = [
    path('register/<uuid:token>/', public_visitor_registration, name='public_visitor_registration'),
    path('', event_list, name='event_list'),
    path('create/', event_create, name='event_create'),
    path('<int:pk>/', event_detail, name='event_detail'),
    path('visitor/add/', visitor_create, name='visitor_create'),
    path('visitor/<int:pk>/edit/', visitor_edit, name='visitor_edit'),
    path('visitor/<int:pk>/convert-lead/', visitor_convert_to_lead, name='visitor_convert_to_lead'),
]
