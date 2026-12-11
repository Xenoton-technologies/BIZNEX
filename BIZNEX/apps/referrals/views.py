from django.shortcuts import render

# Create your views here.
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django import forms
from django.contrib import messages
from django.contrib.auth.models import User
from django.db import models
from .models import Referral, ReferralStatusHistory
from apps.organizations.utils import accessible_organizations, get_authorized_organization
from apps.notifications.models import Notification


class ReferralForm(forms.ModelForm):
    class Meta:
        model = Referral
        fields = ['organization','recipient','assigned_member','title','description','contact_person','contact_details','priority']


@login_required
def referral_list(request):
    organizations = accessible_organizations(request.user)
    referrals = Referral.objects.filter(organization__in=organizations).filter(
        models.Q(sender=request.user) | models.Q(recipient=request.user) | models.Q(assigned_member=request.user)
    ).distinct()
    status = request.GET.get('status')
    if status:
        referrals = referrals.filter(status=status)
    return render(request, 'referrals/list.html', {'referrals': referrals, 'statuses': Referral.STATUS_CHOICES})


@login_required
def referral_create(request):
    organizations = accessible_organizations(request.user)
    form = ReferralForm(request.POST or None)
    form.fields['organization'].queryset = organizations
    form.fields['recipient'].queryset = User.objects.filter(
        organization_memberships__organization__in=organizations,
        organization_memberships__is_active=True,
    ).distinct()
    form.fields['assigned_member'].queryset = form.fields['recipient'].queryset
    initial = {}
    if request.GET.get('recipient'):
        initial['recipient'] = request.GET.get('recipient')
    if request.GET.get('organization'):
        initial['organization'] = request.GET.get('organization')
    form = ReferralForm(request.POST or None, initial=initial)
    form.fields['organization'].queryset = organizations
    form.fields['recipient'].queryset = User.objects.filter(
        organization_memberships__organization__in=organizations,
        organization_memberships__is_active=True,
    ).distinct()
    form.fields['assigned_member'].queryset = form.fields['recipient'].queryset
    if request.method == 'POST' and form.is_valid():
        referral = form.save(commit=False)
        get_authorized_organization(request.user, referral.organization_id)
        referral.sender = request.user
        referral.save()
        ReferralStatusHistory.objects.create(referral=referral, status='new', changed_by=request.user)
        Notification.objects.create(user=referral.recipient, title='New referral received', message=referral.title, link=f'/referrals/{referral.pk}/')
        messages.success(request, 'Referral created.')
        return redirect('referral_detail', pk=referral.pk)
    return render(request, 'referrals/form.html', {'form': form})


@login_required
def referral_detail(request, pk):
    organizations = accessible_organizations(request.user)
    referral = get_object_or_404(Referral.objects.select_related('sender','recipient','organization'), pk=pk, organization__in=organizations)
    if request.method == 'POST':
        status = request.POST.get('status')
        valid = dict(Referral.STATUS_CHOICES).keys()
        if status in valid and (request.user == referral.sender or request.user == referral.recipient or request.user.is_superuser):
            referral.status = status
            referral.notes = request.POST.get('notes', referral.notes)
            referral.save()
            ReferralStatusHistory.objects.create(referral=referral, status=status, changed_by=request.user, note=referral.notes)
            Notification.objects.create(user=referral.sender, title='Referral status updated', message=f"{referral.title}: {status}", link=f'/referrals/{referral.pk}/')
            messages.success(request, 'Referral updated.')
    return render(request, 'referrals/detail.html', {'referral': referral})
