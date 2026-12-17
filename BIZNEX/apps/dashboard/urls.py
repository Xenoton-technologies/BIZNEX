from django.urls import path
from .views import (
    ai_meeting_notes,
    business_directory,
    dashboard,
    dashboard_stats,
    dismiss_onboarding,
    followup_copilot,
    landing,
    one_to_one_planner,
    reports,
    settings,
    smart_matching,
    visitors,
    weekly_coach,
)

urlpatterns = [
    path('', landing, name='landing'),
    path('api/dashboard-stats/', dashboard_stats, name='dashboard_stats'),
    path('dashboard/', dashboard, name='dashboard'),
    path('directory/', business_directory, name='business_directory'),
    path('visitors/', visitors, name='visitor_list'),
    path('reports/', reports, name='reports'),
    path('settings/', settings, name='settings'),
    path('smart/matching/', smart_matching, name='smart_matching'),
    path('smart/followup-copilot/', followup_copilot, name='followup_copilot'),
    path('smart/weekly-coach/', weekly_coach, name='weekly_coach'),
    path('smart/one-to-one-planner/', one_to_one_planner, name='one_to_one_planner'),
    path('smart/meeting-notes/', ai_meeting_notes, name='ai_meeting_notes'),
    path('smart/onboarding/dismiss/', dismiss_onboarding, name='dismiss_onboarding'),
]
