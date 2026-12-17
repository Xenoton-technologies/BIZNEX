from decimal import Decimal
import os

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.core.validators import URLValidator
from django.db.models import Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.notifications.models import Notification
from apps.organizations.models import Organization, OrganizationMembership
from apps.organizations.utils import (
    accessible_organizations,
    get_authorized_organization,
    get_chapter_settings,
    is_organization_manager,
    record_audit_log,
)
from .models import LearningCredit, MemberAvailability, MemberProfile

ALLOWED_EVIDENCE_EXTS = {'.pdf', '.png', '.jpg', '.jpeg', '.webp', '.txt'}


class MemberForm(forms.ModelForm):
    class Meta:
        model = MemberProfile
        fields = [
            'user', 'organization', 'business_name', 'designation', 'industry',
            'skills', 'bio_description', 'ideal_customer_profile', 'services',
            'service_areas', 'approved_links', 'leadership_role_title',
            'is_public_showcase', 'show_contact_in_showcase', 'status',
        ]
        widgets = {
            'bio_description': forms.Textarea(attrs={'rows': 3}),
            'ideal_customer_profile': forms.Textarea(attrs={'rows': 3}),
            'services': forms.Textarea(attrs={'rows': 3}),
            'approved_links': forms.Textarea(attrs={'rows': 2, 'placeholder': 'https://example.com (one URL per line)'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in ('is_public_showcase', 'show_contact_in_showcase'):
            self.fields[field].required = False

    def clean_approved_links(self):
        raw = (self.cleaned_data.get('approved_links') or '').strip()
        if not raw:
            return ''
        validator = URLValidator(schemes=['http', 'https'])
        cleaned_urls = []
        for token in raw.replace(',', '\n').splitlines():
            url = token.strip()
            if not url:
                continue
            try:
                validator(url)
            except ValidationError:
                raise forms.ValidationError(f'Enter a valid http(s) URL: {url}')
            cleaned_urls.append(url)
        return '\n'.join(cleaned_urls)


def _managed_organizations(user):
    if user.is_superuser:
        return Organization.objects.filter(is_active=True)
    return Organization.objects.filter(
        memberships__user=user,
        memberships__is_active=True,
        memberships__role__in=('admin', 'leader'),
        is_active=True,
    ).distinct()


@login_required
def member_list(request):
    organizations = accessible_organizations(request.user)
    members = (
        MemberProfile.objects.filter(organization__in=organizations)
        .select_related('user', 'organization', 'industry')
        .order_by('user__first_name', 'user__last_name', 'user__username')
    )
    query = request.GET.get('q', '').strip()
    org_id = request.GET.get('organization', '').strip()
    if query:
        members = members.filter(
            Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
            | Q(user__username__icontains=query)
            | Q(business_name__icontains=query)
            | Q(skills__icontains=query)
            | Q(services__icontains=query)
            | Q(ideal_customer_profile__icontains=query)
            | Q(service_areas__icontains=query)
        ).distinct()
    if org_id:
        try:
            org = get_authorized_organization(request.user, org_id)
            members = members.filter(organization=org)
        except PermissionDenied:
            members = members.none()
    paginator = Paginator(members, 20)
    page_obj = paginator.get_page(request.GET.get('page'))
    can_manage_any = request.user.is_superuser or _managed_organizations(request.user).exists()
    return render(request, 'members/list.html', {
        'members': page_obj,
        'page_obj': page_obj,
        'organizations': organizations,
        'can_manage_any': can_manage_any,
        'query': query,
    })


@login_required
def member_create(request):
    organizations = accessible_organizations(request.user)
    managed_orgs = _managed_organizations(request.user)
    if not managed_orgs.exists() and not request.user.is_superuser:
        form_orgs = organizations
        allow_user_selection = False
    else:
        form_orgs = managed_orgs
        allow_user_selection = True

    form = MemberForm(request.POST or None)
    form.fields['organization'].queryset = form_orgs
    if not allow_user_selection:
        form.fields['user'].queryset = User.objects.filter(pk=request.user.pk)
        form.initial['user'] = request.user.pk

    if request.method == 'POST' and form.is_valid():
        member = form.save(commit=False)
        get_authorized_organization(request.user, member.organization_id)
        if not is_organization_manager(request.user, member.organization) and member.user_id != request.user.pk:
            raise PermissionDenied
        if 'is_public_showcase' not in request.POST and not any(k in request.POST for k in ('ideal_customer_profile', 'services')):
            # Preserve schema defaults when quick legacy forms omit extended checkboxes
            member.is_public_showcase = True
            member.show_contact_in_showcase = True
        member.save()
        if is_organization_manager(request.user, member.organization):
            OrganizationMembership.objects.get_or_create(
                organization=member.organization,
                user=member.user,
                defaults={'role': 'owner', 'is_active': True},
            )
        record_audit_log(
            member.organization, request.user, 'Member profile created',
            details=member.business_name or member.user.username,
            model_name='MemberProfile', object_id=member.pk,
        )
        messages.success(request, 'Member added.')
        return redirect('member_detail', pk=member.pk)
    return render(request, 'members/form.html', {'form': form})


@login_required
def member_edit(request, pk):
    organizations = accessible_organizations(request.user)
    member = get_object_or_404(MemberProfile, pk=pk, organization__in=organizations)
    is_manager = is_organization_manager(request.user, member.organization)
    if not is_manager and member.user_id != request.user.pk:
        raise PermissionDenied

    prev_snapshot = {'business_name': member.business_name, 'status': member.status, 'service_areas': member.service_areas}
    form = MemberForm(request.POST or None, instance=member)
    form.fields['organization'].queryset = _managed_organizations(request.user) if is_manager else organizations.filter(pk=member.organization_id)
    if not is_manager:
        form.fields['user'].queryset = User.objects.filter(pk=member.user_id)
        form.fields['status'].disabled = True

    if request.method == 'POST' and form.is_valid():
        updated = form.save(commit=False)
        if not is_manager and updated.user_id != member.user_id:
            raise PermissionDenied
        if 'is_public_showcase' not in request.POST and 'ideal_customer_profile' not in request.POST:
            updated.is_public_showcase = member.is_public_showcase
            updated.show_contact_in_showcase = member.show_contact_in_showcase
        updated.version = (member.version or 1) + 1
        updated.save()
        record_audit_log(
            updated.organization, request.user, 'Member profile updated',
            details=updated.business_name or updated.user.username,
            model_name='MemberProfile', object_id=updated.pk,
            previous_value=prev_snapshot,
            new_value={'business_name': updated.business_name, 'status': updated.status, 'service_areas': updated.service_areas},
        )
        messages.success(request, 'Member updated.')
        return redirect('member_detail', pk=member.pk)
    return render(request, 'members/form.html', {'form': form, 'editing': True, 'member': member})


@login_required
@require_POST
def member_delete(request, pk):
    organizations = accessible_organizations(request.user)
    member = get_object_or_404(MemberProfile, pk=pk, organization__in=organizations)
    if not is_organization_manager(request.user, member.organization):
        raise PermissionDenied
    member.status = 'inactive'
    member.version = (member.version or 1) + 1
    member.save(update_fields=['status', 'version', 'updated_at'])
    record_audit_log(
        member.organization, request.user, 'Member profile deactivated',
        details=member.business_name or member.user.username,
        model_name='MemberProfile', object_id=member.pk,
    )
    messages.success(request, 'Member marked inactive.')
    return redirect('member_list')


@login_required
def member_detail(request, pk):
    organizations = accessible_organizations(request.user)
    member = get_object_or_404(
        MemberProfile.objects.select_related('user', 'user__profile', 'organization', 'industry'),
        pk=pk,
        organization__in=organizations,
    )
    can_edit = member.user_id == request.user.pk or is_organization_manager(request.user, member.organization)
    availabilities = MemberAvailability.objects.filter(member=member).order_by('-date', 'start_time')[:5]
    credits = LearningCredit.objects.filter(member=member, status='approved').order_by('-activity_date')[:5]
    links = [u.strip() for u in (member.approved_links or '').splitlines() if u.strip()]
    profile_obj = getattr(member.user, 'profile', None)
    show_contact = bool(profile_obj and profile_obj.share_contact and member.show_contact_in_showcase) or can_edit
    return render(request, 'members/detail.html', {
        'member': member,
        'can_edit': can_edit,
        'is_manager': is_organization_manager(request.user, member.organization),
        'availabilities': availabilities,
        'credits': credits,
        'approved_links': links,
        'show_contact': show_contact,
    })


@login_required
def member_showcase(request, pk):
    """F10 Shareable Member Business Showcase card respecting visibility & contact consent."""
    organizations = accessible_organizations(request.user)
    member = get_object_or_404(
        MemberProfile.objects.select_related('user', 'user__profile', 'organization', 'industry'),
        pk=pk,
        organization__in=organizations,
    )
    is_owner_or_mgr = member.user_id == request.user.pk or is_organization_manager(request.user, member.organization)
    if not member.is_public_showcase and not is_owner_or_mgr:
        raise PermissionDenied
    profile_obj = getattr(member.user, 'profile', None)
    show_contact = bool(profile_obj and profile_obj.share_contact and member.show_contact_in_showcase) or is_owner_or_mgr
    links = [u.strip() for u in (member.approved_links or '').splitlines() if u.strip()]
    return render(request, 'members/showcase.html', {
        'member': member,
        'show_contact': show_contact,
        'approved_links': links,
        'can_edit': is_owner_or_mgr,
    })


class MemberAvailabilityForm(forms.ModelForm):
    class Meta:
        model = MemberAvailability
        fields = ['member', 'date', 'start_time', 'end_time', 'status', 'timezone', 'notes']
        widgets = {
            'date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'start_time': forms.TimeInput(format='%H:%M', attrs={'type': 'time'}),
            'end_time': forms.TimeInput(format='%H:%M', attrs={'type': 'time'}),
        }

    def __init__(self, *args, user=None, organizations=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user and organizations is not None:
            self.fields['member'].queryset = MemberProfile.objects.filter(
                user=user, organization__in=organizations,
            ).select_related('organization')

    def clean(self):
        cleaned = super().clean()
        start_time = cleaned.get('start_time')
        end_time = cleaned.get('end_time')
        if start_time and end_time and end_time <= start_time:
            self.add_error('end_time', 'End time must be after start time.')
        return cleaned


@login_required
def member_availability(request):
    organizations = accessible_organizations(request.user)
    own_profiles = MemberProfile.objects.filter(user=request.user, organization__in=organizations).select_related('organization')
    slots = MemberAvailability.objects.filter(member__in=own_profiles).select_related('member__organization').order_by('-date', 'start_time')
    form = MemberAvailabilityForm(
        request.POST or None,
        initial={'date': timezone.localdate()},
        user=request.user,
        organizations=organizations,
    )
    if request.method == 'POST' and form.is_valid():
        slot = form.save()
        messages.success(request, 'Availability slot saved.')
        return redirect('member_availability')
    return render(request, 'members/availability.html', {
        'form': form,
        'slots': slots[:20],
        'has_profile': own_profiles.exists(),
    })


@login_required
def availability_edit(request, pk):
    organizations = accessible_organizations(request.user)
    slot = get_object_or_404(MemberAvailability, pk=pk, member__user=request.user, member__organization__in=organizations)
    form = MemberAvailabilityForm(
        request.POST or None,
        instance=slot,
        user=request.user,
        organizations=organizations,
    )
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Availability slot updated.')
        return redirect('member_availability')
    return render(request, 'members/availability.html', {
        'form': form,
        'editing_slot': slot,
        'slots': MemberAvailability.objects.filter(member__user=request.user, member__organization__in=organizations).order_by('-date', 'start_time')[:20],
        'has_profile': True,
    })


@login_required
@require_POST
def availability_delete(request, pk):
    organizations = accessible_organizations(request.user)
    slot = get_object_or_404(MemberAvailability, pk=pk, member__user=request.user, member__organization__in=organizations)
    slot.delete()
    messages.success(request, 'Availability slot removed.')
    return redirect('member_availability')


class LearningCreditForm(forms.ModelForm):
    class Meta:
        model = LearningCredit
        fields = ['organization', 'member', 'activity_type', 'title', 'credits', 'activity_date', 'evidence_file', 'notes']
        widgets = {
            'activity_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
        }

    def __init__(self, *args, user=None, organizations=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.request_user = user
        self.fields['activity_type'].required = False
        self.fields['evidence_file'].required = False
        if organizations is not None:
            self.fields['organization'].queryset = organizations
            if user and (user.is_superuser or _managed_organizations(user).exists()):
                self.fields['member'].queryset = MemberProfile.objects.filter(
                    organization__in=organizations,
                ).select_related('user', 'organization')
            elif user:
                self.fields['member'].queryset = MemberProfile.objects.filter(
                    user=user, organization__in=organizations,
                ).select_related('user', 'organization')

    def clean_credits(self):
        val = self.cleaned_data.get('credits')
        if val is not None and val <= 0:
            raise forms.ValidationError('Credits must be greater than zero.')
        return val

    def clean_evidence_file(self):
        f = self.cleaned_data.get('evidence_file')
        if not f:
            return f
        ext = os.path.splitext(f.name or '')[1].lower()
        if ext not in ALLOWED_EVIDENCE_EXTS:
            raise forms.ValidationError('Supported evidence formats: PDF, PNG, JPG, WebP, or TXT.')
        if f.size > 5 * 1024 * 1024:
            raise forms.ValidationError('Evidence file must be 5 MB or smaller.')
        return f

    def clean(self):
        cleaned = super().clean()
        cleaned['activity_type'] = cleaned.get('activity_type') or 'workshop'
        organization = cleaned.get('organization')
        member = cleaned.get('member')
        if organization and member and member.organization_id != organization.pk:
            self.add_error('member', 'Member profile must belong to the selected organization.')
        if self.request_user and member and member.user_id != self.request_user.pk:
            if not is_organization_manager(self.request_user, member.organization):
                raise PermissionDenied
        return cleaned


@login_required
def learning_credit_list(request):
    organizations = accessible_organizations(request.user)
    managed_ids = set(
        organizations.values_list('pk', flat=True)
        if request.user.is_superuser
        else _managed_organizations(request.user).values_list('pk', flat=True)
    )
    credits_qs = LearningCredit.objects.filter(organization__in=organizations).select_related(
        'organization', 'member__user', 'approved_by',
    )
    if not request.user.is_superuser:
        credits_qs = credits_qs.filter(
            Q(member__user=request.user) | Q(organization_id__in=managed_ids)
        ).distinct()

    form = LearningCreditForm(
        request.POST or None,
        request.FILES or None,
        initial={'activity_date': timezone.localdate()},
        user=request.user,
        organizations=organizations,
    )
    if request.method == 'POST' and form.is_valid():
        credit = form.save(commit=False)
        org = get_authorized_organization(request.user, credit.organization_id)
        cfg = get_chapter_settings(org)
        multiplier = cfg.ceu_credit_multiplier if cfg and cfg.ceu_credit_multiplier else Decimal('1.00')
        credit.credits = (credit.credits * multiplier).quantize(Decimal('0.01'))
        if is_organization_manager(request.user, credit.organization) or (cfg and not cfg.require_ceu_approval):
            credit.status = 'approved'
            credit.approved_by = request.user
        credit.save()
        record_audit_log(
            credit.organization, request.user, 'Learning credit logged',
            details=f'{credit.title} ({credit.credits})',
            model_name='LearningCredit', object_id=credit.pk,
            new_value={'credits': str(credit.credits), 'status': credit.status, 'activity_type': credit.activity_type},
        )
        messages.success(request, 'Learning credit submitted.')
        return redirect('learning_credit_list')

    approved_credits_total = credits_qs.filter(status='approved').aggregate(total=Sum('credits'))['total'] or Decimal('0.00')
    pending_credits_count = credits_qs.filter(status='pending').count()
    paginator = Paginator(credits_qs, 20)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'members/learning_credits.html', {
        'credits': page_obj,
        'page_obj': page_obj,
        'form': form,
        'managed_org_ids': managed_ids,
        'approved_credits_total': approved_credits_total,
        'pending_credits_count': pending_credits_count,
    })


@login_required
@require_POST
def learning_credit_review(request, pk, action):
    if action not in {'approve', 'return', 'reject'}:
        raise Http404
    organizations = accessible_organizations(request.user)
    credit = get_object_or_404(LearningCredit, pk=pk, organization__in=organizations)
    if not is_organization_manager(request.user, credit.organization):
        raise PermissionDenied
    prev_status = credit.status
    reason = request.POST.get('reason', '').strip()[:255]
    credit.status = {'approve': 'approved', 'return': 'returned', 'reject': 'rejected'}[action]
    credit.approved_by = request.user
    credit.review_reason = reason
    credit.save(update_fields=['status', 'approved_by', 'review_reason'])
    if credit.member.user_id != request.user.pk:
        Notification.objects.create(
            user=credit.member.user,
            title=f'CEU Credit {credit.get_status_display()}',
            message=f'{credit.title}: {reason or credit.get_status_display()}',
            link='/members/learning-credits/',
        )
    record_audit_log(
        credit.organization, request.user, f'Learning credit {action}',
        details=credit.title, model_name='LearningCredit', object_id=credit.pk,
        previous_value={'status': prev_status}, new_value={'status': credit.status}, reason=reason,
    )
    messages.success(request, f'Learning credit {credit.get_status_display().lower()}.')
    return redirect('learning_credit_list')
