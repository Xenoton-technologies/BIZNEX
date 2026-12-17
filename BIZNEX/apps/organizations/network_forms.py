from django import forms
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from apps.members.models import MemberProfile

from .models import (
    ChapterDocument,
    ChapterGoal,
    ChapterMessage,
    ChapterNews,
    GalleryPhoto,
    MemberTestimonial,
    NetworkGroup,
    Organization,
)


class NetworkGroupForm(forms.ModelForm):
    MAX_UPLOAD_SIZE = 5 * 1024 * 1024
    ALLOWED_FORMATS = {'JPEG', 'PNG', 'WEBP'}

    class Meta:
        model = NetworkGroup
        fields = ['organization', 'name', 'group_type', 'description', 'image', 'members']
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
            'members': forms.SelectMultiple(attrs={'size': 5}),
        }

    def __init__(self, *args, organizations, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['organization'].queryset = organizations
        self.fields['members'].queryset = User.objects.filter(
            organization_memberships__organization__in=organizations,
            organization_memberships__is_active=True,
        ).distinct().order_by('first_name', 'last_name', 'username')

    def clean(self):
        cleaned_data = super().clean()
        organization = cleaned_data.get('organization')
        name = (cleaned_data.get('name') or '').strip()
        members = cleaned_data.get('members')
        if organization and name:
            dup = NetworkGroup.objects.filter(organization=organization, name__iexact=name)
            if self.instance and self.instance.pk:
                dup = dup.exclude(pk=self.instance.pk)
            if dup.exists():
                self.add_error('name', 'A group with this name already exists in this chapter.')
        if organization and members is not None:
            valid_user_ids = set(organization.memberships.filter(
                is_active=True,
                user_id__in=members.values_list('pk', flat=True),
            ).values_list('user_id', flat=True))
            invalid_user_ids = set(members.values_list('pk', flat=True)) - valid_user_ids
            if invalid_user_ids:
                self.add_error('members', 'Choose members who belong to this chapter.')
        return cleaned_data

    def clean_image(self):
        image = self.cleaned_data.get('image')
        if not image:
            return image
        if image.size > self.MAX_UPLOAD_SIZE:
            raise ValidationError('Group images must be 5 MB or smaller.')
        uploaded_image = getattr(image, 'image', None)
        image_format = getattr(uploaded_image, 'format', None)
        if image_format not in self.ALLOWED_FORMATS:
            raise ValidationError('Upload a JPEG, PNG, or WebP group image.')
        width, height = getattr(uploaded_image, 'size', (0, 0))
        if width > 8000 or height > 8000:
            raise ValidationError('Image dimensions must not exceed 8000 × 8000 pixels.')
        return image


class ConnectionRequestForm(forms.Form):
    member = forms.ModelChoiceField(queryset=MemberProfile.objects.none(), label='Connect with')

    def __init__(self, *args, organizations, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['member'].queryset = MemberProfile.objects.filter(
            organization__in=organizations,
            status='active',
        ).select_related('user', 'organization').order_by('user__first_name', 'user__last_name', 'user__username')
        self.fields['member'].label_from_instance = lambda member: (
            f'{member.user.get_full_name() or member.user.username} · {member.organization.name}'
        )


class MemberTestimonialForm(forms.ModelForm):
    class Meta:
        model = MemberTestimonial
        fields = ['member', 'content', 'consent_given', 'is_public']
        widgets = {'content': forms.Textarea(attrs={'rows': 4, 'maxlength': 1200})}

    def __init__(self, *args, organizations, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['consent_given'].required = False
        self.fields['is_public'].required = False
        self.fields['member'].queryset = MemberProfile.objects.filter(
            organization__in=organizations,
            status='active',
        ).select_related('user', 'organization').order_by('user__first_name', 'user__last_name', 'user__username')
        self.fields['member'].label_from_instance = lambda member: (
            f'{member.user.get_full_name() or member.user.username} · {member.organization.name}'
        )

    def clean(self):
        cleaned_data = super().clean()
        member = cleaned_data.get('member')
        author = self.initial.get('author')
        if member and author and member.user_id == author.pk:
            self.add_error('member', 'You cannot write a testimonial for yourself.')
        return cleaned_data


class GalleryPhotoForm(forms.ModelForm):
    MAX_UPLOAD_SIZE = 5 * 1024 * 1024
    ALLOWED_FORMATS = {'JPEG', 'PNG', 'WEBP'}

    class Meta:
        model = GalleryPhoto
        fields = ['organization', 'image', 'caption']
        widgets = {'caption': forms.TextInput(attrs={'maxlength': 180})}

    def __init__(self, *args, organizations, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['organization'].queryset = organizations

    def clean_image(self):
        image = self.cleaned_data['image']
        if image.size > self.MAX_UPLOAD_SIZE:
            raise ValidationError('Images must be 5 MB or smaller.')
        uploaded_image = getattr(image, 'image', None)
        image_format = getattr(uploaded_image, 'format', None)
        if image_format not in self.ALLOWED_FORMATS:
            raise ValidationError('Upload a JPEG, PNG, or WebP image.')
        width, height = getattr(uploaded_image, 'size', (0, 0))
        if width > 8000 or height > 8000:
            raise ValidationError('Image dimensions must not exceed 8000 × 8000 pixels.')
        return image


class ChapterGoalForm(forms.ModelForm):
    class Meta:
        model = ChapterGoal
        fields = ['organization', 'title', 'description', 'metric', 'target_value', 'current_value', 'start_date', 'end_date', 'status']
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
            'start_date': forms.DateInput(attrs={'type': 'date'}),
            'end_date': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, organizations, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['organization'].queryset = organizations

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get('start_date')
        end_date = cleaned_data.get('end_date')
        if start_date and end_date and end_date < start_date:
            self.add_error('end_date', 'End date must be on or after the start date.')
        current_value = cleaned_data.get('current_value')
        target_value = cleaned_data.get('target_value')
        if current_value is not None and target_value is not None and current_value > target_value:
            self.add_error('current_value', 'Current progress cannot exceed the target.')
        return cleaned_data


class ChapterGoalProgressForm(forms.ModelForm):
    class Meta:
        model = ChapterGoal
        fields = ['current_value', 'status']

    def clean_current_value(self):
        value = self.cleaned_data['current_value']
        if value > self.instance.target_value:
            raise ValidationError('Current progress cannot exceed the goal target.')
        return value


class ChapterNewsForm(forms.ModelForm):
    class Meta:
        model = ChapterNews
        fields = ['organization', 'title', 'body', 'is_published']
        widgets = {'body': forms.Textarea(attrs={'rows': 7, 'maxlength': 5000})}

    def __init__(self, *args, organizations, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['organization'].queryset = organizations


class ChapterEmailForm(forms.Form):
    organization = forms.ModelChoiceField(queryset=Organization.objects.none(), label='Chapter')
    subject = forms.CharField(max_length=200)
    body = forms.CharField(max_length=10000, widget=forms.Textarea(attrs={'rows': 8}))
    confirm_send = forms.BooleanField(required=True, label='Send this email to all active members with an email address')

    def __init__(self, *args, organizations, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['organization'].queryset = organizations


class ChapterDocumentForm(forms.ModelForm):
    MAX_UPLOAD_SIZE = 15 * 1024 * 1024
    ALLOWED_EXTENSIONS = {'.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.txt', '.csv'}

    class Meta:
        model = ChapterDocument
        fields = ['organization', 'title', 'description', 'file']
        widgets = {'description': forms.Textarea(attrs={'rows': 2, 'maxlength': 500})}

    def __init__(self, *args, organizations, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['organization'].queryset = organizations

    def clean_file(self):
        uploaded_file = self.cleaned_data['file']
        suffix = uploaded_file.name.rsplit('.', 1)[-1].lower() if '.' in uploaded_file.name else ''
        extension = f'.{suffix}'
        if extension not in self.ALLOWED_EXTENSIONS:
            raise ValidationError('Use a PDF, Office, text, or CSV document.')
        if uploaded_file.size > self.MAX_UPLOAD_SIZE:
            raise ValidationError('Documents must be 15 MB or smaller.')
        return uploaded_file


class ChapterMessageForm(forms.ModelForm):
    class Meta:
        model = ChapterMessage
        fields = ['organization', 'recipient', 'subject', 'body']
        widgets = {'body': forms.Textarea(attrs={'rows': 6, 'maxlength': 5000})}

    def __init__(self, *args, organizations, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields['organization'].queryset = organizations
        self.fields['recipient'].queryset = User.objects.filter(
            organization_memberships__organization__in=organizations,
            organization_memberships__is_active=True,
        ).exclude(pk=user.pk).distinct().order_by('first_name', 'last_name', 'username')

    def clean(self):
        cleaned_data = super().clean()
        organization = cleaned_data.get('organization')
        recipient = cleaned_data.get('recipient')
        if organization and recipient and not organization.memberships.filter(
            user=recipient,
            is_active=True,
        ).exists():
            self.add_error('recipient', 'Choose an active member of this chapter.')
        return cleaned_data
