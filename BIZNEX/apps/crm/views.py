from django.shortcuts import render

# Create your views here.
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django import forms
from django.contrib import messages
from django.db.models import Q
from .models import Lead, LeadActivity
from apps.organizations.utils import accessible_organizations, get_authorized_organization


class LeadForm(forms.ModelForm):
    class Meta:
        model = Lead
        fields = ['organization','assigned_to','name','company','email','phone','source','value','status','follow_up','notes']


@login_required
def lead_list(request):
    organizations = accessible_organizations(request.user)
    leads = Lead.objects.filter(organization__in=organizations).filter(Q(owner=request.user) | Q(assigned_to=request.user) | Q(organization__memberships__role='admin', organization__memberships__user=request.user)).distinct()
    status = request.GET.get('status')
    query = request.GET.get('q','').strip()
    if status:
        leads = leads.filter(status=status)
    if query:
        leads = leads.filter(Q(name__icontains=query) | Q(company__icontains=query))
    return render(request, 'crm/list.html', {'leads': leads, 'stages': Lead.STAGES})


@login_required
def lead_create(request):
    organizations = accessible_organizations(request.user)
    form = LeadForm(request.POST or None)
    form.fields['organization'].queryset = organizations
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
    lead = get_object_or_404(Lead, pk=pk, organization__in=organizations)
    if request.method == 'POST':
        status = request.POST.get('status')
        if status in dict(Lead.STAGES):
            lead.status = status
            lead.save()
            LeadActivity.objects.create(lead=lead, actor=request.user, activity=f'Stage changed to {status}')
            messages.success(request, 'Lead updated.')
    return render(request, 'crm/detail.html', {'lead': lead})
