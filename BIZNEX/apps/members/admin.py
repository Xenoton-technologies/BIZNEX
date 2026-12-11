from django.contrib import admin
from .models import MemberProfile, MemberAvailability


@admin.register(MemberProfile)
class MemberProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'organization', 'business_name', 'industry', 'status')


@admin.register(MemberAvailability)
class MemberAvailabilityAdmin(admin.ModelAdmin):
    list_display = ('member', 'date', 'start_time', 'end_time', 'status', 'timezone')
