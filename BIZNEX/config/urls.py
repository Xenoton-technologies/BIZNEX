"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import include, path, re_path
from django.conf import settings
from django.conf.urls.static import static
from apps.organizations.network_views import (
    chapter_document_by_path,
    gallery_image_by_path,
    group_image_by_path,
)

urlpatterns = [
    path('admin/', admin.site.urls),
    re_path(r'^media/network-gallery/(?P<image_path>.+)$', gallery_image_by_path),
    re_path(r'^media/network-groups/(?P<image_path>.+)$', group_image_by_path),
    re_path(r'^media/chapter-documents/(?P<file_path>.+)$', chapter_document_by_path),
    path('', include('apps.dashboard.urls')),
    path('auth/', include('apps.accounts.urls')),
    path('api/v1/', include('apps.api.urls')),
    path('organizations/', include('apps.organizations.urls')),
    path('members/', include('apps.members.urls')),
    path('referrals/', include('apps.referrals.urls')),
    path('crm/', include('apps.crm.urls')),
    path('meetings/', include('apps.meetings.urls')),
    path('events/', include('apps.events.urls')),
    path('notifications/', include('apps.notifications.urls')),
    path('ai-assistant/', include('apps.ai_assistant.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
