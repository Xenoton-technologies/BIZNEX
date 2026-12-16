from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import models, transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.notifications.models import Notification
from apps.organizations.models import AuditLog, OrganizationMembership
from apps.organizations.utils import (
    accessible_organizations,
    get_authorized_organization,
    is_organization_manager,
)
from .models import ClosedBusinessRecord, Referral, ReferralStatusHistory


class ReferralForm(forms.ModelForm):
    class Meta:
        model = Referral
        fields = ['organization', 'recipient', 'assigned_member', 'title', 'description', 'contact_person', 'contact_details', 'priority']

    def __init__(self, *args, user=None, organizations=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.request_user = user
        if organizations is not None:
            self.fields['organization'].queryset = organizations
            member_users = User.objects.filter(
                organization_memberships__organization__in=organizations,
                organization_memberships__is_active=True,
            ).distinct().order_by('first_name', 'last_name', 'username')
            self.fields['recipient'].queryset = member_users
            self.fields['assigned_member'].queryset = member_users

    def clean(self):
        cleaned = super().clean()
        organization = cleaned.get('organization')
        recipient = cleaned.get('recipient')
        assigned_member = cleaned.get('assigned_member')
        if self.request_user and recipient and recipient == self.request_user:
            self.add_error('recipient', 'Choose another member to receive this referral.')
        if organization and recipient:
            if not OrganizationMembership.objects.filter(
                organization=organization, user=recipient, is_active=True,
            ).exists():
                self.add_error('recipient', 'Recipient must be an active member of the selected organization.')
        if organization and assigned_member:
            if not OrganizationMembership.objects.filter(
                organization=organization, user=assigned_member, is_active=True,
            ).exists():
                self.add_error('assigned_member', 'Assigned member must belong to the selected organization.')
        return cleaned


@login_required
def referral_list(request):
    organizations = accessible_organizations(request.user)
    referrals = (
        Referral.objects.filter(organization__in=organizations)
        .filter(
            models.Q(sender=request.user)
            | models.Q(recipient=request.user)
            | models.Q(assigned_member=request.user)
        )
        .select_related('sender', 'recipient', 'organization')
        .distinct()
    )
    status = request.GET.get('status')
    if status:
        referrals = referrals.filter(status=status)
    paginator = Paginator(referrals, 20)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'referrals/list.html', {
        'referrals': page_obj,
        'page_obj': page_obj,
        'statuses': Referral.STATUS_CHOICES,
    })


@login_required
def referral_create(request):
    organizations = accessible_organizations(request.user)
    initial = {}
    if request.method == 'GET':
        if request.GET.get('recipient'):
            initial['recipient'] = request.GET.get('recipient')
        if request.GET.get('organization'):
            initial['organization'] = request.GET.get('organization')
    form = ReferralForm(request.POST or None, initial=initial, user=request.user, organizations=organizations)
    if request.method == 'POST' and form.is_valid():
        referral = form.save(commit=False)
        get_authorized_organization(request.user, referral.organization_id)
        referral.sender = request.user
        referral.save()
        ReferralStatusHistory.objects.create(referral=referral, status='new', changed_by=request.user)
        Notification.objects.create(
            user=referral.recipient,
            title='New referral received',
            message=referral.title,
            link=f'/referrals/{referral.pk}/',
        )
        messages.success(request, 'Referral created.')
        return redirect('referral_detail', pk=referral.pk)
    return render(request, 'referrals/form.html', {'form': form})


@login_required
def referral_detail(request, pk):
    organizations = accessible_organizations(request.user)
    referral = get_object_or_404(
        Referral.objects.select_related('sender', 'recipient', 'assigned_member', 'organization'),
        pk=pk,
        organization__in=organizations,
    )
    is_participant = request.user.pk in (referral.sender_id, referral.recipient_id, referral.assigned_member_id)
    is_manager = is_organization_manager(request.user, referral.organization)
    if not is_participant and not is_manager:
        raise PermissionDenied

    if request.method == 'POST':
        status = request.POST.get('status')
        valid = dict(Referral.STATUS_CHOICES).keys()
        if status in valid and (is_participant or is_manager):
            referral.status = status
            referral.notes = request.POST.get('notes', referral.notes)
            referral.save()
            ReferralStatusHistory.objects.create(
                referral=referral, status=status, changed_by=request.user, note=referral.notes,
            )
            notify_user = referral.recipient if request.user == referral.sender else referral.sender
            if notify_user and notify_user != request.user:
                Notification.objects.create(
                    user=notify_user,
                    title='Referral status updated',
                    message=f"{referral.title}: {status}",
                    link=f'/referrals/{referral.pk}/',
                )
            messages.success(request, 'Referral updated.')
            return redirect('referral_detail', pk=referral.pk)
    return render(request, 'referrals/detail.html', {
        'referral': referral,
        'can_update': is_participant or is_manager,
        'closed_records': referral.closed_business_records.select_related('recorded_by', 'beneficiary'),
    })


class ClosedBusinessForm(forms.ModelForm):
    class Meta:
        model = ClosedBusinessRecord
        fields = ['organization', 'referral', 'beneficiary', 'amount', 'currency', 'closed_date', 'notes']
        widgets = {
            'closed_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
        }

    def __init__(self, *args, user=None, organizations=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.request_user = user
        if organizations is not None:
            self.fields['organization'].queryset = organizations
            self.fields['beneficiary'].queryset = User.objects.filter(
                organization_memberships__organization__in=organizations,
                organization_memberships__is_active=True,
            ).distinct().order_by('first_name', 'last_name', 'username')
            self.fields['referral'].queryset = Referral.objects.filter(
                organization__in=organizations,
            ).filter(
                models.Q(sender=user) | models.Q(recipient=user) | models.Q(assigned_member=user)
            ).distinct() if user else Referral.objects.none()

    def clean_amount(self):
        amount = self.cleaned_data.get('amount')
        if amount is not None and amount <= 0:
            raise forms.ValidationError('Closed business amount must be greater than zero.')
        return amount

    def clean(self):
        cleaned = super().clean()
        organization = cleaned.get('organization')
        beneficiary = cleaned.get('beneficiary')
        referral = cleaned.get('referral')
        if organization and beneficiary and not OrganizationMembership.objects.filter(
            organization=organization, user=beneficiary, is_active=True,
        ).exists():
            self.add_error('beneficiary', 'Beneficiary must be an active member of this organization.')
        if organization and referral and referral.organization_id != organization.pk:
            self.add_error('referral', 'Selected referral must belong to the same organization.')
        return cleaned


@login_required
def closed_business_list(request):
    organizations = accessible_organizations(request.user)
    records = ClosedBusinessRecord.objects.filter(organization__in=organizations).select_related(
        'organization', 'referral', 'recorded_by', 'beneficiary', 'approved_by',
    )
    if not request.user.is_superuser:
        managed_org_ids = list(
            OrganizationMembership.objects.filter(
                user=request.user, organization__in=organizations, is_active=True, role__in=('admin', 'leader'),
            ).values_list('organization_id', flat=True)
        )
        records = records.filter(
            models.Q(recorded_by=request.user) | models.Q(beneficiary=request.user) | models.Q(organization_id__in=managed_org_ids)
        ).distinct()

    initial = {'closed_date': timezone.localdate()}
    if request.method == 'GET' and request.GET.get('referral'):
        ref = Referral.objects.filter(pk=request.GET.get('referral'), organization__in=organizations).first()
        if ref:
            initial.update({
                'referral': ref.pk,
                'organization': ref.organization_id,
                'beneficiary': ref.sender_id,
                'currency': ref.organization.currency_code or 'INR',
            })
    form = ClosedBusinessForm(request.POST or None, initial=initial, user=request.user, organizations=organizations)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            record = form.save(commit=False)
            get_authorized_organization(request.user, record.organization_id)
            record.recorded_by = request.user
            if is_organization_manager(request.user, record.organization):
                record.status = 'approved'
                record.approved_by = request.user
            record.save()
            AuditLog.objects.create(
                organization=record.organization,
                actor=request.user,
                action='Closed business recorded',
                details=f'{record.currency} {record.amount} for {record.beneficiary}',
            )
            if record.beneficiary_id != request.user.pk:
                Notification.objects.create(
                    user=record.beneficiary,
                    title='Closed Business Recorded (TYFCB)',
                    message=f'{record.currency} {record.amount} recorded by {request.user.get_full_name() or request.user.username}',
                    link='/referrals/closed-business/',
                )
        messages.success(request, 'Closed business record saved.')
        return redirect('closed_business_list')

    paginator = Paginator(records, 20)
    page_obj = paginator.get_page(request.GET.get('page'))
    managed_ids = set(
        organizations.values_list('pk', flat=True)
        if request.user.is_superuser
        else OrganizationMembership.objects.filter(
            user=request.user, organization__in=organizations, is_active=True, role__in=('admin', 'leader'),
        ).values_list('organization_id', flat=True)
    )
    return render(request, 'referrals/closed_business.html', {
        'records': page_obj,
        'page_obj': page_obj,
        'form': form,
        'managed_org_ids': managed_ids,
    })


@login_required
@require_POST
def closed_business_review(request, pk, action):
    if action not in {'approve', 'reject'}:
        raise Http404
    organizations = accessible_organizations(request.user)
    record = get_object_or_404(ClosedBusinessRecord, pk=pk, organization__in=organizations)
    if not is_organization_manager(request.user, record.organization):
        raise PermissionDenied
    record.status = 'approved' if action == 'approve' else 'rejected'
    record.approved_by = request.user
    record.save(update_fields=['status', 'approved_by'])
    AuditLog.objects.create(
        organization=record.organization,
        actor=request.user,
        action=f'Closed business {record.status}',
        details=f'{record.currency} {record.amount}',
    )
    messages.success(request, f'Closed business marked as {record.get_status_display()}.')
    return redirect('closed_business_list')
