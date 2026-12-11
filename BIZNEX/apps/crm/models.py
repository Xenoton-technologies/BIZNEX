from django.db import models

# Create your models here.
from django.db import models
from django.contrib.auth.models import User
from apps.organizations.models import Organization


class Lead(models.Model):
    STAGES = [('new','New'),('contacted','Contacted'),('qualified','Qualified'),('proposal','Proposal'),('negotiation','Negotiation'),('won','Won'),('lost','Lost')]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='leads')
    owner = models.ForeignKey(User, on_delete=models.PROTECT, related_name='owned_leads')
    assigned_to = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_leads')
    name = models.CharField(max_length=200)
    company = models.CharField(max_length=200, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    source = models.CharField(max_length=100, blank=True)
    value = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    status = models.CharField(max_length=20, choices=STAGES, default='new')
    follow_up = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['organization', 'status'])]

    def __str__(self):
        return self.name


class LeadActivity(models.Model):
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name='activities')
    actor = models.ForeignKey(User, on_delete=models.PROTECT)
    activity = models.CharField(max_length=255)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
