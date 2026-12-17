from datetime import timedelta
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

from apps.meetings.models import FollowUpTask
from apps.notifications.models import Notification
from apps.organizations.models import Organization, OrganizationMembership
from apps.organizations.utils import (
    accessible_organizations,
    get_authorized_organization,
    get_chapter_settings,
    is_organization_manager,
    record_audit_log,
)
from .models import ClosedBusinessRecord, Referral, ReferralFeedback, ReferralStatusHistory


class ReferralForm(forms.ModelForm):
    class Meta:
        model = Referral
        fields = [
            'organization', 'referral_scope', 'target_organization', 'recipient',
            'assigned_member', 'title', 'description', 'contact_person',
            'contact_details', 'priority', 'follow_up_date',
        ]
        widgets = {
            'follow_up_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
        }

    def __init__(self, *args, user=None, organizations=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.request_user = user
        self.fields['target_organization'].required = False
        self.fields['referral_scope'].required = False
        if organizations is not None:
            self.fields['organization'].queryset = organizations
            cross_orgs = Organization.objects.filter(is_active=True)
            self.fields['target_organization'].queryset = cross_orgs
            member_users = User.objects.filter(
                organization_memberships__is_active=True,
                organization_memberships__organization__is_active=True,
            ).filter(
                models.Q(organization_memberships__organization__in=organizations)
                | models.Q(organization_memberships__organization__chapter_settings__allow_cross_chapter_referrals=True)
            ).distinct().order_by('first_name', 'last_name', 'username')
            self.fields['recipient'].queryset = member_users
            self.fields['assigned_member'].queryset = User.objects.filter(
                organization_memberships__organization__in=organizations,
                organization_memberships__is_active=True,
            ).distinct().order_by('first_name', 'last_name', 'username')

    def clean(self):
        cleaned = super().clean()
        organization = cleaned.get('organization')
        target_org = cleaned.get('target_organization')
        scope = cleaned.get('referral_scope') or 'inside'
        cleaned['referral_scope'] = scope
        recipient = cleaned.get('recipient')
        assigned_member = cleaned.get('assigned_member')

        if self.request_user and recipient and recipient == self.request_user:
            self.add_error('recipient', 'Choose another member to receive this referral.')

        if organization:
            cfg = get_chapter_settings(organization)
            recipient_org = target_org if (scope == 'outside' and target_org and cfg.allow_cross_chapter_referrals) else organization
            if scope == 'outside' and target_org and not cfg.allow_cross_chapter_referrals:
                self.add_error('referral_scope', 'Cross-chapter referrals are disabled in this chapter settings.')
            if recipient and not OrganizationMembership.objects.filter(
                organization=recipient_org, user=recipient, is_active=True,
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
        Referral.objects.filter(
            is_deleted=False,
        )
        .filter(
            models.Q(organization__in=organizations) | models.Q(target_organization__in=organizations)
        )
        .filter(
            models.Q(sender=request.user)
            | models.Q(recipient=request.user)
            | models.Q(assigned_member=request.user)
        )
        .select_related('sender', 'recipient', 'organization', 'target_organization')
        .distinct()
    )
    status = request.GET.get('status')
    box = request.GET.get('box', '')
    ageing_only = request.GET.get('ageing') == '1'
    if status:
        referrals = referrals.filter(status=status)
    if box == 'given':
        referrals = referrals.filter(sender=request.user)
    elif box == 'received':
        referrals = referrals.filter(models.Q(recipient=request.user) | models.Q(assigned_member=request.user))
    if ageing_only:
        cutoff = timezone.now() - timedelta(days=14)
        referrals = referrals.filter(
            status__in=['new', 'pending', 'accepted', 'in_progress'],
            updated_at__lt=cutoff,
        )
    paginator = Paginator(referrals, 20)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'referrals/list.html', {
        'referrals': page_obj,
        'page_obj': page_obj,
        'statuses': Referral.STATUS_CHOICES,
        'selected_status': status or '',
        'selected_box': box,
        'ageing_only': ageing_only,
    })


@login_required
def referral_create(request):
    organizations = accessible_organizations(request.user)
    initial = {}
    if request.method == 'GET':
        for key in ('recipient', 'organization', 'title', 'description', 'referral_scope'):
            if request.GET.get(key):
                initial[key] = request.GET.get(key)
    form = ReferralForm(request.POST or None, initial=initial, user=request.user, organizations=organizations)
    if request.method == 'POST' and form.is_valid():
        referral = form.save(commit=False)
        get_authorized_organization(request.user, referral.organization_id)
        referral.sender = request.user
        if request.POST.get('save_draft') == '1':
            referral.status = 'draft'
        referral.save()
        ReferralStatusHistory.objects.create(referral=referral, status=referral.status, changed_by=request.user)
        record_audit_log(
            referral.organization, request.user, 'Referral created',
            details=referral.title, model_name='Referral', object_id=referral.pk,
            new_value={'status': referral.status, 'scope': referral.referral_scope},
        )
        if referral.status != 'draft':
            Notification.objects.create(
                user=referral.recipient,
                title='New referral received',
                message=referral.title,
                link=f'/referrals/{referral.pk}/',
            )
        messages.success(request, 'Referral saved as draft.' if referral.status == 'draft' else 'Referral created.')
        return redirect('referral_detail', pk=referral.pk)
    return render(request, 'referrals/form.html', {'form': form})


@login_required
def referral_edit(request, pk):
    organizations = accessible_organizations(request.user)
    referral = get_object_or_404(
        Referral.objects.filter(is_deleted=False),
        pk=pk,
        organization__in=organizations,
    )
    if referral.sender_id != request.user.pk and not is_organization_manager(request.user, referral.organization):
        raise PermissionDenied
    form = ReferralForm(request.POST or None, instance=referral, user=request.user, organizations=organizations)
    if request.method == 'POST' and form.is_valid():
        updated = form.save(commit=False)
        updated.version = (referral.version or 1) + 1
        updated.save()
        record_audit_log(
            updated.organization, request.user, 'Referral updated',
            details=updated.title, model_name='Referral', object_id=updated.pk,
        )
        messages.success(request, 'Referral updated.')
        return redirect('referral_detail', pk=updated.pk)
    return render(request, 'referrals/form.html', {'form': form, 'editing': True, 'referral': referral})


@login_required
@require_POST
def referral_delete(request, pk):
    organizations = accessible_organizations(request.user)
    referral = get_object_or_404(
        Referral.objects.filter(is_deleted=False),
        pk=pk,
        organization__in=organizations,
    )
    if referral.sender_id != request.user.pk and not is_organization_manager(request.user, referral.organization):
        raise PermissionDenied
    referral.is_deleted = True
    referral.version = (referral.version or 1) + 1
    referral.save(update_fields=['is_deleted', 'version', 'updated_at'])
    record_audit_log(
        referral.organization, request.user, 'Referral soft-deleted',
        details=referral.title, model_name='Referral', object_id=referral.pk,
        reason=request.POST.get('reason', '').strip(),
    )
    messages.success(request, 'Referral archived.')
    return redirect('referral_list')


@login_required
def referral_detail(request, pk):
    organizations = accessible_organizations(request.user)
    referral = get_object_or_404(
        Referral.objects.filter(is_deleted=False).select_related(
            'sender', 'recipient', 'assigned_member', 'organization', 'target_organization',
        ),
        models.Q(organization__in=organizations) | models.Q(target_organization__in=organizations),
        pk=pk,
    )
    is_participant = request.user.pk in (referral.sender_id, referral.recipient_id, referral.assigned_member_id)
    is_manager = is_organization_manager(request.user, referral.organization)
    if not is_participant and not is_manager:
        raise PermissionDenied

    if request.method == 'POST':
        status = request.POST.get('status')
        valid = dict(Referral.STATUS_CHOICES).keys()
        if status in valid and (is_participant or is_manager):
            prev_status = referral.status
            referral.status = status
            referral.notes = request.POST.get('notes', referral.notes)
            referral.version = (referral.version or 1) + 1
            referral.save()
            ReferralStatusHistory.objects.create(
                referral=referral, status=status, changed_by=request.user, note=referral.notes,
            )
            record_audit_log(
                referral.organization, request.user, 'Referral status updated',
                details=f'{referral.title}: {prev_status} -> {status}',
                model_name='Referral', object_id=referral.pk,
                previous_value={'status': prev_status}, new_value={'status': status},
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

    existing_feedback = ReferralFeedback.objects.filter(referral=referral, author=request.user).first()
    return render(request, 'referrals/detail.html', {
        'referral': referral,
        'can_update': is_participant or is_manager,
        'can_manage': referral.sender_id == request.user.pk or is_manager,
        'closed_records': referral.closed_business_records.select_related('recorded_by', 'beneficiary'),
        'feedback_list': referral.quality_feedback.select_related('author') if is_manager or is_participant else [],
        'existing_feedback': existing_feedback,
    })


@login_required
@require_POST
def referral_followup(request, pk):
    organizations = accessible_organizations(request.user)
    referral = get_object_or_404(
        Referral.objects.filter(is_deleted=False),
        models.Q(organization__in=organizations) | models.Q(target_organization__in=organizations),
        pk=pk,
    )
    if request.user.pk not in (referral.sender_id, referral.recipient_id, referral.assigned_member_id) and not is_organization_manager(request.user, referral.organization):
        raise PermissionDenied
    note = request.POST.get('note', '').strip()
    next_date = request.POST.get('follow_up_date', '').strip()
    if next_date:
        referral.follow_up_date = next_date
    if note:
        referral.notes = note
    referral.version = (referral.version or 1) + 1
    referral.save()
    ReferralStatusHistory.objects.create(
        referral=referral, status=referral.status, changed_by=request.user, note=note or 'Follow-up recorded',
    )
    if next_date and note:
        FollowUpTask.objects.create(
            organization=referral.organization,
            owner=request.user,
            assigned_to=request.user,
            title=f'Follow up: {referral.title}',
            notes=note,
            due_at=timezone.make_aware(timezone.datetime.strptime(next_date, '%Y-%m-%d').replace(hour=10, minute=0)),
            related_referral=referral,
        )
    messages.success(request, 'Follow-up recorded.')
    next_target = request.POST.get('next', '')
    if next_target == 'copilot':
        return redirect('followup_copilot')
    return redirect('referral_detail', pk=referral.pk)


@login_required
@require_POST
def referral_feedback(request, pk):
    organizations = accessible_organizations(request.user)
    referral = get_object_or_404(
        Referral.objects.filter(is_deleted=False),
        models.Q(organization__in=organizations) | models.Q(target_organization__in=organizations),
        pk=pk,
    )
    if request.user.pk not in (referral.sender_id, referral.recipient_id, referral.assigned_member_id):
        raise PermissionDenied

    def _score(name):
        try:
            return max(1, min(5, int(request.POST.get(name, 5))))
        except (TypeError, ValueError):
            return 5

    ReferralFeedback.objects.update_or_create(
        referral=referral,
        author=request.user,
        defaults={
            'contactability': _score('contactability'),
            'relevance': _score('relevance'),
            'completeness': _score('completeness'),
            'follow_up_quality': _score('follow_up_quality'),
            'notes': request.POST.get('feedback_notes', '').strip()[:1000],
        },
    )
    messages.success(request, 'Private referral quality feedback saved.')
    return redirect('referral_detail', pk=referral.pk)


class ClosedBusinessForm(forms.ModelForm):
    class Meta:
        model = ClosedBusinessRecord
        fields = [
            'organization', 'referral', 'beneficiary', 'amount', 'currency',
            'business_type', 'classification', 'is_confidential', 'closed_date', 'notes',
        ]
        widgets = {
            'closed_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
        }

    def __init__(self, *args, user=None, organizations=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.request_user = user
        self.fields['business_type'].required = False
        self.fields['classification'].required = False
        if organizations is not None:
            self.fields['organization'].queryset = organizations
            self.fields['beneficiary'].queryset = User.objects.filter(
                organization_memberships__organization__in=organizations,
                organization_memberships__is_active=True,
            ).distinct().order_by('first_name', 'last_name', 'username')
            self.fields['referral'].queryset = Referral.objects.filter(
                organization__in=organizations, is_deleted=False,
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
        cleaned['business_type'] = cleaned.get('business_type') or 'new'
        cleaned['classification'] = cleaned.get('classification') or 'inside'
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
        ref = Referral.objects.filter(pk=request.GET.get('referral'), organization__in=organizations, is_deleted=False).first()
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
            record_audit_log(
                record.organization, request.user, 'Closed business recorded',
                details=f'{record.currency} {record.amount} for {record.beneficiary}',
                model_name='ClosedBusinessRecord', object_id=record.pk,
                new_value={'amount': str(record.amount), 'status': record.status, 'business_type': record.business_type},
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
    if action not in {'approve', 'return', 'reject', 'finalize'}:
        raise Http404
    organizations = accessible_organizations(request.user)
    record = get_object_or_404(ClosedBusinessRecord, pk=pk, organization__in=organizations)
    if not is_organization_manager(request.user, record.organization):
        raise PermissionDenied
    prev_status = record.status
    reason = request.POST.get('reason', '').strip()[:255]
    if action == 'finalize':
        record.is_finalized = True
        record.save(update_fields=['is_finalized'])
    else:
        record.status = {'approve': 'approved', 'return': 'returned', 'reject': 'rejected'}[action]
        record.approved_by = request.user
        record.review_reason = reason
        record.version = (record.version or 1) + 1
        record.save(update_fields=['status', 'approved_by', 'review_reason', 'version'])
        if record.recorded_by_id != request.user.pk:
            Notification.objects.create(
                user=record.recorded_by,
                title=f'TYFCB {record.get_status_display()}',
                message=f'{record.currency} {record.amount}: {reason or record.get_status_display()}',
                link='/referrals/closed-business/',
            )
    record_audit_log(
        record.organization, request.user, f'Closed business {action}',
        details=f'{record.currency} {record.amount}', model_name='ClosedBusinessRecord',
        object_id=record.pk, previous_value={'status': prev_status},
        new_value={'status': record.status, 'is_finalized': record.is_finalized}, reason=reason,
    )
    messages.success(request, f'Closed business updated ({record.get_status_display()}).')
    return redirect('closed_business_list')
