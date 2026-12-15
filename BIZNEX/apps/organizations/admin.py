from django.contrib import admin

# Register your models here.
from django.contrib import admin
from .models import (
	AuditLog,
	BusinessCategory,
	BusinessProfile,
	ChapterDocument,
	ChapterEmailCampaign,
	ChapterGoal,
	ChapterMessage,
	ChapterNews,
	GalleryPhoto,
	MemberConnection,
	MemberTestimonial,
	NetworkGroup,
	Organization,
	OrganizationMembership,
)

admin.site.register(BusinessCategory)
admin.site.register(Organization)
admin.site.register(OrganizationMembership)
admin.site.register(BusinessProfile)
admin.site.register(AuditLog)
admin.site.register(NetworkGroup)
admin.site.register(MemberConnection)
admin.site.register(MemberTestimonial)
admin.site.register(GalleryPhoto)
admin.site.register(ChapterGoal)
admin.site.register(ChapterNews)
admin.site.register(ChapterEmailCampaign)
admin.site.register(ChapterDocument)
admin.site.register(ChapterMessage)
