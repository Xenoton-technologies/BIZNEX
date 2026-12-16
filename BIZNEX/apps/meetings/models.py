from django.db import models

# Create your models here.
from django.db import models
from django.contrib.auth.models import User
from apps.organizations.models import Organization


class Meeting(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='meetings')
    title = models.CharField(max_length=200)
    date = models.DateField()
    time = models.TimeField()
    location = models.CharField(max_length=255, blank=True)
    participants = models.ManyToManyField(User, related_name='meetings', blank=True)
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=[('scheduled','Scheduled'),('completed','Completed'),('cancelled','Cancelled')], default='scheduled')
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_meetings')
    created_at = models.DateTimeField(auto_now_add=True)
    end_time = models.TimeField(blank=True, null=True)
    meeting_type = models.CharField(max_length=50, default='business')
    reminder_minutes = models.PositiveIntegerField(default=15)
    timezone = models.CharField(max_length=100, default='UTC')
    action_items = models.TextField(blank=True, default='')

    class Meta:
        ordering = ['date', 'time']


class MeetingAttendance(models.Model):
    STATUS_CHOICES = [
        ('invited', 'Invited'),
        ('attended', 'Attended'),
        ('absent', 'Absent'),
    ]
    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name='attendance_records')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='meeting_attendance')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='invited')
    checked_in_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ('meeting', 'user')

    def __str__(self):
        return f'{self.meeting_id} - {self.user} ({self.status})'
