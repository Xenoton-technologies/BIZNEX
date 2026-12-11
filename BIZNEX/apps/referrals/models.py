from django.db import models

# Create your models here.
from django.db import models
from django.contrib.auth.models import User
from apps.organizations.models import Organization


class Referral(models.Model):
    STATUS_CHOICES = [
        ('new','New'),('pending','Pending'),('accepted','Accepted'),('in_progress','In Progress'),
        ('converted','Converted'),('not_converted','Not Converted'),('rejected','Rejected'),
    ]
    PRIORITY_CHOICES = [('low','Low'),('normal','Normal'),('high','High'),('urgent','Urgent')]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='referrals')
    sender = models.ForeignKey(User, on_delete=models.PROTECT, related_name='sent_referrals')
    recipient = models.ForeignKey(User, on_delete=models.PROTECT, related_name='received_referrals')
    assigned_member = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_referrals')
    title = models.CharField(max_length=200)
    description = models.TextField()
    contact_person = models.CharField(max_length=150, blank=True)
    contact_details = models.CharField(max_length=255, blank=True)
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default='normal')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='new')
    notes = models.TextField(blank=True)
    referral_date = models.DateField(auto_now_add=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['organization', 'status'])]

    def __str__(self):
        return self.title


class ReferralStatusHistory(models.Model):
    referral = models.ForeignKey(Referral, on_delete=models.CASCADE, related_name='history')
    status = models.CharField(max_length=20)
    changed_by = models.ForeignKey(User, on_delete=models.PROTECT)
    note = models.TextField(blank=True)
    changed_at = models.DateTimeField(auto_now_add=True)
