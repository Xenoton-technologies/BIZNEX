from django.db import models

# Create your models here.
from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver


class UserProfile(models.Model):
    ROLE_CHOICES = [
        ('super_admin', 'Super Admin'),
        ('organization_admin', 'Organization Admin'),
        ('chapter_leader', 'Chapter / Group Leader'),
        ('business_owner', 'Business Owner'),
        ('employee', 'Employee'),
        ('customer', 'Customer'),
        ('business_partner', 'Business Partner'),
        ('visitor', 'Visitor'),
    ]
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=30, choices=ROLE_CHOICES, default='visitor')
    phone = models.CharField(max_length=30, blank=True)
    city = models.CharField(max_length=100, blank=True)
    website = models.URLField(blank=True)
    avatar = models.ImageField(upload_to='avatars/', blank=True, null=True)
    share_contact = models.BooleanField(default=True)
    bio = models.TextField(blank=True)
    theme_mode = models.CharField(
        max_length=10,
        choices=[('light', 'Light'), ('dark', 'Dark'), ('system', 'System')],
        default='light',
    )
    accent = models.CharField(
        max_length=20,
        choices=[
            ('ocean', 'Ocean Blue'),
            ('indigo', 'Soft Indigo'),
            ('sky', 'Sky Blue'),
            ('lavender', 'Lavender'),
            ('teal', 'Teal'),
            ('rose', 'Rose'),
        ],
        default='ocean',
    )
    language = models.CharField(
        max_length=10,
        choices=[('en', 'English'), ('ta', 'Tamil')],
        default='en',
    )
    notify_in_app = models.BooleanField(default=True)
    notify_email = models.BooleanField(default=True)
    notify_push = models.BooleanField(default=False)
    onboarding_dismissed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username}"


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.create(user=instance)
