# BMC Component Usage Audit

**Audit Scope:** All `80` template files (`templates/**/*.html`, `*.txt`), `6` CSS files, and `14` JS files under `BIZNEX/`.

---

## 1. Reusable Components Inventory & Usage Counts

| Component File | Include Count | Included By | Status |
| :--- | :---: | :--- | :--- |
| `components/layout/sidebar.html` | 1 | `base.html` | Active |
| `components/layout/header.html` | 1 | `base.html` | Active |
| `components/authentication/auth_brand_panel.html` | 1 | `base/auth_base.html` | Active |
| `components/authentication/login_form.html` | 2 | `pages/authentication/login.html`, `register.html` | Active |
| `components/authentication/register_form.html` | 2 | `pages/authentication/login.html`, `register.html` | Active |
| `components/authentication/forgot_password_form.html` | 1 | `pages/authentication/forgot_password.html` | Active |
| `components/common/button.html` | 7 | All `components/authentication/*` forms + `pages/authentication/password_*` | Active (Auth only) |
| `components/common/input_field.html` | 3 | `forgot_password_form.html`, `login_form.html`, `register_form.html` | Active (Auth only) |
| `components/common/password_field.html` | 4 | `login_form.html`, `register_form.html`, `password_change.html`, `password_reset_confirm.html` | Active |
| `components/common/checkbox.html` | 1 | `login_form.html` | Active |
| `components/common/alert.html` | 5 | Auth forms, `password_change.html`, `password_reset_confirm.html` | Active |
| `components/common/loading.html` | 1 | `components/common/button.html` | Active |
| `components/common/form_error.html` | 3 | `input_field.html`, `password_field.html`, `select_field.html` | Active |
| `components/common/modal.html` | 1 | `base.html` | Active (`#bmcConfirmModal`) |
| `components/common/badge.html` | 6 | `dashboard/visitors.html`, `members/{availability,detail,learning_credits}.html`, `referrals/{closed_business,detail}.html` | Active |
| `components/common/empty_state.html` | 5 | `dashboard/reports.html`, `members/{availability,learning_credits}.html`, `organizations/audit_logs.html`, `referrals/closed_business.html` | Active |
| `components/common/pagination.html` | 6 | `meetings/list.html`, `members/{list,learning_credits}.html`, `organizations/audit_logs.html`, `referrals/{list,closed_business}.html` | Active |
| `components/common/search_field.html` | **0** | None | **UNUSED** |
| `components/common/select_field.html` | **0** | None | **UNUSED** |

---

## 2. Page-to-Component Usage Matrix & Duplication Findings

- **Fully Composed Using Shared Components:** All `7` templates in `pages/authentication/` + `components/authentication/` reuse `button.html`, `input_field.html`, `password_field.html`, `checkbox.html`, `alert.html`, and `loading.html` with zero raw inline auth buttons/inputs (except the hidden CSRF token).
- **Partially Migrated Operational Pages:** `meetings/list.html`, `members/{list,detail,availability,learning_credits}.html`, `referrals/{list,detail,closed_business}.html`, `dashboard/{visitors,reports}.html`, and `organizations/audit_logs.html` use `badge.html`, `empty_state.html`, and `pagination.html`, while still using raw HTML `<button>`, `<select>`, and inline `{{ form.as_p }}` / `{% for field in form %}`.
- **Duplicated Pagination Partial:** `templates/organizations/_pagination.html` is a second pagination partial used by `network_connections.html`, `network_gallery.html`, `network_groups.html`, and `network_testimonials.html` (because it preserves `?q=`, `?type=`, `&my_groups=1` query filters), while `components/common/pagination.html` handles generic `?page=` links.
- **Inline Modal Duplication:**
  - `templates/organizations/network_groups.html` (`L38`) embeds an inline Bootstrap `.modal` (`#addGroupModal`).
  - `templates/base/auth_base.html` (`L35-65`) defines `#biznexLegalModal` inline rather than sharing `components/common/modal.html`.
- **Inline JavaScript / Unreferenced CSS:**
  - `static/css/responsive.css` (`483` bytes) exists on disk with `0` `<link>` references in any template.
  - `accounts/profile.html` (`L109-133`), `meetings/form.html` (`L8-92`), and `dashboard/settings.html` contain inline `<script>` blocks.
  - Core JS modules (`static/js/core/{csrf,http,form-utils,validation,notification}.js`) and `static/js/authentication/*` are still namespaced under `window.Biznex` (also referenced by `pages/authentication/password_change.html`), alongside new `window.BmcModal` (`core/modal.js`) and `window.BmcTheme` (`core/theme.js`).
