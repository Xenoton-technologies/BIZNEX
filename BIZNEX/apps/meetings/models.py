from django.db import models
from django.contrib.auth.models import User
from django.utils.crypto import get_random_string
from apps.organizations.models import Organization


def _default_checkin_code():
    return get_random_string(6, 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789')


class Meeting(models.Model):
    MODE_CHOICES = [('in_person', 'In Person'), ('online', 'Online / Video'), ('phone', 'Phone')]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='meetings')
    title = models.CharField(max_length=200)
    date = models.DateField()
    time = models.TimeField()
    location = models.CharField(max_length=255, blank=True)
    meeting_mode = models.CharField(max_length=20, choices=MODE_CHOICES, default='in_person')
    topics = models.CharField(max_length=255, blank=True)
    business_opportunities = models.TextField(blank=True)
    follow_up_actions = models.TextField(blank=True)
    participants = models.ManyToManyField(User, related_name='meetings', blank=True)
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=[('scheduled', 'Scheduled'), ('completed', 'Completed'), ('cancelled', 'Cancelled')], default='scheduled')
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_meetings')
    created_at = models.DateTimeField(auto_now_add=True)
    end_time = models.TimeField(blank=True, null=True)
    meeting_type = models.CharField(max_length=50, default='business')
    reminder_minutes = models.PositiveIntegerField(default=15)
    timezone = models.CharField(max_length=100, default='UTC')
    action_items = models.TextField(blank=True, default='')
    checkin_code = models.CharField(max_length=12, blank=True, default=_default_checkin_code)
    version = models.PositiveIntegerField(default=1)
    idempotency_key = models.CharField(max_length=80, blank=True)

    class Meta:
        ordering = ['date', 'time']


class MeetingAttendance(models.Model):
    STATUS_CHOICES = [
        ('invited', 'Invited'),
        ('attended', 'Attended'),
        ('absent', 'Absent'),
    ]
    METHOD_CHOICES = [
        ('manual', 'Manual'),
        ('qr', 'QR Check-in'),
        ('code', 'Short Code'),
    ]
    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name='attendance_records')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='meeting_attendance')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='invited')
    checkin_method = models.CharField(max_length=20, choices=METHOD_CHOICES, default='manual')
    checked_in_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ('meeting', 'user')

    def __str__(self):
        return f'{self.meeting_id} - {self.user} ({self.status})'


class FollowUpTask(models.Model):
    STATUS_CHOICES = [('pending', 'Pending'), ('completed', 'Completed'), ('cancelled', 'Cancelled')]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='follow_up_tasks')
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='created_tasks')
    assigned_to = models.ForeignKey(User, on_delete=models.CASCADE, related_name='assigned_tasks')
    title = models.CharField(max_length=200)
    notes = models.TextField(blank=True)
    due_at = models.DateTimeField()
    reminder_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    related_referral = models.ForeignKey('referrals.Referral', on_delete=models.SET_NULL, null=True, blank=True)
    related_meeting = models.ForeignKey(Meeting, on_delete=models.SET_NULL, null=True, blank=True)
    related_visitor = models.ForeignKey('events.Visitor', on_delete=models.SET_NULL, null=True, blank=True)
    related_lead = models.ForeignKey('crm.Lead', on_delete=models.SET_NULL, null=True, blank=True)
    version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['due_at', '-created_at']
        indexes = [models.Index(fields=['assigned_to', 'status', 'due_at'])]

    def __str__(self):
        return self.title
