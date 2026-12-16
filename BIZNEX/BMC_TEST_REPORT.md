# BMC Test Report

**Verification Date:** December 16, 2026  
**Workspace:** `/home/sanjaybgx/BIZNEX/BIZNEX`

---

## 1. Automated Verification Results (Latest Post-Edit Run)

| Check | Command | Outcome | Notes |
| :--- | :--- | :--- | :--- |
| **JavaScript Syntax Check** | `for f in static/js/*.js static/js/core/*.js static/js/authentication/*.js; do node --check "$f"; done` | **Passed** | Exit code `0` across all core, auth, dashboard, calendar, notification, AI, and layout JS modules |
| **Django System Check** | `manage.py check` | **Passed** | `System check identified no issues (0 silenced).` |
| **Migration Drift Check** | `manage.py makemigrations --check --dry-run` | **Passed** | `No changes detected` |
| **Full Django Test Suite** | `manage.py test -v 2` | **Passed (85/85 OK)** | Ran 85 tests in `346.225s`; 0 failures, 0 errors, 0 skipped |
| **Template Rebrand Check** | `grep -rn "BIZNEX" templates/ \| grep -v "biznex"` | **Passed** | Zero visible `BIZNEX` product brand strings remain in user-facing templates |

### Test Coverage Breakdown (`85` Tests Passing)

- `apps.accounts` (`22` tests): Login presentation, reuse of `components/common/*` + `core/*` JS, standard & AJAX CSRF login, email/username authentication, case sensitivity & inactive accounts, remember-me expiry, logout invalidation, registration validation, password reset & role isolation (`super_admin`, `organization_admin`, `chapter_leader`, `business_owner`, `member`).
- `apps.dashboard` (`5` tests): Greeting layout, `6m`/`12m`/`lifetime` period filters, real `ClosedBusinessRecord` (`TYFCB`) & `LearningCredit` (`CEUs`) + configured `Organization.currency_code` aggregation, profile optimization calculation & empty states, upcoming meetings/events limits & cancelled exclusion, multi-role isolation.
- `apps.api` (`11` tests): JWT login/refresh/blacklist logout, org-scoped CRUD, member directory search, theme preference persistence, meeting conflict/notification creation, mobile nav assertions, and `/api/v1/dashboard/`, `/api/v1/availability/`, `/api/v1/closed-business/`, `/api/v1/learning-credits/` endpoints.
- `apps.organizations` (`19` tests): Chapter isolation, group creation/join/leave, `GroupPost` / `GroupComment` / likes community feed, organization editing, audit log visibility isolation, missing group image `404` handling, connections, testimonials, gallery/documents upload & protected serving, chapter goals/news/emails/messages.
- `apps.ai_assistant` (`11` tests): Permission-scoped AI member search, explicit availability checks, referral & meeting confirmation/cancellation flows, missing API key fallback message, sidebar routes.
- `apps.events` (`4` tests): Event picker widgets, public portal honeypot + IP rate limit (`429`), case-insensitive duplicate email protection, verified visitor-to-CRM lead conversion.
- `apps.members` (`2` tests): Member create/edit flow, peer edit restriction (`403`), `MemberAvailability` slot creation, and `LearningCredit` (`CEUs`) admin approval enforcement.
- `apps.meetings` (`3` tests): Native date/time picker widgets, `?date=` prefill, parallel 1-to-1s for distinct participants, `?organization=` private meeting isolation, and `MeetingAttendance` check-in.
- `apps.referrals` (`2` tests): Referral detail IDOR protection (`403` same-org uninvolved / `404` foreign org), closed business (`TYFCB`) creation & admin-only approval.
- `apps.crm` (`2` tests): Lead detail peer isolation (`403`) & cross-organization assignment rejection.
- `apps.notifications` (`2` tests): Authenticated count JSON & unauthenticated `401` JSON guard.

---

## 2. Live Browser Verification (Headless Google Chrome CDP)

Verified against an isolated verification copy of the database across `1440×900` (Desktop), `768×1024` (Tablet), and `390×844` (Mobile) in both Light and Dark themes (`0` JS console errors, `0` horizontal overflow):

- **Verified Routes (`200 OK`):** `/`, `/auth/login/`, `/dashboard/`, `/directory/`, `/referrals/`, `/referrals/closed-business/`, `/crm/`, `/meetings/calendar/`, `/visitors/`, `/organizations/chapter/`, `/organizations/groups/`, `/members/availability/`, `/members/learning-credits/`, `/organizations/audit/`, `/ai-assistant/`, `/settings/`.
- **Visual & Functional Fixes Confirmed via Browser Inspection:**
  1. Fixed Light Mode global anchor specificity rule (`:where(...)` in `static/css/design-system.css`) so sidebar links render in crisp off-white (`rgba(240, 249, 243, 0.9)`) over the dark-green sidebar and login legal links render cleanly white.
  2. Fixed missing image file handling in `_serve_private_image` (`apps/organizations/network_views.py`) so missing stored media returns `404` rather than `500` (regression test added & verified).
  3. Applied clean transparent flex styling to `.topbar-search input` (with `@media(max-width:575px)` hiding below small mobile breakpoint) in `static/css/design-system.css` right before the final `85/85` test pass.
