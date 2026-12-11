from django.contrib import admin

# Register your models here.
from django.contrib import admin
from .models import Referral, ReferralStatusHistory
admin.site.register(Referral)
admin.site.register(ReferralStatusHistory)
