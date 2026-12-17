from django.db import models

# Create your models here.
from django.db import models
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator


class BusinessCategory(models.Model):
    name = models.CharField(max_length=100, unique=True)
    icon = models.CharField(max_length=50, default='bi-building')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Organization(models.Model):
    name = models.CharField(max_length=200)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    industry = models.ForeignKey(BusinessCategory, on_delete=models.SET_NULL, null=True, blank=True)
    address = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    website = models.URLField(blank=True)
    currency_code = models.CharField(max_length=10, blank=True, default='')
    logo = models.ImageField(upload_to='organizations/', blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_organizations')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class OrganizationMembership(models.Model):
    ROLE_CHOICES = [
        ('admin', 'Organization Admin'),
        ('leader', 'Chapter / Group Leader'),
        ('owner', 'Business Owner'),
        ('employee', 'Employee'),
        ('customer', 'Customer'),
        ('partner', 'Business Partner'),
        ('visitor', 'Visitor'),
    ]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='memberships')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='organization_memberships')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='visitor')
    is_active = models.BooleanField(default=True)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('organization', 'user')
        indexes = [models.Index(fields=['organization', 'is_active'])]

    def __str__(self):
        return f"{self.user} - {self.organization}"


class BusinessProfile(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='business_profiles')
    owner = models.ForeignKey(User, on_delete=models.PROTECT, related_name='business_profiles')
    name = models.CharField(max_length=200)
    category = models.ForeignKey(BusinessCategory, on_delete=models.SET_NULL, null=True)
    description = models.TextField(blank=True)
    location = models.CharField(max_length=200, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    website = models.URLField(blank=True)
    is_public = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class AuditLog(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='audit_logs', null=True, blank=True)
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=200)
    details = models.TextField(blank=True)
    model_name = models.CharField(max_length=80, blank=True, default='')
    object_id = models.CharField(max_length=64, blank=True, default='')
    previous_value = models.JSONField(default=dict, blank=True)
    new_value = models.JSONField(default=dict, blank=True)
    reason = models.CharField(max_length=255, blank=True, default='')
    source = models.CharField(max_length=20, blank=True, default='web')
    created_at = models.DateTimeField(auto_now_add=True)


class NetworkGroup(models.Model):
    GROUP_TYPE_CHOICES = [
        ('industry', 'Industry'),
        ('referrals', 'Referrals'),
        ('social', 'Social'),
        ('learning', 'Learning'),
        ('other', 'Other'),
    ]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='network_groups')
    name = models.CharField(max_length=120)
    group_type = models.CharField(max_length=20, choices=GROUP_TYPE_CHOICES, default='other')
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to='network-groups/%Y/%m/', blank=True)
    members = models.ManyToManyField(User, related_name='network_groups', blank=True)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_network_groups')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        constraints = [models.UniqueConstraint(fields=('organization', 'name'), name='unique_network_group_name')]

    def __str__(self):
        return f'{self.name} — {self.organization.name}'


class MemberConnection(models.Model):
    STATUS_CHOICES = [('pending', 'Pending'), ('accepted', 'Connected'), ('declined', 'Declined')]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='member_connections')
    requester = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sent_connection_requests')
    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='received_connection_requests')
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [models.UniqueConstraint(fields=('organization', 'requester', 'recipient'), name='unique_member_connection_request')]

    def __str__(self):
        return f'{self.requester} → {self.recipient} ({self.get_status_display()})'


class MemberTestimonial(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='testimonials')
    member = models.ForeignKey('members.MemberProfile', on_delete=models.CASCADE, related_name='testimonials')
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='written_testimonials')
    content = models.TextField(max_length=1200)
    consent_given = models.BooleanField(default=True)
    is_approved = models.BooleanField(default=True)
    is_public = models.BooleanField(default=True)
    approved_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_testimonials',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Testimonial for {self.member}'


class GalleryPhoto(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='gallery_photos')
    uploaded_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='gallery_photos')
    image = models.ImageField(upload_to='network-gallery/%Y/%m/')
    caption = models.CharField(max_length=180, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.caption or f'Gallery photo {self.pk}'


class ChapterGoal(models.Model):
    STATUS_CHOICES = [('active', 'Active'), ('completed', 'Completed'), ('paused', 'Paused')]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='chapter_goals')
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    metric = models.CharField(max_length=60, default='referrals')
    target_value = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    current_value = models.PositiveIntegerField(default=0)
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default='active')
    owner = models.ForeignKey(User, on_delete=models.PROTECT, related_name='owned_chapter_goals')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['end_date', 'title']
        indexes = [models.Index(fields=['organization', 'status', 'end_date'])]

    @property
    def progress_percent(self):
        if not self.target_value:
            return 0
        return min(100, round(self.current_value * 100 / self.target_value))

    def __str__(self):
        return f'{self.title} — {self.organization.name}'


class ChapterNews(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='chapter_news')
    title = models.CharField(max_length=180)
    body = models.TextField(max_length=5000)
    author = models.ForeignKey(User, on_delete=models.PROTECT, related_name='chapter_news_posts')
    is_published = models.BooleanField(default=True)
    published_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-published_at']
        indexes = [models.Index(fields=['organization', 'is_published', 'published_at'])]

    def __str__(self):
        return self.title


class ChapterEmailCampaign(models.Model):
    STATUS_CHOICES = [('draft', 'Draft'), ('sent', 'Sent'), ('failed', 'Failed')]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='email_campaigns')
    subject = models.CharField(max_length=200)
    body = models.TextField(max_length=10000)
    recipient_count = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default='draft')
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='chapter_email_campaigns')
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.subject} — {self.organization.name}'


class ChapterDocument(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='chapter_documents')
    title = models.CharField(max_length=180)
    description = models.CharField(max_length=500, blank=True)
    file = models.FileField(upload_to='chapter-documents/%Y/%m/')
    uploaded_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='chapter_documents')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title


class ChapterMessage(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='chapter_messages')
    sender = models.ForeignKey(User, on_delete=models.PROTECT, related_name='sent_chapter_messages')
    recipient = models.ForeignKey(User, on_delete=models.PROTECT, related_name='received_chapter_messages')
    subject = models.CharField(max_length=180)
    body = models.TextField(max_length=5000)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(blank=True, null=True)
    deleted_by_sender = models.BooleanField(default=False)
    deleted_by_recipient = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['recipient', 'read_at', 'created_at'])]

    def __str__(self):
        return self.subject


class GroupPost(models.Model):
    group = models.ForeignKey(NetworkGroup, on_delete=models.CASCADE, related_name='posts')
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='group_posts')
    body = models.TextField(max_length=3000)
    liked_by = models.ManyToManyField(User, related_name='liked_group_posts', blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.group.name}: {self.body[:40]}'


class GroupComment(models.Model):
    post = models.ForeignKey(GroupPost, on_delete=models.CASCADE, related_name='comments')
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='group_comments')
    body = models.TextField(max_length=1500)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'Comment by {self.author} on post {self.post_id}'


class ChapterSettings(models.Model):
    PALMS_PERIOD_CHOICES = [('weekly', 'Weekly'), ('monthly', 'Monthly')]
    DATE_FORMAT_CHOICES = [('%d/%m/%Y', 'DD/MM/YYYY'), ('%Y-%m-%d', 'YYYY-MM-DD'), ('%m/%d/%Y', 'MM/DD/YYYY')]

    organization = models.OneToOneField(Organization, on_delete=models.CASCADE, related_name='chapter_settings')
    region = models.CharField(max_length=60, default='IN-TN')
    currency_code = models.CharField(max_length=10, default='INR')
    date_format = models.CharField(max_length=20, choices=DATE_FORMAT_CHOICES, default='%d/%m/%Y')
    palms_period_type = models.CharField(max_length=20, choices=PALMS_PERIOD_CHOICES, default='monthly')
    ceu_credit_multiplier = models.DecimalField(max_digits=5, decimal_places=2, default=1)
    ageing_referral_days = models.PositiveIntegerField(default=14)
    allow_cross_chapter_referrals = models.BooleanField(default=True)
    require_tyfcb_approval = models.BooleanField(default=True)
    require_ceu_approval = models.BooleanField(default=True)
    require_testimonial_approval = models.BooleanField(default=False)
    hide_tyfcb_amounts_from_peers = models.BooleanField(default=False)
    notification_templates = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Settings — {self.organization.name}'


class PalmsReportLock(models.Model):
    STATUS_CHOICES = [('draft', 'Draft / Open'), ('finalized', 'Finalized')]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='palms_locks')
    period_key = models.CharField(max_length=20)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft')
    finalized_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='finalized_palms')
    finalized_at = models.DateTimeField(null=True, blank=True)
    correction_notes = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('organization', 'period_key')
        ordering = ['-period_key']

    def __str__(self):
        return f'{self.organization.name} PALMS {self.period_key} ({self.status})'


class IdempotencyRecord(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='idempotency_records')
    key = models.CharField(max_length=100)
    endpoint = models.CharField(max_length=150)
    status_code = models.PositiveIntegerField(default=201)
    response_payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'key', 'endpoint')
        indexes = [models.Index(fields=['user', 'endpoint', 'key'])]
