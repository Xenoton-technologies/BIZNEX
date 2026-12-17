from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from apps.organizations.models import OrganizationMembership
from apps.organizations.utils import (
    accessible_organizations,
    get_authorized_organization,
    is_organization_manager,
)
from .models import Lead, LeadActivity


class LeadForm(forms.ModelForm):
    class Meta:
        model = Lead
        fields = ['organization', 'assigned_to', 'name', 'company', 'email', 'phone', 'source', 'value', 'status', 'follow_up', 'notes']
        widgets = {
            'follow_up': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
        }

    def __init__(self, *args, organizations=None, **kwargs):
        super().__init__(*args, **kwargs)
        if organizations is not None:
            self.fields['organization'].queryset = organizations
            self.fields['assigned_to'].queryset = User.objects.filter(
                organization_memberships__organization__in=organizations,
                organization_memberships__is_active=True,
            ).distinct().order_by('first_name', 'last_name', 'username')

    def clean(self):
        cleaned = super().clean()
        organization = cleaned.get('organization')
        assigned_to = cleaned.get('assigned_to')
        if organization and assigned_to:
            if not OrganizationMembership.objects.filter(
                organization=organization, user=assigned_to, is_active=True,
            ).exists():
                self.add_error('assigned_to', 'Assigned member must belong to the selected organization.')
        return cleaned


def _authorized_leads_queryset(user, organizations):
    leads = Lead.objects.filter(organization__in=organizations).select_related('organization', 'owner', 'assigned_to')
    if user.is_superuser:
        return leads.distinct()
    return leads.filter(
        Q(owner=user)
        | Q(assigned_to=user)
        | Q(
            organization__memberships__role__in=('admin', 'leader'),
            organization__memberships__user=user,
            organization__memberships__is_active=True,
        )
    ).distinct()


@login_required
def lead_list(request):
    organizations = accessible_organizations(request.user)
    leads = _authorized_leads_queryset(request.user, organizations)
    status = request.GET.get('status')
    query = request.GET.get('q', '').strip()
    if status:
        leads = leads.filter(status=status)
    if query:
        leads = leads.filter(Q(name__icontains=query) | Q(company__icontains=query))
    paginator = Paginator(leads, 30)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'crm/list.html', {
        'leads': page_obj,
        'page_obj': page_obj,
        'stages': Lead.STAGES,
    })


@login_required
def lead_create(request):
    organizations = accessible_organizations(request.user)
    initial = {}
    if request.method == 'GET':
        for key in ('name', 'email', 'phone', 'source', 'notes'):
            if request.GET.get(key):
                initial[key] = request.GET.get(key)
        if request.GET.get('organization'):
            initial['organization'] = request.GET.get('organization')
    form = LeadForm(request.POST or None, initial=initial, organizations=organizations)
    if request.method == 'POST' and form.is_valid():
        lead = form.save(commit=False)
        get_authorized_organization(request.user, lead.organization_id)
        lead.owner = request.user
        lead.save()
        LeadActivity.objects.create(lead=lead, actor=request.user, activity='Lead created')
        messages.success(request, 'Lead created.')
        return redirect('lead_detail', pk=lead.pk)
    return render(request, 'crm/form.html', {'form': form})


@login_required
def lead_detail(request, pk):
    organizations = accessible_organizations(request.user)
    lead = get_object_or_404(
        Lead.objects.select_related('organization', 'owner', 'assigned_to'),
        pk=pk,
        organization__in=organizations,
    )
    can_access = (
        request.user.pk in (lead.owner_id, lead.assigned_to_id)
        or is_organization_manager(request.user, lead.organization)
    )
    if not can_access:
        raise PermissionDenied

    if request.method == 'POST':
        status = request.POST.get('status')
        note = request.POST.get('note', '').strip()
        if status in dict(Lead.STAGES):
            lead.status = status
            lead.save(update_fields=['status', 'updated_at'])
            LeadActivity.objects.create(
                lead=lead,
                actor=request.user,
                activity=f'Stage changed to {lead.get_status_display()}',
                note=note,
            )
            messages.success(request, 'Lead updated.')
            return redirect('lead_detail', pk=lead.pk)
    return render(request, 'crm/detail.html', {
        'lead': lead,
        'can_manage': request.user.pk == lead.owner_id or is_organization_manager(request.user, lead.organization),
    })


@login_required
def lead_edit(request, pk):
    organizations = accessible_organizations(request.user)
    lead = get_object_or_404(Lead, pk=pk, organization__in=organizations)
    if request.user.pk not in (lead.owner_id, lead.assigned_to_id) and not is_organization_manager(request.user, lead.organization):
        raise PermissionDenied
    form = LeadForm(request.POST or None, instance=lead, organizations=organizations)
    if request.method == 'POST' and form.is_valid():
        updated = form.save()
        LeadActivity.objects.create(lead=updated, actor=request.user, activity='Lead details updated')
        messages.success(request, 'Lead updated.')
        return redirect('lead_detail', pk=updated.pk)
    return render(request, 'crm/form.html', {'form': form, 'editing': True, 'lead': lead})


@login_required
def lead_delete(request, pk):
    if request.method != 'POST':
        raise PermissionDenied
    organizations = accessible_organizations(request.user)
    lead = get_object_or_404(Lead, pk=pk, organization__in=organizations)
    if request.user.pk != lead.owner_id and not is_organization_manager(request.user, lead.organization):
        raise PermissionDenied
    from apps.organizations.utils import record_audit_log
    record_audit_log(lead.organization, request.user, 'CRM lead deleted', details=lead.name, model_name='Lead', object_id=lead.pk)
    lead.delete()
    messages.success(request, 'Lead deleted.')
    return redirect('lead_list')
