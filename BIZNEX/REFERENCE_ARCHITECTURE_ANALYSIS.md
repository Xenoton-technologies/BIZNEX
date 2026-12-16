# Reference Architecture Analysis & BIZNEX Mapping

## 1. Purpose & Scope

This document analyzes the read-only reference frontend project located at `HTP/homo_thermal_processors_ui/` and defines how its useful architectural patterns adapt to **BIZNEX** using BIZNEX's strict stack:

- **Backend**: Python, Django 5.2, existing Django session/CSRF authentication, and existing DRF/JWT API services
- **Frontend**: Django Templates, HTML5, Tailwind CSS, JavaScript, and jQuery

No files in `HTP/` were modified, and no Vue, React, Angular, Node.js, or Java code is introduced into BIZNEX.

---

## 2. Inspected Reference Project (`HTP/homo_thermal_processors_ui`)

### 2.1 UI Folder Structure
Observed under `HTP/homo_thermal_processors_ui/src/`:
- `api/`: `axios.ts`, `notificationAxios.ts`, and `api/repository/*.ts` (domain-scoped API modules such as `auth.ts`)
- `components/base/`: Reusable UI primitives (`button/BaseButton.vue`, `button/buttonUtils.ts`, `input/BaseInputWrapper.vue`, `input/BaseInputLabel.vue`, `input/BaseInputError.vue`, `input/BaseInputHint.vue`, `input/text/BaseInputText.vue`, `input/password/BaseInputPassword.vue`)
- `components/common/`: Shared app widgets (`Copyrights.vue`, `toast/Toast.vue`, `toast/showToast.ts`, `EmptyState.vue`, `ErrorState.vue`)
- `composables/`: Reusable stateful logic (`useAutoLogout.ts`, `useRefreshToken.ts`, `useFilterState.ts`, `useNotifications.ts`)
- `layouts/`: Page shells (`layouts/auth/AuthLayout.vue` with `Hero.vue`, `Features.vue`, `FeatureItem.vue`, `Logo.vue`; `layouts/app/AppLayout.vue`)
- `pages/`: Route views (`pages/login/LoginPage.vue`, feature pages)
- `router/index.ts`: Route table + global navigation guard (`router.beforeEach`)
- `stores/session.ts`: Pinia persisted session store
- `utils/`: Pure helpers (`toError.ts`, `getExpiryTimeFromToken.ts`, `hasPermission.ts`, `vuelidateCustomValidators.ts`)

### 2.2 Login Page & Layout Composition
- **`AuthLayout.vue`** implements a two-column split (`grid h-screen grid-cols-2`):
  - **Left column**: Brand/product showcase (`bg-primary-950`) containing `Features` (capability highlights) and `Hero` (headline + description).
  - **Right column**: Centered authentication form container (`w-96`) with `Logo`, `<slot />` for page-specific form content, and bottom `Copyrights`.
- **`LoginPage.vue`** composes `AuthLayout`, `BaseInputText`, `BaseInputPassword`, and `BaseButton`:
  - Declarative field rules (`required` on `userName` and `password`) via `useVuelidate`.
  - Normalized first-error extraction via `toError(v$.<field>.$errors)`.
  - Async mutation via `useMutation` wrapping `authRepository.login(credentials)`.
  - Loading state passed to `BaseButton` (`:loading="isLoading"`).
  - Server/client error displayed below actions.
  - Role-based post-login redirect inspecting `data.roles` (`Admin Planner` -> `/admin`, otherwise `/`).

### 2.3 Component Architecture
- **Composition over duplication**:
  - `BaseInputWrapper.vue` standardizes label (`BaseInputLabel`), bordered container (`h-11 rounded border px-3.5 focus-within:ring-2`), error border/ring styling (`border-error-500`), hint (`BaseInputHint`), and error message (`BaseInputError`).
  - `BaseInputText.vue` and `BaseInputPassword.vue` only supply the inner `<input>` element, optional leading icon, or visibility-toggle icon inside `BaseInputWrapper`.
  - `BaseButton.vue` delegates Tailwind class merging (`size`, `color`, `variant`, `customClasses`) to `buttonUtils.ts` (`getClassList`) and handles loading spinner + disabled state uniformly.

### 2.4 HTTP Client, Error Handling & Composables
- **`src/api/axios.ts`**: Single `axiosInstance` with configured `baseURL` and request interceptor adding `Authorization` header.
- **`src/api/repository/auth.ts`**: Separates transport details from UI components; checks `status === 200`, extracts `400` `error.response.data.message`, and throws a consistent fallback string (`'Login failed.'`).
- **Composables & Utilities**:
  - `toError.ts`: Converts validation error list into a single string or `undefined`.
  - `useRefreshToken.ts` & `useAutoLogout.ts`: Encapsulate session/token lifecycle outside page templates.
  - `showToast.ts`: Standardized feedback notifications (`success`, `warning`, `error`).

---

## 3. Existing BIZNEX Audit Summary

Inspected in `BIZNEX/`:
- **Authentication & User Model**: Uses Django's `django.contrib.auth.models.User` + `apps.accounts.models.UserProfile` (`ROLE_CHOICES` including `super_admin`, `organization_admin`, `chapter_leader`, `business_owner`, `employee`, `customer`, `business_partner`, `visitor`) and `apps.organizations.models.OrganizationMembership` (`admin`, `leader`, `owner`, `employee`, `customer`, `partner`, `visitor`).
- **Session & CSRF**: `SessionMiddleware`, `CsrfViewMiddleware`, `AuthenticationMiddleware`. `LOGIN_URL = 'login'`, `LOGIN_REDIRECT_URL = 'dashboard'`, `LOGOUT_REDIRECT_URL = 'login'`.
- **Web Auth Routes (`apps/accounts/urls.py` mounted at `/auth/`)**:
  - `/auth/login/` (`login_view`) — `AuthenticationForm`, `remember` checkbox (`set_expiry(0)` when unchecked), `next` redirect, previously rendering `templates/accounts/auth_experience.html`.
  - `/auth/register/` (`register`) — `RegistrationForm`, logs user in, redirects to `dashboard`.
  - `/auth/logout/` (`logout_view`) — `@login_required`, `@require_POST`, persists `biznex_accent` cookie, redirects to `/`.
  - `/auth/password-reset/` and related reset views — Django built-in `auth_views.PasswordReset*` templates in `templates/accounts/password_reset*.html`.
- **Versioned REST API (`apps/api/urls.py` at `/api/v1/`)**:
  - `/api/v1/auth/login/` (`TokenObtainPairView`), `/api/v1/auth/token/refresh/`, `/api/v1/auth/logout/`, `/api/v1/auth/password-reset/`. Used by API/future mobile clients; uses Simple JWT (`Bearer`).
- **Styling & JS**:
  - `templates/base.html` loads Bootstrap 5.3.3, Bootstrap Icons 1.11.3, Tailwind CSS CDN with `biznex` + `gold` palette tokens, `static/css/design-system.css` (CSS variables for light/dark themes and 6 accent palettes), and jQuery 3.7.1 + `static/js/app.js`.
  - Previously, `templates/accounts/auth_experience.html`, `login.html`, `register.html`, `password_reset.html`, and `password_reset_confirm.html` each duplicated markup, CSS classes, password toggle scripts, and submit-loading scripts inline.

---

## 4. Reference-to-BIZNEX Architecture Mapping

| Reference Concept (HTP) | BIZNEX Implementation | Notes |
|---|---|---|
| `layouts/auth/AuthLayout.vue` + `Hero.vue` + `Features.vue` | `templates/base/auth_base.html` + `templates/components/authentication/auth_brand_panel.html` | Django template inheritance (`{% extends %}`) + `{% include %}` partials; two-column BNI-inspired BIZNEX networking layout |
| `BaseButton.vue` + `buttonUtils.ts` | `templates/components/common/button.html` | Reusable button partial with variant (`primary`, `secondary`), loading spinner, icon, and disabled states |
| `BaseInputWrapper.vue` + `BaseInputText.vue` + `BaseInputLabel.vue` + `BaseInputError.vue` | `templates/components/common/input_field.html` + `form_error.html` | Reusable labeled input partial with icon, help text, ARIA attributes, and inline field error rendering |
| `BaseInputPassword.vue` | `templates/components/common/password_field.html` | Reusable password input partial with accessible show/hide toggle (`data-password-toggle`) |
| Checkbox / Alert / Loading indicators | `templates/components/common/checkbox.html`, `alert.html`, `loading.html` | Shared form/feedback partials used across login, registration, and password reset |
| `LoginPage.vue` + auth forms | `templates/pages/authentication/login.html` (+ `register.html`, `forgot_password.html`, `password_reset_confirm.html`) + `components/authentication/login_form.html`, `register_form.html`, `forgot_password_form.html` | Existing `/auth/login/` renders the redesigned login page while preserving all existing test/route contracts |
| `api/axios.ts` + `api/repository/auth.ts` | `static/js/core/csrf.js` + `static/js/core/http.js` | jQuery AJAX wrapper with automatic `X-CSRFToken` and `X-Requested-With: XMLHttpRequest` headers, JSON parsing, and normalized error messages |
| `useVuelidate` + `toError.ts` | `static/js/core/validation.js` + `static/js/authentication/auth-validation.js` | Pure JS client-side pre-submit validation + inline error clearing/rendering; Django backend remains authoritative |
| `showToast.ts` | `static/js/core/notification.js` | Reusable alert/toast feedback helper for form errors, warnings, and success notices |
| `LoginPage.vue` script / auth composables | `static/js/core/form-utils.js`, `static/js/authentication/password-toggle.js`, `static/js/authentication/login.js` | Modular JS functions initialized on DOM ready via jQuery |
| `stores/session.ts` + `useRefreshToken.ts` | Existing Django `SessionMiddleware` + `AuthenticationMiddleware` | Server-side session cookies remain source of truth; no JWT tokens stored in browser JS |
| `router.beforeEach` role routing | Backend `resolve_post_login_redirect()` + `@login_required` + `accessible_organizations()` | Authorization and role-based portal/dashboard resolution remain strictly on Django backend |

---

## 5. Patterns Adopted vs. Not Adopted

### Adopted Patterns
1. **Composable UI Primitives**: Splitting button, text input, password input, checkbox, alert, loading spinner, and field error into dedicated, parameterized partials (`templates/components/common/`).
2. **Split Auth Layout Shell**: Two-column authentication shell (`auth_base.html`) separating left branding/value panel (`auth_brand_panel.html`) from right form panel.
3. **Centralized HTTP & Error Normalization**: A single `BiznexHttp` module (`core/http.js`) integrating CSRF (`core/csrf.js`), loading state callbacks, and consistent server error extraction.
4. **Domain-Separated Behavior Modules**: Separating password visibility (`password-toggle.js`), validation (`validation.js`, `auth-validation.js`), form state (`form-utils.js`), notifications (`notification.js`), and login orchestration (`login.js`).

### Not Adopted (and Why)
1. **Vue 3 SFCs, Pinia, Vue Router, Vite, PrimeVue**: BIZNEX uses server-rendered Django Templates with Tailwind CDN and jQuery; introducing an SPA toolchain violates the BIZNEX stack constraints.
2. **Client-Side JWT Storage (`session.token` in localStorage) & `useRefreshToken`**: Web BIZNEX uses HTTP-only Django session cookies and CSRF tokens, which are safer and already built into `apps/accounts/views.py`. `/api/v1/auth/` Simple JWT endpoints remain untouched for API/mobile consumers.
3. **Frontend Role Inspection for Redirect Decisions**: HTP reads `data.roles` in `LoginPage.vue` to choose `/admin` vs `/`. In BIZNEX, role determination and redirect targets are resolved exclusively on the Django backend.
