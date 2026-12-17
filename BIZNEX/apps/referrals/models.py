from django.db import models

# Create your models here.
from django.db import models
from django.contrib.auth.models import User
from apps.organizations.models import Organization


class Referral(models.Model):
    STATUS_CHOICES = [
        ('draft', 'Draft'),
        ('new', 'New'),
        ('pending', 'Pending'),
        ('accepted', 'Accepted'),
        ('returned', 'Returned'),
        ('in_progress', 'In Progress'),
        ('converted', 'Converted'),
        ('not_converted', 'Not Converted'),
        ('rejected', 'Rejected'),
        ('closed', 'Closed'),
    ]
    PRIORITY_CHOICES = [('low','Low'),('normal','Normal'),('high','High'),('urgent','Urgent')]
    SCOPE_CHOICES = [
        ('inside', 'Inside Chapter'),
        ('outside', 'Outside / Cross-Chapter'),
        ('tier_1', 'Tier 1'),
        ('tier_2', 'Tier 2'),
    ]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='referrals')
    target_organization = models.ForeignKey(
        Organization, on_delete=models.SET_NULL, null=True, blank=True, related_name='incoming_cross_referrals',
    )
    sender = models.ForeignKey(User, on_delete=models.PROTECT, related_name='sent_referrals')
    recipient = models.ForeignKey(User, on_delete=models.PROTECT, related_name='received_referrals')
    assigned_member = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_referrals')
    title = models.CharField(max_length=200)
    description = models.TextField()
    contact_person = models.CharField(max_length=150, blank=True)
    contact_details = models.CharField(max_length=255, blank=True)
    referral_scope = models.CharField(max_length=20, choices=SCOPE_CHOICES, default='inside')
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default='normal')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='new')
    follow_up_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    is_deleted = models.BooleanField(default=False)
    version = models.PositiveIntegerField(default=1)
    idempotency_key = models.CharField(max_length=80, blank=True)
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


class ClosedBusinessRecord(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending Approval'),
        ('approved', 'Approved'),
        ('returned', 'Returned for Correction'),
        ('rejected', 'Rejected'),
    ]
    BUSINESS_TYPE_CHOICES = [
        ('new', 'New Business'),
        ('repeat', 'Repeat Business'),
    ]
    CLASSIFICATION_CHOICES = [
        ('inside', 'Inside Chapter'),
        ('outside', 'Outside / Cross-Chapter'),
        ('tier_1', 'Tier 1'),
        ('tier_2', 'Tier 2'),
    ]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='closed_business_records')
    referral = models.ForeignKey(
        Referral, on_delete=models.SET_NULL, null=True, blank=True, related_name='closed_business_records',
    )
    recorded_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='recorded_closed_business')
    beneficiary = models.ForeignKey(User, on_delete=models.PROTECT, related_name='received_closed_business')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=10, default='INR')
    business_type = models.CharField(max_length=20, choices=BUSINESS_TYPE_CHOICES, default='new')
    classification = models.CharField(max_length=20, choices=CLASSIFICATION_CHOICES, default='inside')
    is_confidential = models.BooleanField(default=False)
    is_finalized = models.BooleanField(default=False)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    review_reason = models.CharField(max_length=255, blank=True)
    approved_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_closed_business',
    )
    notes = models.TextField(blank=True)
    version = models.PositiveIntegerField(default=1)
    idempotency_key = models.CharField(max_length=80, blank=True)
    closed_date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-closed_date', '-created_at']
        indexes = [models.Index(fields=['organization', 'status', 'closed_date'])]

    def __str__(self):
        return f'{self.currency} {self.amount} ({self.get_status_display()})'


class ReferralFeedback(models.Model):
    referral = models.ForeignKey(Referral, on_delete=models.CASCADE, related_name='quality_feedback')
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='given_referral_feedback')
    contactability = models.PositiveSmallIntegerField(default=5)
    relevance = models.PositiveSmallIntegerField(default=5)
    completeness = models.PositiveSmallIntegerField(default=5)
    follow_up_quality = models.PositiveSmallIntegerField(default=5)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('referral', 'author')
        ordering = ['-created_at']

    def __str__(self):
        return f'Feedback for Referral #{self.referral_id}'
