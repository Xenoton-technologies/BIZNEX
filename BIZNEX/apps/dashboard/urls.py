from django.urls import path
from .views import landing, dashboard, dashboard_stats, business_directory, visitors, reports, settings

urlpatterns = [
    path('', landing, name='landing'),
    path('api/dashboard-stats/', dashboard_stats, name='dashboard_stats'),
    path('dashboard/', dashboard, name='dashboard'),
    path('directory/', business_directory, name='business_directory'),
    path('visitors/', visitors, name='visitor_list'),
    path('reports/', reports, name='reports'),
    path('settings/', settings, name='settings'),
]
