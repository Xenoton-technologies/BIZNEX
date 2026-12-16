from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify

from .models import AuditLog, BusinessCategory, BusinessProfile, Organization, OrganizationMembership
from .utils import accessible_organizations, get_authorized_organization, is_organization_manager


class OrganizationForm(forms.ModelForm):
    class Meta:
        model = Organization
        fields = [
            'name', 'description', 'industry', 'address', 'city',
            'phone', 'email', 'website', 'currency_code', 'logo', 'is_active',
        ]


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
        AuditLog.objects.create(
            organization=org, actor=request.user, action='Organization created', details=org.name,
        )
        messages.success(request, 'Organization created.')
        return redirect('organization_detail', pk=org.pk)
    return render(request, 'organizations/form.html', {'form': form})


@login_required
def organization_edit(request, pk):
    organization = get_authorized_organization(request.user, pk)
    if not is_organization_manager(request.user, organization):
        raise PermissionDenied
    form = OrganizationForm(request.POST or None, request.FILES or None, instance=organization)
    if request.method == 'POST' and form.is_valid():
        org = form.save()
        AuditLog.objects.create(
            organization=org, actor=request.user, action='Organization updated', details=org.name,
        )
        messages.success(request, 'Organization updated.')
        return redirect('organization_detail', pk=org.pk)
    return render(request, 'organizations/form.html', {'form': form, 'editing': True, 'organization': organization})


@login_required
def organization_detail(request, pk):
    organization = get_authorized_organization(request.user, pk)
    members = organization.memberships.filter(is_active=True).select_related('user')
    return render(request, 'organizations/detail.html', {
        'organization': organization,
        'members': members,
        'can_manage': is_organization_manager(request.user, organization),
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
