# BMC (Formerly BIZNEX) – Complete Existing Project Audit

**Audit Date:** December 16, 2026  
**Target Transformation:** `BIZNEX` → **BMC – Business Master Communion (Unified Business Networking Platform)**  
**Workspace Root:** `/home/sanjaybgx/BIZNEX` (`BIZNEX/` Django project)

---

## 1. Reference Materials Inspected

1. **Official BMC Logo Asset (`media_1797433560813_bd9f398f.png`)**
   - Deep forest-green (`#064E2B` / `#123A17`) rounded rectangle emblem containing bold white `BMC` lettering and uppercase `BUSINESS MASTER COMMUNION` sub-label, with matching `MADURAI` wordmark below on a crisp white background.
   - Purpose: Primary visual brand mark for navigation headers, authentication branding panels, public portals, emails, and favicon/manifest assets.
2. **BMC Promotional Branding Graphic (`media_1797433552663_ad7b35d1.jpg`)**
   - White canvas featuring the `BMC – BUSINESS MASTER COMMUNION` wordmark, ascending 3-bar gold chart + upward gold arrow graphic, deep forest-green angled accent ribbons, bright gold (`#D4A017`) callout banners, and Madurai chapter footer pill.
   - Purpose: Visual palette & accent hierarchy validation (Dark Green + Light Green + White + selective Gold highlights).
3. **Existing BIZNEX Dashboard Screenshot (`media_1797433539843_832098f7.jpg`)**
   - Shows the current authenticated application shell: collapsible left sidebar (`Dashboard`, `NETWORK`, `OPERATIONS`, `REPORTS`, `MY WORKSPACE`, bottom `Logout`), top utility bar (search input, theme toggle, notification badge, profile dropdown), dashboard header (`BUSINESS NETWORK PERFORMANCE`, AI quick action, `+ Create referral`), interactive period/metric analytics, KPI cards, and floating AI button.
4. **Workspace Project Documents**
   - [BIZNEX Project Guide](file:///home/sanjaybgx/BIZNEX/BIZNEX%20Project%20Guide): Multi-tenant SaaS specification targeting responsive Django web app first and future Flutter Android/iOS apps over `/api/v1/`.
   - [README.md](file:///home/sanjaybgx/BIZNEX/BIZNEX/README.md): Local setup, `docs/seed_demo.py` Madurai chapter demo flow, SMTP console fallback notes.
   - [THEME_DESIGN_SYSTEM.md](file:///home/sanjaybgx/BIZNEX/BIZNEX/THEME_DESIGN_SYSTEM.md): Documents semantic CSS tokens (`design-system.css`), light/dark/system theme switching, and 6 accent palettes.
   - [API_DOCUMENTATION.md](file:///home/sanjaybgx/BIZNEX/BIZNEX/API_DOCUMENTATION.md) & [MOBILE_APP_ROADMAP.md](file:///home/sanjaybgx/BIZNEX/BIZNEX/MOBILE_APP_ROADMAP.md): SimpleJWT (`/api/v1/`) resource contracts, throttling, and Flutter readiness notes.
   - [REFERENCE_ARCHITECTURE_ANALYSIS.md](file:///home/sanjaybgx/BIZNEX/BIZNEX/REFERENCE_ARCHITECTURE_ANALYSIS.md), [BIZNEX_COMPONENT_ARCHITECTURE.md](file:///home/sanjaybgx/BIZNEX/BIZNEX/BIZNEX_COMPONENT_ARCHITECTURE.md), [BIZNEX_AUTHENTICATION_FLOW.md](file:///home/sanjaybgx/BIZNEX/BIZNEX/BIZNEX_AUTHENTICATION_FLOW.md): Documented adaptation of reusable UI partials and modular `Biznex.*` JS utilities (`core/*`, `authentication/*`) translated into Django + jQuery.

---

## 2. Technology Stack & Core Architecture Summary

- **Backend:** Python 3.12 (`venv/`), Django 5.2 (`config/settings.py`), Django REST Framework 3.16+, SimpleJWT (token rotation + `token_blacklist`), `django-environ`, `Pillow`, `psycopg`.
- **Database:** SQLite (`BIZNEX/db.sqlite3`) by default; PostgreSQL supported via `DATABASE_URL`.
- **Installed Apps (`config/settings.py`):** `apps.api`, `apps.accounts`, `apps.organizations`, `apps.members`, `apps.referrals`, `apps.crm`, `apps.meetings`, `apps.events`, `apps.notifications`, `apps.dashboard`, `apps.ai_assistant`.
- **Middleware:** Django `SecurityMiddleware`, `SessionMiddleware`, `CommonMiddleware`, `CsrfViewMiddleware`, `AuthenticationMiddleware`, `MessageMiddleware`, `XFrameOptionsMiddleware`.
- **Authentication & Roles:**
  - Built-in `django.contrib.auth.models.User` (`ModelBackend`, case-sensitive username + backend unique-email lookup in `apps/accounts/views.py`).
  - `accounts.UserProfile` (`ROLE_CHOICES`: `super_admin`, `organization_admin`, `chapter_leader`, `business_owner`, `employee`, `customer`, `business_partner`, `visitor`; `theme_mode`, `accent`, `avatar`, `share_contact`).
  - `organizations.OrganizationMembership` (`ROLE_CHOICES`: `admin`, `leader`, `owner`, `employee`, `customer`, `partner`, `visitor`; `unique_together = ('organization', 'user')`).
- **Frontend:** Django Templates + Bootstrap 5.3.3 CDN + Bootstrap Icons 1.11.3 CDN + Tailwind CSS CDN + custom CSS (`style.css`, `responsive.css`, `theme-emerald-gold.css`, `premium.css`, `design-system.css`, `dashboard.css`) + jQuery 3.7.1 CDN + modular vanilla/jQuery JS.

---

## 3. Complete Module-to-Code Mapping

### A. Public & Authentication (`apps.accounts`, `apps.dashboard.landing`)

| Page / Endpoint | URL | Django View | Template | Models | Permissions | Status & Notes |
|---|---|---|---|---|---|---|
| Landing Page | `/` | `dashboard.views.landing` | `landing.html` | — | Public (redirects auth users to `dashboard`) | Working; heavily hardcoded `BIZNEX` strings & `biznex-*` Tailwind classes |
| Sign In | `/auth/login/` | `accounts.views.login_view` | `pages/authentication/login.html` (+ `auth_base.html`, `login_form.html`, `register_form.html`) | `User`, `UserProfile`, `OrganizationMembership` | Public (CSRF + AJAX JSON + standard POST) | Working; uses all reusable `components/common/*` & `core/*` + `authentication/*` JS |
| Register | `/auth/register/` | `accounts.views.register` | `pages/authentication/register.html` | `User`, `UserProfile` | Public (enforces `AUTH_PASSWORD_VALIDATORS`) | Working |
| Logout | `/auth/logout/` | `accounts.views.logout_view` | Redirect `/` | `UserProfile` | `@login_required`, `@require_POST` | Working |
| Password Reset Request | `/auth/password-reset/` | `auth_views.PasswordResetView` | `pages/authentication/forgot_password.html` (`forgot_password_form.html`) | `User` | Public; non-enumerating redirect | Working (console email backend locally) |
| Password Reset Done | `/auth/password-reset/done/` | `auth_views.PasswordResetDoneView` | `pages/authentication/password_reset_done.html` | — | Public | Working |
| Password Reset Confirm | `/auth/reset/<uidb64>/<token>/` | `auth_views.PasswordResetConfirmView` | `pages/authentication/password_reset_confirm.html` | `User` | Valid token | Working; client validation wired |
| Password Reset Complete | `/auth/reset/done/` | `auth_views.PasswordResetCompleteView` | `pages/authentication/password_reset_complete.html` | — | Public | Working |
| User Profile | `/auth/profile/` | `accounts.views.profile` | `accounts/profile.html` | `User`, `UserProfile` | `@login_required` | Working; missing password change / avatar upload / GAINS links |
| Save Theme Preference | `/auth/theme-preference/` | `accounts.views.save_theme_preference` | JSON response | `UserProfile` | `@login_required`, `@require_POST` | Working; persists `theme_mode` & `accent` + cookie |

*Legacy unused templates detected:* `templates/accounts/auth_experience.html`, `login.html`, `register.html`, `password_reset.html`, `password_reset_done.html`, `password_reset_confirm.html`, `password_reset_complete.html` (zero references).

### B. Dashboard, Directory, Visitors, Reports & Settings (`apps.dashboard`)

| Page / Endpoint | URL | Django View | Template | Models | Permissions | Status & Notes |
|---|---|---|---|---|---|---|
| Home Dashboard | `/dashboard/` | `dashboard.views.dashboard` | `dashboard/dashboard.html` | `Referral`, `Lead`, `Meeting`, `Event`, `Visitor`, `Organization`, `MemberProfile`, `BusinessProfile` | `@login_required`; role-scoped in `services.py` | Working; shows `TYFCB` & `CEUs` as unsupported; embeds `<link dashboard.css>` in `<body>`; `BIZNEX` text |
| Dashboard Stats API | `/api/dashboard-stats/` | `dashboard.views.dashboard_stats` | JSON (`build_dashboard_payload`) | Same as above | `@login_required`; `?period=6m\|12m\|lifetime` | Working; chart trend & KPI cards |
| Business Directory | `/directory/` | `dashboard.views.business_directory` | `dashboard/directory.html` | `MemberProfile`, `BusinessCategory`, `Organization` | `@login_required`; `accessible_organizations` + `active` | Working (`?q=`, `?category=`); missing `?organization=` filter & link to Send Referral/1-to-1 |
| Visitors Workspace | `/visitors/` | `dashboard.views.visitors` | `dashboard/visitors.html` | `Visitor`, `Event`, `Organization` | `@login_required`; `accessible_organizations` | Partial: no pagination, missing invite/confirm/convert workflow |
| Reports & Insights | `/reports/` | `dashboard.views.reports` | `dashboard/reports.html` | `Referral`, `Meeting`, `Lead`, `Organization` | `@login_required`; **Issue:** org-wide totals shown to regular members | Partial: lacks date/period filters, visitor/attendance/closed-business/CEU reports, and uses Python loop sum for revenue |
| Settings | `/settings/` | `dashboard.views.settings` | `dashboard/settings.html` | `UserProfile`, `Organization` | `@login_required` | Partial: appearance/accents & org badges only; lacks password change, notification prefs, admin role/audit management |

### C. Organizations, Network & Chapter Operations (`apps.organizations`)

| Page / Endpoint | URL | Django View | Template | Models | Permissions | Status & Notes |
|---|---|---|---|---|---|---|
| Organizations List | `/organizations/` | `organizations.views.organization_list` | `organizations/list.html` | `Organization`, `OrganizationMembership` | `@login_required`; `accessible_organizations` | Working; no org edit/delete or member management UI |
| Create Organization | `/organizations/create/` | `organizations.views.organization_create` | `organizations/form.html` | `Organization`, `OrganizationMembership`, `BusinessCategory` | `@login_required` | Working (creator becomes `admin`) |
| Organization Detail | `/organizations/<pk>/` | `organizations.views.organization_detail` | `organizations/detail.html` | `Organization`, `OrganizationMembership`, `AuditLog` | `get_authorized_organization` (**Bug:** missing `is_active=True` check) | Working; `BusinessProfile` & `AuditLog` lack dedicated UI |
| Network Groups & Detail | `/organizations/groups/`, `<pk>/`, `membership/<action>/`, `delete/` | `network_views.network_groups`, `network_group_detail`, `network_group_join`, `network_group_delete`, `network_group_image` | `organizations/network_groups.html`, `network_group_detail.html` | `NetworkGroup` | `accessible_organizations` (**Bug:** `network_group_join` skips superuser; duplicate name raises `IntegrityError` 500) | Partial: lacks group posts/comments/reactions feed |
| Connections | `/organizations/connections/`, `<pk>/<action>/` | `network_views.network_connections`, `connection_update` | `organizations/network_connections.html` | `MemberConnection`, `Notification` | `accessible_organizations` | Working |
| Testimonials | `/organizations/testimonials/`, `<pk>/delete/` | `network_views.network_testimonials`, `testimonial_delete` | `organizations/network_testimonials.html` | `MemberTestimonial`, `MemberProfile` | `accessible_organizations` | Working; no edit view |
| Picture Gallery | `/organizations/gallery/`, `image/<pk>/`, `delete/` | `network_views.network_gallery`, `network_gallery_image`, `gallery_photo_delete` | `organizations/network_gallery.html` | `GalleryPhoto` | `accessible_organizations` (**Issue:** any role incl. `visitor` can upload) | Working |
| Chapter Operations Hub | `/organizations/chapter/` | `network_views.chapter_overview` | `organizations/chapter_operations.html` | Multiple chapter models | `accessible_organizations` | Working; popup JS anchors to sidebar on mobile |
| Chapter Report | `/organizations/chapter/report/` | `network_views.chapter_report` | `organizations/chapter_report.html` | `Referral`, `Lead`, `Meeting`, `Event`, `Visitor` | `accessible_organizations` (`X-BIZNEX-Chapter` header hardcoded) | Working |
| Chapter Goals | `/organizations/chapter/goals/`, `<pk>/update/`, `delete/` | `network_views.chapter_goals`, `chapter_goal_update`, `chapter_goal_delete` | `organizations/chapter_goals.html` | `ChapterGoal` | **Issue:** lacks admin/leader restriction for create/update/delete; manual `current_value` | Working |
| Chapter News | `/organizations/chapter/news/`, `<pk>/delete/` | `network_views.chapter_news`, `chapter_news_delete` | `organizations/chapter_news.html` | `ChapterNews` | **Issue:** lacks admin/leader restriction | Working |
| Chapter Email | `/organizations/chapter/email/` | `network_views.chapter_email` | `organizations/chapter_email.html` | `ChapterEmailCampaign` | **Issue:** lacks admin/leader restriction; swallows send exceptions | Working (console backend locally) |
| Chapter Documents | `/organizations/chapter/documents/`, `download/`, `delete/` | `network_views.chapter_documents`, `chapter_document_download`, `chapter_document_delete` | `organizations/chapter_documents.html` | `ChapterDocument` | **Issue:** lacks admin/leader restriction for upload; `visitor` can download | Working |
| Chapter Messages | `/organizations/chapter/messages/`, `<pk>/` | `network_views.chapter_messages`, `chapter_message_detail` | `organizations/chapter_messages.html`, `chapter_message_detail.html` | `ChapterMessage` | Sender/recipient + org scoped (**Bug:** form recipient list not scoped to selected chapter) | Working; no reply shortcut |

### D. Members (`apps.members`)

| Page / Endpoint | URL | Django View | Template | Models | Permissions | Status & Notes |
|---|---|---|---|---|---|---|
| Members List | `/members/` | `members.views.member_list` | `members/list.html` | `MemberProfile`, `Organization` | `@login_required`; `accessible_organizations` | Working (**Bug:** missing `.distinct()`; no pagination) |
| Member Create / Edit | `/members/add/`, `<pk>/edit/` | `members.views.member_create`, `member_edit` | `members/form.html` | `MemberProfile` | **CRITICAL:** only checks `accessible_organizations` — any member can create profiles for arbitrary users or edit other members' profiles | Needs RBAC fix |
| Member Detail | `/members/<pk>/` | `members.views.member_detail` | `members/detail.html` | `MemberProfile` | `accessible_organizations` | Working; missing availability display & quick action links (Refer / 1-to-1) |
| Member Availability | *(none)* | *(none)* | *(none)* | `MemberAvailability` | — | **Unused model** (used only by AI Assistant read check; no member UI) |

### E. Referrals, CRM & Business Activities (`apps.referrals`, `apps.crm`)

| Page / Endpoint | URL | Django View | Template | Models | Permissions | Status & Notes |
|---|---|---|---|---|---|---|
| Referrals List | `/referrals/` | `referrals.views.referral_list` | `referrals/list.html` | `Referral` | `sender \| recipient \| assigned_member` in `accessible_organizations` | Working; no pagination; no closed-business value |
| Referral Create | `/referrals/create/` | `referrals.views.referral_create` | `referrals/form.html` | `Referral`, `ReferralStatusHistory`, `Notification` | `accessible_organizations` | **Bugs:** duplicate form initialization; `recipient`/`assigned_member` cross-org leak; self-referral allowed |
| Referral Detail | `/referrals/<pk>/` | `referrals.views.referral_detail` | `referrals/detail.html` | `Referral`, `ReferralStatusHistory`, `Notification` | **CRITICAL IDOR:** GET checks only `organization__in=organizations`; any org member can view private referrals. POST notification always targets `sender` and lacks redirect | Needs fix + Lead/Closed Business link |
| CRM Leads List | `/crm/` | `crm.views.lead_list` | `crm/list.html` | `Lead` | `owner \| assigned_to` or org `admin` | Working; 7-column kanban stacks long on mobile; missing pagination |
| CRM Lead Create | `/crm/create/` | `crm.views.lead_create` | `crm/form.html` | `Lead`, `LeadActivity` | `accessible_organizations` | **Bug:** `assigned_to` exposes **all** Django users globally |
| CRM Lead Detail | `/crm/<pk>/` | `crm.views.lead_detail` | `crm/detail.html` | `Lead`, `LeadActivity` | **CRITICAL IDOR:** checks only `organization__in=organizations`; any visitor/member can view & mutate stage | Needs fix + `lead_edit` + Referral origin link |

### F. Meetings, Calendar & Events (`apps.meetings`, `apps.events`)

| Page / Endpoint | URL | Django View | Template | Models | Permissions | Status & Notes |
|---|---|---|---|---|---|---|
| Meetings List | `/meetings/` | `meetings.views.meeting_list` | `meetings/list.html` | `Meeting` | **CRITICAL Auth Bypass:** `?organization=` overwrites creator/participant scoping, exposing private 1-to-1s to any org member | Needs role-aware scoping |
| Meeting Create / Edit / Cancel | `/meetings/create/`, `<pk>/edit/`, `cancel/` | `meeting_create`, `meeting_edit`, `meeting_cancel` | `meetings/form.html` | `Meeting`, `Notification` | `accessible_organizations` | **Bugs:** conflict check blocks unrelated members across entire org; skips conflict if `end_time` is `None`; no `end_time > time` validation |
| Calendar | `/meetings/calendar/` | `meetings.views.meeting_calendar` | `meetings/calendar.html` | `Meeting` | `created_by \| participants` | **Bug:** `calendar.js` Agenda button toggles `.agenda-view` which has no CSS, and initial selected day agenda is blank |
| Events List / Create / Detail | `/events/`, `create/`, `<pk>/` | `events.views.event_list`, `event_create`, `event_detail` | `events/list.html`, `form.html`, `detail.html` | `Event`, `Visitor`, `Notification` | `accessible_organizations` (any role can create events/edit visitors) | Working; missing `event_edit`/`delete` & attendee confirmation/conversion |
| Public Visitor Portal | `/events/register/<uuid:token>/` | `events.views.public_visitor_registration` | `events/public_visitor_registration.html`, `visitor_registration_success.html` | `Event`, `Visitor`, `Notification` | Public (`is_public=True`, today/future) | Working; missing `event.organization.is_active` check; duplicate `(event, email)` allowed |
| Visitor Add / Edit | `/events/visitor/add/`, `visitor/<pk>/edit/` | `events.views.visitor_create`, `visitor_edit` | `events/visitor_form.html` | `Visitor` | `accessible_organizations` | Working; disconnected from invite/confirm/convert lifecycle |

### G. Notifications, AI Assistant & REST API (`apps.notifications`, `apps.ai_assistant`, `apps.api`)

| Page / Endpoint | URL | Django View | Template / Output | Models | Permissions | Status & Notes |
|---|---|---|---|---|---|---|
| Notifications List / Count / Mark | `/notifications/`, `count/`, `mark-all/`, `<pk>/read/` | `notifications.views.*` | `notifications/list.html` / JSON | `Notification` | User-owned (`user=request.user`) | **Bug:** `notification_read` mutates on GET and redirects to unvalidated `notification.link` |
| AI Assistant UI & Actions | `/ai-assistant/`, `send/`, `conversations/new/`, `clear/`, `delete/` | `ai_assistant.views.*` (`services.py`, `action_registry.py`, `llm_client.py`) | `ai_assistant/assistant.html` | `AIConversation`, `AIMessage`, `AIActionLog`, `AIUsageLog` | `owner=request.user`, `accessible_organizations`; rate-limited 30/min | Partial: `.ai-history-item` buttons have no JS click handler; hidden on `<992px`; float AI panel leaves `meetings` branch empty; `permissions.py`/`validators.py` empty; N+1 in `send_message`, `check_member_availability`, `search_meetings` |
| Versioned REST API v1 | `/api/v1/*` | `apps.api.views.*` | DRF JSON (`PageNumberPagination(25)`) | All core business models | JWT (`5m` access / `1d` rotating blacklisted refresh), scoped querysets | Partial: missing `?organization=` on `MeetingViewSet` (documented in `API_DOCUMENTATION.md`), missing `?period=` on `/reports/`, missing endpoints for dashboard analytics, availability, chapter/community operations; `MemberProfileSerializer.status` writable by self; unvalidated int params cause 500 |

---

## 4. Consolidated Findings Summary

### Critical Security & Correctness Issues
1. **Authorization / IDOR Bugs:** `member_create`/`member_edit` (arbitrary user/member profile edits), `referral_detail` GET IDOR, `lead_detail` IDOR, `meeting_list` `?organization=` bypass, `get_authorized_organization` ignoring `is_active=False`, `reports` exposing org-wide financials to regular members, `chapter_*` mutation actions unrestricted for `visitor` role, `MemberProfileSerializer.status` self-editable, `notification_read` unvalidated redirect & GET mutation.
2. **Input / Integrity Bugs:** Non-numeric `?organization=` / `?event=` raising `ValueError` (500); `NetworkGroupForm` missing uniqueness validation causing `IntegrityError` (500); `Meeting` conflict logic checking org-wide instead of shared participants and failing when `end_time` is null; duplicate `ReferralForm` block; `LeadForm.assigned_to` & `ChapterMessageForm.recipient` not scoped to chapter.
3. **N+1 Queries & Python Aggregations:** `send_message`, `check_member_availability`, `search_meetings`, `MeetingSerializer.validate`, `Notification` creation loops (instead of `bulk_create`), Python sums for `won_revenue` in `dashboard.views.reports` & `network_views._chapter_context`.

### Design System, Branding & Frontend Technical Debt
1. **Branding:** `BIZNEX` / `biznex` appears across ~39 templates, 14 static files, 9 backend Python modules, and test/doc files.
2. **Stylesheet Overlap:** 6 CSS files (`style.css`, `responsive.css` duplicate, `theme-emerald-gold.css`, `premium.css`, `design-system.css`, `dashboard.css`) have conflicting `!important` dark-mode (`html.theme-dark` vs `[data-theme="dark"]`) and color rules.
3. **Frontend UX Bugs:** Legacy `templates/accounts/` duplicates; broken Calendar Agenda button & blank initial date panel; inert AI conversation history buttons + hidden mobile history; mispositioned `networkPopup` from `.operations-primary-nav`; non-functional topbar search; missing sidebar active nav blocks; mixed Bootstrap modals / Tailwind modals / `window.confirm()`, and raw `{{ form.as_p }}` forms.

### Missing Functional Scope for BMC Unified Platform
- **Closed Business & TYFCB Tracking** (deal value verification linked cleanly to referrals/leads and reports).
- **Learning Credits (CEUs)** tracking & progress.
- **1-to-1 Structured Notes / Agreed Actions** & **Meeting Attendance / Check-in**.
- **Visitor Lifecycle** (Invite → Confirm → Attend → Follow Up → Convert to Lead/Member, deduplication).
- **Community Feed** (Group Posts, Comments, Reactions) inside `NetworkGroup`.
- **Member Availability** self-service editor & Directory/Member cross-workflow CTAs.
- **Settings** completeness (Password change, Notification preferences, Organization/Audit overview).
- **REST API Parity** for future Flutter integration (`/api/v1/dashboard/`, `/api/v1/availability/`, filters on meetings/visitors/directory/reports).

---

## 5. Phased Implementation Plan (Dependencies & Priorities)

| Phase | Scope & Deliverables | Dependencies | Priority |
|---|---|---|---|
| **Phase 1 (Current)** | Workspace & codebase audit, reference inspection, `BMC_PROJECT_AUDIT.md`, phased plan | None | P0 |
| **Phase 2: Brand & Logo Foundation** | Install official `bmc-logo.png` (+ favicon), create centralized `config/brand.py` + `brand` context processor, preserve backward-compatible routes/API/cookies | Phase 1 | P0 |
| **Phase 3: Centralized BMC Design System** | Establish `--bmc-*` CSS tokens (`#064E2B`, `#65A30D`, `#FFFFFF`, `#D4A017`), Dark Green sidebar, Light/Dark/System themes without flash, eliminate `responsive.css`/dark-mode conflicts, update Tailwind config (`bmc` + alias) | Phase 2 | P0 |
| **Phase 4: Reusable Components & JS Modules** | Extract `layout/` partials (`sidebar`, `header`, `mobile_navigation`), add missing `common/` partials (`modal`, `empty_state`, `pagination`, `search_field`, `badge`, `stat_card`, `data_table`, `select_field`), modularize `core/theme.js` + `core/modal.js`, retire unused `templates/accounts/` legacy auth files, fix Calendar Agenda, AI history/float, popup anchor, and topbar search | Phase 3 | P0 |
| **Phase 5: Security, Permissions & N+1 Fixes** | Fix all audited IDORs, RBAC gaps, cross-org querysets, participant-scoped meeting conflicts, query param parsing, `bulk_create` notifications, DB aggregations | Phase 1 | P0 |
| **Phase 6: Connected Workflows & Additive BMC Models** | Add strictly additive models/fields (`ClosedBusiness` / `LearningCredit` / `GroupPost` & `GroupComment` / `Visitor` invite-confirm-convert / `Meeting` 1-to-1 actions & attendance / `MemberAvailability` UI), connect Member Journey, Referral Lifecycle, Visitor Lifecycle, Chapter Operations, Community, Settings (password change & prefs), Dashboard & Reports, AI tools, and `/api/v1/` Flutter endpoints | Phases 4 & 5 | P1 |
| **Phase 7: Full Rebrand Sweep** | Rebrand all remaining templates, emails, headers (`X-BMC-Chapter`), AI prompts, and user-facing strings to `BMC – Business Master Communion` | Phases 2–6 | P1 |
| **Phase 8: Comprehensive QA, Browser Verification & Docs** | Expand tests across all apps, run full Django suite + `node --check` + `makemigrations --check`, verify Desktop/Tablet/Mobile in Light & Dark modes via Chrome CDP, produce all 9 BMC docs & demo readiness report | Phases 1–7 | P0 |
