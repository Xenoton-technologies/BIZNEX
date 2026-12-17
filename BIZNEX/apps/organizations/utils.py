from django.core.exceptions import PermissionDenied
from .models import AuditLog, ChapterSettings, Organization, OrganizationMembership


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


def get_chapter_settings(organization):
    """Return configurable per-chapter PALMS, currency, date, and approval settings."""
    if not organization:
        return None
    settings_obj, _ = ChapterSettings.objects.get_or_create(
        organization=organization,
        defaults={'currency_code': organization.currency_code or 'INR'},
    )
    return settings_obj


def record_audit_log(
    organization,
    actor,
    action,
    details='',
    *,
    model_name='',
    object_id='',
    previous_value=None,
    new_value=None,
    reason='',
    source='web',
):
    """Create a structured audit trail entry preserving existing simple log fields."""
    return AuditLog.objects.create(
        organization=organization,
        actor=actor if getattr(actor, 'is_authenticated', False) else None,
        action=action[:200],
        details=details or '',
        model_name=model_name[:80],
        object_id=str(object_id)[:64] if object_id != '' else '',
        previous_value=previous_value or {},
        new_value=new_value or {},
        reason=(reason or '')[:255],
        source=(source or 'web')[:20],
    )
