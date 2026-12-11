from django.shortcuts import render

# Create your views here.
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django import forms
from django.contrib.auth.models import User
from django.contrib import messages
from .models import MemberProfile
from apps.organizations.utils import accessible_organizations, get_authorized_organization


class MemberForm(forms.ModelForm):
    class Meta:
        model = MemberProfile
        fields = ['user','organization','business_name','designation','industry','skills','status']


@login_required
def member_list(request):
    organizations = accessible_organizations(request.user)
    members = MemberProfile.objects.filter(organization__in=organizations).select_related('user','organization','industry')
    query = request.GET.get('q','').strip()
    org_id = request.GET.get('organization')
    if query:
        members = members.filter(user__first_name__icontains=query) | members.filter(user__last_name__icontains=query) | members.filter(business_name__icontains=query)
    if org_id:
        try:
            get_authorized_organization(request.user, org_id)
            members = members.filter(organization_id=org_id)
        except Exception:
            members = members.none()
    return render(request, 'members/list.html', {'members': members, 'organizations': organizations})


@login_required
def member_create(request):
    organizations = accessible_organizations(request.user)
    form = MemberForm(request.POST or None)
    form.fields['organization'].queryset = organizations
    if request.method == 'POST' and form.is_valid():
        member = form.save()
        messages.success(request, 'Member added.')
        return redirect('member_detail', pk=member.pk)
    return render(request, 'members/form.html', {'form': form})


@login_required
def member_edit(request, pk):
    organizations = accessible_organizations(request.user)
    member = get_object_or_404(MemberProfile, pk=pk, organization__in=organizations)
    form = MemberForm(request.POST or None, instance=member)
    form.fields['organization'].queryset = organizations
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Member updated.')
        return redirect('member_detail', pk=member.pk)
    return render(request, 'members/form.html', {'form': form, 'editing': True, 'member': member})


@login_required
def member_detail(request, pk):
    organizations = accessible_organizations(request.user)
    member = get_object_or_404(MemberProfile, pk=pk, organization__in=organizations)
    return render(request, 'members/detail.html', {'member': member})
