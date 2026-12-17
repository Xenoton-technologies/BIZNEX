import csv
from datetime import date, datetime
import json
import re

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from .analytics_services import build_advanced_analytics, build_chapter_health, build_palms_summary
from .models import AuditLog, ChapterSettings, Organization, OrganizationMembership, PalmsReportLock
from .utils import (
    accessible_organizations,
    get_authorized_organization,
    get_chapter_settings,
    is_organization_manager,
    record_audit_log,
)


class OrganizationForm(forms.ModelForm):
    class Meta:
        model = Organization
        fields = [
            'name', 'description', 'industry', 'address', 'city',
            'phone', 'email', 'website', 'currency_code', 'logo', 'is_active',
        ]
        widgets = {
            'phone': forms.TextInput(attrs={
                'placeholder': 'e.g. 9876543210 or +91 9876543210',
                'inputmode': 'tel',
                'autocomplete': 'tel',
                'data-org-phone': 'true',
            }),
            'email': forms.EmailInput(attrs={
                'placeholder': 'chapter@example.com',
                'autocomplete': 'email',
                'data-org-email': 'true',
            }),
            'website': forms.URLInput(attrs={
                'placeholder': 'https://example.com',
            }),
        }

    def clean_phone(self):
        raw = (self.cleaned_data.get('phone') or '').strip()
        if not raw:
            return ''
        if not re.fullmatch(r'\+?[\d\s\-()]+', raw):
            raise forms.ValidationError(
                'Enter a valid phone number using digits only (optional leading + country code).'
            )
        if raw.count('+') > 1 or ('+' in raw and not raw.startswith('+')):
            raise forms.ValidationError(
                'The country code "+" may appear only at the beginning of the phone number.'
            )
        digits = re.sub(r'\D', '', raw)
        if raw.startswith('+'):
            if raw.startswith('+91') and len(digits) != 12:
                raise forms.ValidationError(
                    'Indian country-code numbers (+91) must have 10 digits after +91.'
                )
            if not (10 <= len(digits) <= 15):
                raise forms.ValidationError(
                    'International phone numbers must contain between 10 and 15 digits.'
                )
        else:
            if len(digits) != 10:
                raise forms.ValidationError(
                    'Enter a valid 10-digit phone number or include a country code (e.g. +91 9876543210).'
                )
        return raw


class ChapterSettingsForm(forms.ModelForm):
    notification_templates_json = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'rows': 3}),
        label='Notification templates (JSON)',
    )

    class Meta:
        model = ChapterSettings
        fields = [
            'region', 'currency_code', 'date_format', 'palms_period_type',
            'ceu_credit_multiplier', 'ageing_referral_days', 'allow_cross_chapter_referrals',
            'require_tyfcb_approval', 'require_ceu_approval', 'require_testimonial_approval',
            'hide_tyfcb_amounts_from_peers',
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields['notification_templates_json'].initial = json.dumps(self.instance.notification_templates or {}, indent=2)

    def clean_notification_templates_json(self):
        raw = (self.cleaned_data.get('notification_templates_json') or '').strip()
        if not raw:
            return {}
        try:
            parsed = json.loads(raw)
        except ValueError as exc:
            raise forms.ValidationError(f'Invalid JSON syntax: {exc}')
        if not isinstance(parsed, dict):
            raise forms.ValidationError('Notification templates must be a JSON object.')
        return parsed


@login_required
def organization_list(request):
    organizations = accessible_organizations(request.user)
    return render(request, 'organizations/list.html', {'organizations': organizations})


@login_required
def organization_create(request):
    form = OrganizationForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        org = form.save(commit=False)
        org.slug = slugify(org.name)
        base = org.slug
        index = 2
        while Organization.objects.filter(slug=org.slug).exists():
            org.slug = f'{base}-{index}'
            index += 1
        org.created_by = request.user
        org.save()
        OrganizationMembership.objects.create(organization=org, user=request.user, role='admin')
        get_chapter_settings(org)
        record_audit_log(org, request.user, 'Organization created', details=org.name, model_name='Organization', object_id=org.pk)
        messages.success(request, 'Organization created.')
        return redirect('organization_detail', pk=org.pk)
    return render(request, 'organizations/form.html', {'form': form})


@login_required
def organization_edit(request, pk):
    organization = get_authorized_organization(request.user, pk)
    if not is_organization_manager(request.user, organization):
        raise PermissionDenied
    prev_currency = organization.currency_code
    form = OrganizationForm(request.POST or None, request.FILES or None, instance=organization)
    if request.method == 'POST' and form.is_valid():
        org = form.save()
        if org.currency_code:
            cfg = get_chapter_settings(org)
            cfg.currency_code = org.currency_code
            cfg.save(update_fields=['currency_code', 'updated_at'])
        record_audit_log(
            org, request.user, 'Organization updated', details=org.name,
            model_name='Organization', object_id=org.pk,
            previous_value={'currency_code': prev_currency}, new_value={'currency_code': org.currency_code},
        )
        messages.success(request, 'Organization updated.')
        return redirect('organization_detail', pk=org.pk)
    return render(request, 'organizations/form.html', {'form': form, 'editing': True, 'organization': organization})


@login_required
@require_POST
def organization_archive(request, pk):
    organization = get_authorized_organization(request.user, pk)
    if not is_organization_manager(request.user, organization):
        raise PermissionDenied
    organization.is_active = False
    organization.save(update_fields=['is_active', 'updated_at'])
    record_audit_log(
        organization, request.user, 'Organization archived',
        details=organization.name, model_name='Organization', object_id=organization.pk,
    )
    messages.success(request, 'Organization archived.')
    return redirect('organization_list')


@login_required
def organization_detail(request, pk):
    organization = get_authorized_organization(request.user, pk)
    members = organization.memberships.filter(is_active=True).select_related('user')
    return render(request, 'organizations/detail.html', {
        'organization': organization,
        'members': members,
        'can_manage': is_organization_manager(request.user, organization),
        'settings_obj': get_chapter_settings(organization),
    })


@login_required
def audit_log_list(request):
    organizations = accessible_organizations(request.user)
    if not request.user.is_superuser:
        managed_ids = list(
            OrganizationMembership.objects.filter(
                user=request.user, organization__in=organizations, is_active=True, role__in=('admin', 'leader'),
            ).values_list('organization_id', flat=True)
        )
        logs = AuditLog.objects.filter(organization_id__in=managed_ids)
    else:
        logs = AuditLog.objects.filter(organization__in=organizations)
    logs = logs.select_related('organization', 'actor').order_by('-created_at')
    paginator = Paginator(logs, 30)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'organizations/audit_logs.html', {
        'logs': page_obj,
        'page_obj': page_obj,
    })


def _resolve_selected_org(request, organizations):
    org_id = (request.GET.get('organization') or request.POST.get('organization') or '').strip()
    if org_id:
        try:
            return get_authorized_organization(request.user, org_id)
        except PermissionDenied:
            return organizations.first()
    return organizations.first()


def _parse_date(raw_val):
    if not raw_val:
        return None
    try:
        return datetime.strptime(raw_val.strip(), '%Y-%m-%d').date()
    except ValueError:
        return None


@login_required
def palms_report(request):
    """Configurable PALMS Summary, Chapter Totals, and Member Details report."""
    organizations = accessible_organizations(request.user)
    org = _resolve_selected_org(request, organizations)
    start_date = _parse_date(request.GET.get('start_date'))
    end_date = _parse_date(request.GET.get('end_date'))
    summary = build_palms_summary(request.user, org, start_date=start_date, end_date=end_date) if org else None
    can_manage = is_organization_manager(request.user, org) if org else False
    return render(request, 'organizations/palms_report.html', {
        'organizations': organizations,
        'organization': org,
        'summary': summary,
        'can_manage': can_manage,
    })


@login_required
def palms_export_csv(request):
    organizations = accessible_organizations(request.user)
    org = _resolve_selected_org(request, organizations)
    if not org:
        raise PermissionDenied
    start_date = _parse_date(request.GET.get('start_date'))
    end_date = _parse_date(request.GET.get('end_date'))
    summary = build_palms_summary(request.user, org, start_date=start_date, end_date=end_date)
    record_audit_log(org, request.user, 'PALMS report exported CSV', details=summary['period_key'], model_name='PalmsReport')

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="palms-{org.slug}-{summary["period_key"]}.csv"'
    writer = csv.writer(response)
    writer.writerow(['Member', 'Business', 'Present', 'Inside Refs', 'Outside Refs', 'Refs Received', '1-to-1s', 'Visitors', 'TYFCB', 'CEUs'])
    for r in summary['rows']:
        writer.writerow([
            r['name'], r['business_name'], r['present'],
            r['referrals_given_inside'], r['referrals_given_outside'],
            r['referrals_received'], r['one_to_ones'], r['visitors'],
            r['tyfcb_display'], r['ceus'],
        ])
    return response


@login_required
@require_POST
def palms_finalize(request):
    organizations = accessible_organizations(request.user)
    org = _resolve_selected_org(request, organizations)
    if not org or not is_organization_manager(request.user, org):
        raise PermissionDenied
    period_key = (request.POST.get('period_key') or timezone.localdate().strftime('%Y-%m'))[:20]
    action = request.POST.get('action', 'finalize')
    notes = request.POST.get('correction_notes', '').strip()
    lock, _ = PalmsReportLock.objects.get_or_create(organization=org, period_key=period_key)
    prev_status = lock.status
    lock.status = 'finalized' if action == 'finalize' else 'draft'
    lock.finalized_by = request.user
    lock.finalized_at = timezone.now()
    if notes:
        lock.correction_notes = notes
    lock.save()
    record_audit_log(
        org, request.user, f'PALMS report {lock.status}',
        details=f'{period_key}: {notes}', model_name='PalmsReportLock', object_id=lock.pk,
        previous_value={'status': prev_status}, new_value={'status': lock.status}, reason=notes,
    )
    messages.success(request, f'PALMS report for {period_key} marked {lock.get_status_display()}.')
    return redirect(f'/organizations/palms/?organization={org.pk}')


@login_required
def chapter_health(request):
    """F07 Chapter Health Dashboard with transparent rule explanations."""
    organizations = accessible_organizations(request.user)
    org = _resolve_selected_org(request, organizations)
    health = build_chapter_health(org) if org else None
    return render(request, 'organizations/chapter_health.html', {
        'organizations': organizations,
        'organization': org,
        'health': health,
    })


@login_required
def advanced_analytics(request):
    """F13 Advanced Analytics across referrals, conversion speed, TYFCB, 1-to-1s & visitors."""
    organizations = accessible_organizations(request.user)
    org = _resolve_selected_org(request, organizations) if request.GET.get('organization') else None
    period = request.GET.get('period', '6m')
    analytics = build_advanced_analytics(request.user, organizations, org_id=org.pk if org else None, period=period)
    return render(request, 'organizations/analytics.html', {
        'organizations': organizations,
        'selected_org': org,
        'period': period,
        'analytics': analytics,
    })


@login_required
def admin_config_console(request):
    """F18 Admin Audit & Configuration Console for authorized chapter admins & super admins."""
    organizations = accessible_organizations(request.user)
    managed_orgs = organizations if request.user.is_superuser else organizations.filter(
        memberships__user=request.user, memberships__is_active=True, memberships__role__in=('admin', 'leader'),
    ).distinct()
    org = _resolve_selected_org(request, managed_orgs)
    if not org or not is_organization_manager(request.user, org):
        raise PermissionDenied
    settings_obj = get_chapter_settings(org)
    form = ChapterSettingsForm(request.POST or None, instance=settings_obj)

    if request.method == 'POST' and request.POST.get('form_kind') == 'role_update':
        mem_id = request.POST.get('membership_id')
        new_role = request.POST.get('role')
        membership = get_object_or_404(OrganizationMembership, pk=mem_id, organization=org)
        if new_role in dict(OrganizationMembership.ROLE_CHOICES):
            prev_role = membership.role
            membership.role = new_role
            membership.save(update_fields=['role'])
            record_audit_log(
                org, request.user, 'Member role updated',
                details=f'{membership.user.username}: {prev_role} -> {new_role}',
                model_name='OrganizationMembership', object_id=membership.pk,
                previous_value={'role': prev_role}, new_value={'role': new_role},
            )
            messages.success(request, f'Role updated for {membership.user.username}.')
        return redirect(f'/organizations/admin-console/?organization={org.pk}')

    if request.method == 'POST' and form.is_valid():
        cfg = form.save(commit=False)
        cfg.notification_templates = form.cleaned_data['notification_templates_json']
        cfg.save()
        if org.currency_code != cfg.currency_code:
            org.currency_code = cfg.currency_code
            org.save(update_fields=['currency_code', 'updated_at'])
        record_audit_log(
            org, request.user, 'Chapter configuration updated',
            details=f'{cfg.region} · {cfg.currency_code} · PALMS {cfg.palms_period_type}',
            model_name='ChapterSettings', object_id=cfg.pk,
        )
        messages.success(request, 'Chapter configuration saved.')
        return redirect(f'/organizations/admin-console/?organization={org.pk}')

    memberships = org.memberships.select_related('user').order_by('role', 'user__username')
    recent_logs = AuditLog.objects.filter(organization=org).select_related('actor').order_by('-created_at')[:20]
    return render(request, 'organizations/admin_console.html', {
        'organizations': managed_orgs,
        'organization': org,
        'settings_obj': settings_obj,
        'form': form,
        'memberships': memberships,
        'role_choices': OrganizationMembership.ROLE_CHOICES,
        'recent_logs': recent_logs,
    })
