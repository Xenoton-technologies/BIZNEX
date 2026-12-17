from django.urls import path
from .views import (
    event_create,
    event_delete,
    event_detail,
    event_edit,
    event_list,
    public_visitor_registration,
    visitor_convert_to_lead,
    visitor_create,
    visitor_delete,
    visitor_edit,
    visitor_pipeline,
    visitor_stage_update,
)

urlpatterns = [
    path('register/<uuid:token>/', public_visitor_registration, name='public_visitor_registration'),
    path('', event_list, name='event_list'),
    path('create/', event_create, name='event_create'),
    path('<int:pk>/edit/', event_edit, name='event_edit'),
    path('<int:pk>/delete/', event_delete, name='event_delete'),
    path('<int:pk>/', event_detail, name='event_detail'),
    path('visitors/pipeline/', visitor_pipeline, name='visitor_pipeline'),
    path('visitor/add/', visitor_create, name='visitor_create'),
    path('visitor/<int:pk>/edit/', visitor_edit, name='visitor_edit'),
    path('visitor/<int:pk>/stage/', visitor_stage_update, name='visitor_stage_update'),
    path('visitor/<int:pk>/delete/', visitor_delete, name='visitor_delete'),
    path('visitor/<int:pk>/convert-lead/', visitor_convert_to_lead, name='visitor_convert_to_lead'),
]
