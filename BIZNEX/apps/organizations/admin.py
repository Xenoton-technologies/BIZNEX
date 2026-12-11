from django.contrib import admin

# Register your models here.
from django.contrib import admin
from .models import Organization, OrganizationMembership, BusinessCategory, BusinessProfile, AuditLog

admin.site.register(BusinessCategory)
admin.site.register(Organization)
admin.site.register(OrganizationMembership)
admin.site.register(BusinessProfile)
admin.site.register(AuditLog)
