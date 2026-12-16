# BMC Workflow & Browser Test Results

**Verification Environment:**  
- **Isolated E2E Workflows:** Executed against a disposable copy of `BIZNEX/db.sqlite3` via `scratch/audit_workflows.py` (using Django `Client(enforce_csrf_checks=True)` & DRF `APIClient`; zero changes written back to `BIZNEX/db.sqlite3`).  
- **Automated Test Suite Baseline:** `manage.py test -v 2` ran `85` tests on the exact current codebase (`85/85 OK`, `0` failures/errors/skipped).  
- **Browser Audit:** Headless Google Chrome CDP (`google-chrome --headless=new`) across `1440×900` Desktop (Light & Dark), `768×1024` Tablet (Light), and `390×844` Mobile (Light).

---

## 1. 15 End-to-End Workflows + Security Checks (`audit_workflows.py`)

| Workflow Tested | Status | Verified Behavior & Evidence |
| :--- | :--- | :--- |
| **1. Member login, profile, password reset/change, CSRF & logout** | **PASS** | Unauthenticated `POST /auth/login/` without CSRF returned `403`. Invalid password & `is_active=False` account denied session. Unique-email login + `remember_me` set session expiry `> 1 day` and redirected to `/dashboard/`. `/auth/profile/` persisted updated fields & `theme_mode='dark'` (`200 OK` in-place). `/auth/password-change/` rotated password (`302` to `/auth/password-change/done/`) and rotated `SESSION_HASH`. `/auth/password-reset/` returned non-enumerating `302`. `/auth/logout/` cleared `_auth_user_id`. |
| **2. Member directory search** | **PASS** | `GET /directory/?q=Meera%20Design` returned matching chapter business while excluding `BMC Audit Beta`. |
| **3–4. Referral creation, acceptance, follow-up & outcome** | **PASS** | Created `Referral #5`, updated `accepted` → `converted` via `POST /referrals/<pk>/`, verifying `ReferralStatusHistory.count() == 3`. |
| **5. Closed business (TYFCB) submission & approval** | **PASS** | Submitted `INR 125000.00` `ClosedBusinessRecord #1` (`status='pending'`) and approved via `POST /referrals/closed-business/1/approve/` as org admin. |
| **6–7. 1-to-1 meeting scheduling, action items & attendance** | **PASS** | Scheduled `Meeting #6` with `action_items` and recorded peer `MeetingAttendance(status='attended')` via `POST /meetings/6/attendance/`. |
| **8–9. Visitor invitation, public registration, attendance & lead conversion** | **PASS** | Public guest registered via `/events/register/<token>/`, admin updated `confirmation_status='confirmed'` & `attended=True`, and `POST /events/visitor/2/convert-lead/` created CRM `Lead #3` + link. |
| **10. Learning credit (CEU) submission & approval** | **PASS** | Submitted `3.50` CEUs (`status='pending'`) and approved via `POST /members/learning-credits/1/approve/`. |
| **11. Group posts & comments** | **PASS** | Created `GroupPost #1` (`action='create_post'`) and peer `GroupComment` (`action='add_comment'`) inside `Audit Founders Group`. |
| **12–13. Dashboard metric updates & reports** | **PASS** | `/api/dashboard-stats/?period=6m` & `lifetime` returned real `tyfcb_given=125000.0`, `ceus_total=3.5`, `currency_code='INR'`; `GET /reports/` returned `200 OK`. |
| **14. Notifications & redirect safety** | **PASS** | Unauthenticated `GET /notifications/count/` returned `401` JSON (`authenticated: false`). Authenticated member saw unread count `3`. Notification with unsafe `https://evil.example.com/` link redirected safely to `/notifications/`. |
| **15. Organization isolation, IDOR & API auth** | **PASS** | Cross-org access to `/organizations/<org_a>/` → `403`, `/referrals/<ref>/` → `404`, `/api/v1/organizations/<org_a>/` → `404`. Same-org uninvolved peer on `/crm/<lead>/` → `403`. Unauthenticated `/api/v1/dashboard/` & `/api/v1/organizations/` → `401`. |

---

## 2. Live Headless Chrome Responsive Results (`22` Checks)

- **Viewports & Modes:** `1440×900` Light (`17` views) + Dark (`desktop_dashboard_dark`), `768×1024` Tablet (`tablet_dashboard`), `390×844` Mobile (`mobile_login`, `mobile_dashboard`, `mobile_calendar`, `mobile_ai`).
- **Observed Measurements:**
  - `console_errors`: `[]` across all `22` navigations.
  - `overflow`: `false` (`scrollWidth == clientWidth`) across all `22` navigations (`1425`/`1440` desktop, `753` tablet, `390` mobile).
  - `hasDashboardChart`: `true` (`#dashboardPerformanceSvg path` rendered across desktop light, desktop dark, tablet, and mobile).
  - `sidebarLinkColor`: `rgba(240, 249, 243, 0.9)` in Light Mode and `rgba(235, 246, 238, 0.82)` in Dark Mode.
  - `topbarSearchHidden`: `false` on desktop/tablet; `true` cleanly on `390×844` mobile (`@media(max-width:575px)`).
  - Legacy missing file on disk for existing DB row `/organizations/groups/3/image/` cleanly returned `404` (`0` HTTP `500` errors).
