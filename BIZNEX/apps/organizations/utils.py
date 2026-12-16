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
    try:
        org_pk = int(organization_id)
    except (TypeError, ValueError):
        raise PermissionDenied
    organization = Organization.objects.filter(pk=org_pk, is_active=True).first()
    if not organization:
        raise PermissionDenied
    if user.is_superuser:
        return organization
    if OrganizationMembership.objects.filter(
        organization=organization, user=user, is_active=True
    ).exists():
        return organization
    raise PermissionDenied


def is_organization_manager(user, organization):
    """Return True if user is a superuser or active admin/leader in the organization."""
    if not user or not user.is_authenticated or not organization:
        return False
    if user.is_superuser or getattr(getattr(user, 'profile', None), 'role', '') == 'super_admin':
        return True
    return OrganizationMembership.objects.filter(
        organization=organization,
        user=user,
        is_active=True,
        role__in=('admin', 'leader'),
    ).exists()
