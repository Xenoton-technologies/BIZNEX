# BIZNEX Authentication Flow

## 1. Authentication Stack & Models

- **User Model**: `django.contrib.auth.models.User`
- **Profile Model**: `apps.accounts.models.UserProfile` (`OneToOneField` to `User`, auto-created via `post_save` signal)
  - Role choices: `super_admin`, `organization_admin`, `chapter_leader`, `business_owner`, `employee`, `customer`, `business_partner`, `visitor`
- **Organization Membership**: `apps.organizations.models.OrganizationMembership`
  - Role choices: `admin`, `leader`, `owner`, `employee`, `customer`, `partner`, `visitor`
- **Session & CSRF**:
  - `django.contrib.sessions.middleware.SessionMiddleware`
  - `django.middleware.csrf.CsrfViewMiddleware`
  - `django.contrib.auth.middleware.AuthenticationMiddleware`
  - `LOGIN_URL = 'login'`, `LOGIN_REDIRECT_URL = 'dashboard'`, `LOGOUT_REDIRECT_URL = 'login'`

---

## 2. Web Session Authentication Flow (`/auth/`)

### 2.1 Login (`GET`/`POST /auth/login/` -> `apps.accounts.views.login_view`)
1. **GET `/auth/login/`**:
   - If `request.user.is_authenticated`, redirects to `dashboard`.
   - Otherwise renders `pages/authentication/login.html` with `AuthenticationForm` and `RegistrationForm`.
2. **Client-Side Submission (`static/js/authentication/login.js`)**:
   - Validates `username` and `password` via `Biznex.AuthValidation.validateLoginForm`.
   - Sets `#loginSubmit` loading spinner via `Biznex.FormUtils.setButtonLoading`.
   - Sends `POST /auth/login/` with `X-Requested-With: XMLHttpRequest`, `X-CSRFToken`, and serialized form fields (`username`, `password`, optional `remember`, `next`).
3. **Server-Side Processing (`login_view`)**:
   - `_normalize_login_post_data`: If the submitted identifier contains `@`, does not match an exact `username`, and matches a unique `User.email` (`__iexact`), maps to that user's `username` before passing to standard `AuthenticationForm` / `ModelBackend` (preserving password hashes and inactive-account rejection).
   - Validates credentials through `AuthenticationForm` (`ModelBackend`).
   - On success:
     - Calls `django.contrib.auth.login(request, user)`.
     - If `remember` is unchecked, calls `request.session.set_expiry(0)` (expires on browser close).
     - Resolves redirect target via `_resolve_post_login_redirect(request, user, next_url)`:
       - Validates `next_url` with `url_has_allowed_host_and_scheme` and `startswith('/')`.
       - Prevents non-staff users from being redirected to `/admin/` via `next`.
       - Defaults to `reverse('dashboard')`.
     - Computes authoritative backend role via `_resolve_user_role_summary(user)` (`super_admin`, `organization_admin`, or profile/member role). Any client-supplied role parameter is ignored.
     - Returns JSON `{success: true, redirect_url, role}` for AJAX requests, or HTTP 302 `redirect(target_url)` for standard form POSTs.
   - On failure (invalid password, unknown user, or `is_active=False`):
     - Returns HTTP 400 JSON `{success: false, message, errors}` for AJAX requests, or HTTP 200 HTML with error alert for standard form POSTs.

### 2.2 Registration (`GET`/`POST /auth/register/` -> `apps.accounts.views.register`)
- Renders `pages/authentication/register.html`.
- Uses `RegistrationForm` (`first_name`, `last_name`, `username`, `email`, `password`, `password_confirm`), creates `User` (and `UserProfile` via signal), logs user in, and redirects to `dashboard`.

### 2.3 Password Reset (`/auth/password-reset/` -> `auth_views.PasswordReset*`)
- Uses Django's built-in token-based reset workflow (`PasswordResetView`, `PasswordResetDoneView`, `PasswordResetConfirmView`, `PasswordResetCompleteView`) rendered through `pages/authentication/forgot_password.html` and `password_reset_*.html`.

### 2.4 Logout (`POST /auth/logout/` -> `apps.accounts.views.logout_view`)
- `@login_required` + `@require_POST` + CSRF protected.
- Persists `biznex_accent` cookie across sign-out and redirects to `/`.

---

## 3. Role-Based Access & Portal Isolation

- **Super Admin** (`is_superuser=True` / `profile.role='super_admin'`):
  - Accesses `/dashboard/` (all active organizations via `accessible_organizations`) and Django `/admin/`.
- **Organization Admin** (`profile.role='organization_admin'` / active `OrganizationMembership(role='admin')`):
  - Accesses `/dashboard/` scoped to their active organizations; blocked from `/admin/` (redirects to `/admin/login/`) and returns HTTP 403 for unauthorized organizations.
- **Normal Member** (`owner`, `leader`, `employee`, `partner`, `customer`, `visitor`):
  - Accesses `/dashboard/` scoped to authorized organizations; blocked from `/admin/` and unauthorized organizations (HTTP 403).

---

## 4. REST API Authentication (`/api/v1/auth/` - Unchanged)

Mobile and API clients continue to use the untouched Simple JWT endpoints in `apps/api/urls.py`:
- `POST /api/v1/auth/login/` (`TokenObtainPairView`)
- `POST /api/v1/auth/token/refresh/` (`TokenRefreshView`)
- `POST /api/v1/auth/logout/` (`LogoutAPIView` token blacklisting)
- `POST /api/v1/auth/password-reset/` (`PasswordResetAPIView`)
