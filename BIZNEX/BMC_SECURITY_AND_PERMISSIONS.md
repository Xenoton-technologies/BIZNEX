# BMC Security and Permissions

BMC enforces multi-tenant organization isolation, role-based authorization, CSRF protection, and input validation on the Django server. Client-side controls never substitute for server authorization.

---

## 1. Organization Isolation (`apps/organizations/utils.py`)

- `accessible_organizations(user)` restricts every queryset to `Organization.objects.filter(is_active=True)` (all active orgs for `user.is_superuser`; otherwise active orgs where the user holds an active `OrganizationMembership`).
- `get_authorized_organization(user, organization_id)` validates positive numeric primary keys against `accessible_organizations(user)` and raises `PermissionDenied` on unauthorized access.
- `is_organization_manager(user, organization)` verifies `user.is_superuser` or an active `OrganizationMembership` with `role__in=('admin', 'leader')`.

---

## 2. Role Hierarchy & Portal Scoping

- **Super Admin** (`user.is_superuser` or `profile.role == 'super_admin'`): Authorized global visibility across active organizations, members, and dashboard metrics.
- **Organization Admin / Chapter Leader** (`OrganizationMembership.role in ('admin', 'leader')`): Full chapter operations, closed business (`TYFCB`) approval, `LearningCredit` (`CEU`) approval, chapter audit log access (`/organizations/audit/`), chapter emails, goals, news, and organization settings (`/organizations/<pk>/edit/`).
- **Business Owner / Member / Employee** (`OrganizationMembership` active member): Access scoped strictly to their own referrals, CRM leads, private 1-to-1 meetings, own availability slots, and chapter-level directory/community/events within authorized organizations.
- **API Serializer Protection:** `MemberProfileSerializer` and `MemberViewSet` prevent non-managers from editing other members' profiles or escalating `status`.

---

## 3. Hardened Object Access & IDOR Prevention

- **Referrals (`apps/referrals/views.py`):** `referral_detail` requires the user to be `sender`, `recipient`, `assigned_member`, or `is_organization_manager` within an accessible organization; cross-chapter attempts return `404`, same-chapter uninvolved members receive `403`. `ReferralForm` blocks self-referrals and cross-organization recipients.
- **CRM Leads (`apps/crm/views.py`):** `lead_detail` isolates leads to `owner`, `assigned_to`, or chapter managers (`403` for unrelated chapter peers); `LeadForm` ensures `assigned_to` belongs to the selected organization.
- **Meetings (`apps/meetings/views.py` & `apps/api/views.py`):** `meeting_list` `?organization=` filter shows all chapter meetings only to `is_organization_manager`, keeping private 1-to-1s hidden from uninvolved chapter members. Conflict checks evaluate overlapping times only for the creator and selected participants.
- **Private Media & Documents (`apps/organizations/network_views.py`):** Gallery photos, network group covers, and chapter documents are served through Django view authorization (`_serve_private_image` returns `404` for missing files and `X-Content-Type-Options: nosniff`).
- **Notifications (`apps/notifications/views.py`):** `notification_read` validates `next` targets with `url_has_allowed_host_and_scheme` against `{request.get_host()}` to block open redirects; `GET /notifications/count/` returns HTTP `401` JSON to unauthenticated requests.
- **Public Event Registration (`apps/events/views.py`):** Requires `is_public=True`, `organization__is_active=True`, upcoming `date >= today`, honeypot trap check, IP cache rate limiting (max 10 requests per 600s), and case-insensitive duplicate email protection.
- **Authentication & Passwords (`apps/accounts/`):** Preserves Django PBKDF2 password hashing, `ModelBackend` verification, CSRF tokens on all forms/AJAX requests, non-enumerating password reset responses, and explicit password change workflows (`/auth/password-change/`).
