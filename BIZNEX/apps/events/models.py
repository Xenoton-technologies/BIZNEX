import uuid

from django.db import models

# Create your models here.
from django.db import models
from django.contrib.auth.models import User
from apps.organizations.models import Organization, BusinessCategory


class Event(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='events')
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    date = models.DateField()
    time = models.TimeField()
    location = models.CharField(max_length=255, blank=True)
    is_public = models.BooleanField(default=False)
    registration_token = models.UUIDField(default=None, unique=True, editable=False, null=True, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['date', 'time']

    def save(self, *args, **kwargs):
        if self.registration_token is None:
            self.registration_token = uuid.uuid4()
        super().save(*args, **kwargs)


class Visitor(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='visitors')
    name = models.CharField(max_length=150)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    business_category = models.ForeignKey(BusinessCategory, on_delete=models.SET_NULL, null=True, blank=True)
    attended = models.BooleanField(default=False)
    follow_up_status = models.CharField(max_length=20, choices=[('new','New'),('contacted','Contacted'),('qualified','Qualified'),('closed','Closed')], default='new')
    invited_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='invited_visitors',
    )
    confirmation_status = models.CharField(
        max_length=20,
        choices=[('invited', 'Invited'), ('confirmed', 'Confirmed'), ('declined', 'Declined')],
        default='invited',
    )
    converted_lead = models.ForeignKey(
        'crm.Lead', on_delete=models.SET_NULL, null=True, blank=True, related_name='source_visitors',
    )
    created_at = models.DateTimeField(auto_now_add=True)
