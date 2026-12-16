# BIZNEX Component & JavaScript Architecture

## 1. Overview

BIZNEX adapts the composable UI and service-layer separation from the reference project into server-rendered **Django Templates + Tailwind CSS + jQuery/JavaScript** modules without introducing Node.js build pipelines or SPA frameworks.

---

## 2. Django Template Component Hierarchy

```text
templates/
├── base.html                                  # Global app shell, Tailwind CDN config, theme tokens, jQuery
├── base/
│   └── auth_base.html                         # Two-column authentication shell + legal modal + auth JS stack
├── components/
│   ├── common/
│   │   ├── alert.html                         # Banner alerts (error, success, warning, info)
│   │   ├── button.html                        # Primary/secondary/ghost buttons & links with spinner slot
│   │   ├── checkbox.html                      # Styled accessible checkbox + label
│   │   ├── form_error.html                    # Standardized inline field error feedback
│   │   ├── input_field.html                   # Label + icon + input + hint + form_error composition
│   │   ├── loading.html                       # Reusable SVG spinner indicator
│   │   └── password_field.html                # Input composition + accessible eye visibility toggle
│   └── authentication/
│       ├── auth_brand_panel.html              # BIZNEX left panel (logo, headline, visual card, notice, Terms/Privacy)
│       ├── login_form.html                    # Reusable login form partial
│       ├── register_form.html                 # Reusable registration form partial
│       └── forgot_password_form.html          # Reusable password reset request form partial
└── pages/
    └── authentication/
        ├── login.html                         # /auth/login/ page
        ├── register.html                      # /auth/register/ page
        ├── forgot_password.html               # /auth/password-reset/ page
        ├── password_reset_done.html           # /auth/password-reset/done/ page
        ├── password_reset_confirm.html        # /auth/reset/<uidb64>/<token>/ page
        └── password_reset_complete.html       # /auth/reset/done/ page
```

---

## 3. Common Component Contracts

| Partial | Key Parameters | Used By |
|---|---|---|
| `components/common/button.html` | `id`, `type`, `label`, `loading_label`, `variant`, `size`, `full_width`, `icon`, `href`, `disabled`, `extra_class` | `login_form.html`, `register_form.html`, `forgot_password_form.html`, `password_reset_*.html` |
| `components/common/input_field.html` | `id`, `name`, `label`, `type`, `value`, `placeholder`, `autocomplete`, `icon`, `required`, `disabled`, `readonly`, `hint`, `error` | `login_form.html`, `register_form.html`, `forgot_password_form.html` |
| `components/common/password_field.html` | `id`, `name`, `label`, `placeholder`, `autocomplete`, `icon`, `required`, `disabled`, `hint`, `error`, `show_toggle` | `login_form.html`, `register_form.html`, `password_reset_confirm.html` |
| `components/common/checkbox.html` | `id`, `name`, `label`, `checked`, `value`, `wrapper_class` | `login_form.html` (`Remember me`) |
| `components/common/alert.html` | `id`, `type`, `message`, `dismissible`, `extra_class` | `login_form.html`, `register_form.html`, `forgot_password_form.html`, `password_reset_confirm.html` |
| `components/common/loading.html` | `id`, `size`, `label`, `hidden`, `data_attr`, `extra_class` | `button.html` (`data-btn-spinner`) |
| `components/common/form_error.html` | `id`, `for_field`, `error`, `extra_class` | `input_field.html`, `password_field.html` |

---

## 4. Reusable JavaScript Modules (`window.Biznex`)

```text
static/js/
├── core/
│   ├── csrf.js                # Extracts CSRF token from form input / DOM / cookie
│   ├── notification.js        # Updates alert components safely via .text() and dismiss handlers
│   ├── http.js                # jQuery AJAX wrapper with CSRF, X-Requested-With, loading hooks, error normalization
│   ├── validation.js          # Pure rule validators (isRequired, isEmail, isValidUsername, minLength, matches, validateFields)
│   └── form-utils.js          # Button loading toggles and inline field error show/clear/server-error mapping
└── authentication/
    ├── password-toggle.js     # Delegated show/hide password toggle with ARIA state updates
    ├── auth-validation.js     # Login, register, and forgot-password field validation rules + live error clearing
    └── login.js               # Orchestrates login AJAX submission, mode switching, legal modal, and submit loading states
```

### Architectural Rules Enforced
- **Zero business or authorization logic in JS**: Client validation only improves UX before submission; Django `AuthenticationForm`, `RegistrationForm`, and `PasswordResetForm` validate authoritatively on the server.
- **No XSS in dynamic UI updates**: All alert and field-error messages use jQuery `.text()`.
- **Progressive enhancement**: All `<form>` tags retain valid `action` and `method="post"` attributes so standard non-AJAX form POSTs continue to work seamlessly.
