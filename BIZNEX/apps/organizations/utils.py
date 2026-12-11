from django.core.exceptions import PermissionDenied
from .models import Organization, OrganizationMembership


def accessible_organizations(user):
    if user.is_superuser:
        return Organization.objects.filter(is_active=True)
    return Organization.objects.filter(
        memberships__user=user,
        memberships__is_active=True,
        is_active=True,
    ).distinct()


def get_authorized_organization(user, organization_id):
    organization = Organization.objects.filter(pk=organization_id).first()
    if not organization:
        raise PermissionDenied
    if user.is_superuser:
        return organization
    if OrganizationMembership.objects.filter(
        organization=organization, user=user, is_active=True
    ).exists():
        return organization
    raise PermissionDenied
