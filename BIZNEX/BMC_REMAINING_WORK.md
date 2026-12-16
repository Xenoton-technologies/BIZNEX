# BMC Remaining Work & Production Readiness Checklist

This document summarizes only verified gaps, incomplete component migrations, missing CRUD actions, and deployment requirements observed during the post-implementation audit. **No source edits were made during this audit.**

---

## 1. Critical Blockers Before Production Deployment (`manage.py check --deploy`)

1. **Production Security Settings (`config/settings.py` & `.env`):**
   - Set `DJANGO_DEBUG=False` and configure a cryptographically random 50+ character `DJANGO_SECRET_KEY`.
   - Enable `SECURE_HSTS_SECONDS`, `SECURE_SSL_REDIRECT=True`, `SESSION_COOKIE_SECURE=True`, and `CSRF_COOKIE_SECURE=True` behind HTTPS.
2. **External Service Credentials:**
   - **SMTP Email:** Replace `console.EmailBackend` with `django.core.mail.backends.smtp.EmailBackend` + SMTP credentials, and update `DEFAULT_FROM_EMAIL` (`noreply@biznex.local` in `.env.example` should become `noreply@bmc.local` or production domain).
   - **AI Provider:** Configure `AI_ENABLED=True`, `AI_API_KEY`, `AI_MODEL` (or keep explicit `AI_DEMO_MODE=False` / graceful disabled state).
3. **Production Database & Media:** Switch from local `db.sqlite3` to PostgreSQL via `DATABASE_URL` and configure persistent media storage (`media/network-groups/3` legacy DB row currently points to a missing image file on disk).

---

## 2. Repository Hygiene & Git Cleanup Needed Before Commit

- **Root & Project Status (`git status`):**
  - `BIZNEX/db.sqlite3` shows local modifications; inspect before committing (keep `.sqlite3` ignored rather than committing live data changes).
  - Both outer `venv/` and nested `BIZNEX/venv/` exist on disk; untracked root `package-lock.json` remains in `/home/sanjaybgx/BIZNEX/`.
  - All recent BMC changes (code, migrations `0002`–`0005`, templates, CSS/JS, logo assets, docs) sit uncommitted on `BMS_App`.

---

## 3. Functional & UX Gaps Identified

1. **Profile Edit UX (`apps/accounts/views.py` & `templates/accounts/profile.html`):**
   - `profile()` returns `200 OK` directly after POST instead of redirecting (`302` PRG), causing reload re-submission prompts.
   - `UserProfile.avatar` is included in Dashboard's **Profile Optimization** score (`Profile photo`), yet `/auth/profile/` has no file upload input for `avatar`.
2. **Web CRUD Gaps:**
   - Missing delete or edit views on Web UI (available only on API or omitted): `Organization` delete, `Referral` edit/delete, `Lead` delete, `Event` edit/delete, `MemberProfile` delete, `MemberAvailability` edit/delete slot UI, `Notification` delete.
3. **Module Page Titles:**
   - `crm/*`, `events/*`, `referrals/{list,detail,form}`, `organizations/{list,detail,form}`, `members/{list,detail,form}`, and `meetings/calendar.html` omit `{% block title %}`, rendering generic site titles instead of descriptive page titles.

---

## 4. Component & Frontend Cleanup Needed

1. **Adopt or Remove Unused Common Components:**
   - `templates/components/common/search_field.html` (`0` uses) and `templates/components/common/select_field.html` (`0` uses) are unused; either integrate them across filter/search pages (`members/list.html`, `directory.html`, `referrals/list.html`, `crm/list.html`) or remove dead partials.
2. **Consolidate Duplication:**
   - Merge `templates/organizations/_pagination.html` query-preserving logic into `components/common/pagination.html`.
   - Migrate `organizations/network_groups.html` inline `.modal` (`#addGroupModal`) and auth legal modal toward shared modal tooling.
   - Extract inline `<script>` validation in `accounts/profile.html` (`L109-133`) and `meetings/form.html` into modular `static/js/` modules.
   - Remove or integrate unreferenced `static/css/responsive.css` (`483` bytes).
3. **Internal Brand Identifier Cleanup (Low Risk / Non-Breaking):**
   - Gradually rename internal compatibility aliases (`window.Biznex` → `window.BMC` with alias, `#biznexLegalModal`, `#biznexDashboardRoot`, `.biznex-dashboard`, `biznex_accent`, Tailwind `biznex-*`) once safe across external bookmarks/scripts.

---

## 5. Planned Product Scope Not Yet Built

- Public unauthenticated business discovery & customer enquiry/appointment portal (`BIZNEX Project Guide` Section 7).
- SaaS subscription plans, billing, and background Celery + Redis job queues.
- Native Flutter Android/iOS apps consuming `/api/v1/`.
