from django.shortcuts import render

# Create your views here.
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django import forms
from django.contrib import messages
from django.utils.text import slugify
from .models import Organization, OrganizationMembership, BusinessProfile, BusinessCategory
from .utils import accessible_organizations, get_authorized_organization


class OrganizationForm(forms.ModelForm):
    class Meta:
        model = Organization
        fields = ['name','description','industry','address','city','phone','email','website','logo','is_active']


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
            org.slug = f"{base}-{index}"
            index += 1
        org.created_by = request.user
        org.save()
        OrganizationMembership.objects.create(organization=org, user=request.user, role='admin')
        messages.success(request, 'Organization created.')
        return redirect('organization_detail', pk=org.pk)
    return render(request, 'organizations/form.html', {'form': form})


@login_required
def organization_detail(request, pk):
    organization = get_authorized_organization(request.user, pk)
    members = organization.memberships.filter(is_active=True).select_related('user')
    return render(request, 'organizations/detail.html', {'organization': organization, 'members': members})
