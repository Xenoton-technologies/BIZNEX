from django.db import models

# Create your models here.
from django.db import models
from django.contrib.auth.models import User
from apps.organizations.models import Organization, BusinessCategory


class MemberProfile(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='member_profiles')
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='member_profiles')
    business_name = models.CharField(max_length=200, blank=True)
    designation = models.CharField(max_length=100, blank=True)
    industry = models.ForeignKey(BusinessCategory, on_delete=models.SET_NULL, null=True, blank=True)
    skills = models.CharField(max_length=255, blank=True)
    bio_description = models.TextField(blank=True)
    ideal_customer_profile = models.TextField(blank=True)
    services = models.TextField(blank=True)
    service_areas = models.CharField(max_length=255, blank=True)
    approved_links = models.TextField(blank=True)
    leadership_role_title = models.CharField(max_length=120, blank=True)
    is_public_showcase = models.BooleanField(default=True)
    show_contact_in_showcase = models.BooleanField(default=True)
    version = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=20, choices=[('active','Active'),('inactive','Inactive')], default='active')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('user', 'organization')
        indexes = [models.Index(fields=['organization', 'status'])]

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} - {self.organization.name}"


class MemberAvailability(models.Model):
    STATUS_CHOICES = [
        ('available', 'Available'),
        ('busy', 'Busy'),
        ('unavailable', 'Unavailable'),
    ]
    member = models.ForeignKey(MemberProfile, on_delete=models.CASCADE, related_name='availability')
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='available')
    timezone = models.CharField(max_length=100, default='UTC')
    notes = models.CharField(max_length=255, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['date', 'start_time']
        indexes = [models.Index(fields=['member', 'date', 'status'])]

    def __str__(self):
        return f"{self.member} - {self.date} {self.start_time}-{self.end_time}: {self.status}"


class LearningCredit(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending Approval'),
        ('approved', 'Approved'),
        ('returned', 'Returned for Correction'),
        ('rejected', 'Rejected'),
    ]
    ACTIVITY_TYPE_CHOICES = [
        ('workshop', 'Workshop / Training'),
        ('webinar', 'Webinar'),
        ('book', 'Book / Audio'),
        ('podcast', 'Business Podcast'),
        ('leadership', 'Leadership Session'),
        ('other', 'Other'),
    ]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='learning_credits')
    member = models.ForeignKey(MemberProfile, on_delete=models.CASCADE, related_name='learning_credits')
    activity_type = models.CharField(max_length=30, choices=ACTIVITY_TYPE_CHOICES, default='workshop')
    title = models.CharField(max_length=180)
    credits = models.DecimalField(max_digits=5, decimal_places=2)
    activity_date = models.DateField()
    evidence_file = models.FileField(upload_to='ceu-evidence/%Y/%m/', blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    review_reason = models.CharField(max_length=255, blank=True)
    approved_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_learning_credits',
    )
    notes = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-activity_date', '-created_at']
        indexes = [models.Index(fields=['organization', 'status', 'activity_date'])]

    def __str__(self):
        return f'{self.member} - {self.title} ({self.credits})'
