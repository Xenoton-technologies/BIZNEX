from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.organizations.models import AuditLog, Organization, OrganizationMembership
from apps.organizations.utils import (
    accessible_organizations,
    get_authorized_organization,
    is_organization_manager,
)
from .models import LearningCredit, MemberAvailability, MemberProfile


class MemberForm(forms.ModelForm):
    class Meta:
        model = MemberProfile
        fields = ['user', 'organization', 'business_name', 'designation', 'industry', 'skills', 'status']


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
    })


@login_required
def member_create(request):
    organizations = accessible_organizations(request.user)
    managed_orgs = _managed_organizations(request.user)
    if not managed_orgs.exists() and not request.user.is_superuser:
        # Regular members can only create their own profile within an accessible non-visitor org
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
        member.save()
        if is_organization_manager(request.user, member.organization):
            OrganizationMembership.objects.get_or_create(
                organization=member.organization,
                user=member.user,
                defaults={'role': 'owner', 'is_active': True},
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

    form = MemberForm(request.POST or None, instance=member)
    form.fields['organization'].queryset = _managed_organizations(request.user) if is_manager else organizations.filter(pk=member.organization_id)
    if not is_manager:
        form.fields['user'].queryset = User.objects.filter(pk=member.user_id)
        form.fields['status'].disabled = True

    if request.method == 'POST' and form.is_valid():
        updated = form.save(commit=False)
        if not is_manager and updated.user_id != member.user_id:
            raise PermissionDenied
        updated.save()
        messages.success(request, 'Member updated.')
        return redirect('member_detail', pk=member.pk)
    return render(request, 'members/form.html', {'form': form, 'editing': True, 'member': member})


@login_required
def member_detail(request, pk):
    organizations = accessible_organizations(request.user)
    member = get_object_or_404(
        MemberProfile.objects.select_related('user', 'organization', 'industry'),
        pk=pk,
        organization__in=organizations,
    )
    can_edit = member.user_id == request.user.pk or is_organization_manager(request.user, member.organization)
    availabilities = MemberAvailability.objects.filter(member=member).order_by('-date', 'start_time')[:5]
    credits = LearningCredit.objects.filter(member=member, status='approved').order_by('-activity_date')[:5]
    return render(request, 'members/detail.html', {
        'member': member,
        'can_edit': can_edit,
        'availabilities': availabilities,
        'credits': credits,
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


class LearningCreditForm(forms.ModelForm):
    class Meta:
        model = LearningCredit
        fields = ['organization', 'member', 'title', 'credits', 'activity_date', 'notes']
        widgets = {
            'activity_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
        }

    def __init__(self, *args, user=None, organizations=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.request_user = user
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

    def clean(self):
        cleaned = super().clean()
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
        initial={'activity_date': timezone.localdate()},
        user=request.user,
        organizations=organizations,
    )
    if request.method == 'POST' and form.is_valid():
        credit = form.save(commit=False)
        get_authorized_organization(request.user, credit.organization_id)
        if is_organization_manager(request.user, credit.organization):
            credit.status = 'approved'
            credit.approved_by = request.user
        credit.save()
        AuditLog.objects.create(
            organization=credit.organization,
            actor=request.user,
            action='Learning credit logged',
            details=f'{credit.title} ({credit.credits})',
        )
        messages.success(request, 'Learning credit submitted.')
        return redirect('learning_credit_list')

    paginator = Paginator(credits_qs, 20)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'members/learning_credits.html', {
        'credits': page_obj,
        'page_obj': page_obj,
        'form': form,
        'managed_org_ids': managed_ids,
    })


@login_required
@require_POST
def learning_credit_review(request, pk, action):
    if action not in {'approve', 'reject'}:
        raise Http404
    organizations = accessible_organizations(request.user)
    credit = get_object_or_404(LearningCredit, pk=pk, organization__in=organizations)
    if not is_organization_manager(request.user, credit.organization):
        raise PermissionDenied
    credit.status = 'approved' if action == 'approve' else 'rejected'
    credit.approved_by = request.user
    credit.save(update_fields=['status', 'approved_by'])
    messages.success(request, f'Learning credit {credit.get_status_display().lower()}.')
    return redirect('learning_credit_list')
