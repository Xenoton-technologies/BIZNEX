from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    AIChatAPIView,
    AIConversationViewSet,
    BusinessDirectoryViewSet,
    CalendarViewSet,
    ChapterHealthAPIView,
    ClosedBusinessAPIView,
    DashboardAPIView,
    EventViewSet,
    FollowUpTaskAPIView,
    LeadViewSet,
    LearningCreditAPIView,
    LoginView,
    LogoutAPIView,
    MeetingQRCheckinAPIView,
    MeetingViewSet,
    MemberAvailabilityAPIView,
    MemberViewSet,
    NotificationViewSet,
    OrganizationViewSet,
    PalmsReportAPIView,
    PasswordResetAPIView,
    ProfileAPIView,
    ReferralViewSet,
    ReportSummaryAPIView,
    SmartMatchingAPIView,
    SyncDeltaAPIView,
    UserViewSet,
    VisitorViewSet,
    WeeklyCoachAPIView,
)

router = DefaultRouter()
router.register('users', UserViewSet, basename='api-users')
router.register('organizations', OrganizationViewSet, basename='api-organizations')
router.register('members', MemberViewSet, basename='api-members')
router.register('business-directory', BusinessDirectoryViewSet, basename='api-business-directory')
router.register('referrals', ReferralViewSet, basename='api-referrals')
router.register('meetings', MeetingViewSet, basename='api-meetings')
router.register('calendar', CalendarViewSet, basename='api-calendar')
router.register('crm', LeadViewSet, basename='api-crm')
router.register('events', EventViewSet, basename='api-events')
router.register('visitors', VisitorViewSet, basename='api-visitors')
router.register('notifications', NotificationViewSet, basename='api-notifications')
router.register('ai', AIConversationViewSet, basename='api-ai-conversations')

urlpatterns = [
    path('auth/login/', LoginView.as_view(), name='api-login'),
    path('auth/token/refresh/', TokenRefreshView.as_view(), name='api-token-refresh'),
    path('auth/logout/', LogoutAPIView.as_view(), name='api-logout'),
    path('auth/password-reset/', PasswordResetAPIView.as_view(), name='api-password-reset'),
    path('profile/', ProfileAPIView.as_view(), name='api-profile'),
    path('dashboard/', DashboardAPIView.as_view(), name='api-dashboard'),
    path('availability/', MemberAvailabilityAPIView.as_view(), name='api-availability'),
    path('closed-business/', ClosedBusinessAPIView.as_view(), name='api-closed-business'),
    path('learning-credits/', LearningCreditAPIView.as_view(), name='api-learning-credits'),
    path('tasks/', FollowUpTaskAPIView.as_view(), name='api-tasks'),
    path('meetings/<int:pk>/checkin/', MeetingQRCheckinAPIView.as_view(), name='api-meeting-checkin'),
    path('matching/', SmartMatchingAPIView.as_view(), name='api-matching'),
    path('coach/', WeeklyCoachAPIView.as_view(), name='api-coach'),
    path('palms/', PalmsReportAPIView.as_view(), name='api-palms'),
    path('chapter-health/', ChapterHealthAPIView.as_view(), name='api-chapter-health'),
    path('sync/', SyncDeltaAPIView.as_view(), name='api-sync'),
    path('reports/', ReportSummaryAPIView.as_view(), name='api-reports'),
    path('ai/chat/', AIChatAPIView.as_view(), name='api-ai-chat'),
    path('', include(router.urls)),
]
