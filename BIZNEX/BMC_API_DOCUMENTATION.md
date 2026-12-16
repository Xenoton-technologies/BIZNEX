# BMC API Documentation

All API endpoints preserve backward compatibility under `/api/v1/` and support both **JWT Bearer (`SimpleJWT`)** for future Flutter mobile clients and **Django Session + CSRF** for web templates.

---

## 1. Authentication & Profile

| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/auth/login/` | Public | Authenticate via username or unique email; returns `access` & `refresh` JWT tokens + user metadata. |
| `POST` | `/api/v1/auth/token/refresh/` | Public (Refresh Token) | Exchange valid refresh token for a new access token. |
| `POST` | `/api/v1/auth/logout/` | Public/Bearer | Blacklist supplied `refresh` token (`204 No Content`). |
| `POST` | `/api/v1/auth/password-reset/` | Public | Sends password reset instructions when account exists; always returns generic `200 OK` message. |
| `GET`, `PATCH` | `/api/v1/profile/` | Authenticated | Read/update signed-in user profile, `theme_mode` (`light`/`dark`/`system`), and `accent`. |

---

## 2. Dashboard, Reports & Networking Feeds

| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/dashboard-stats/?period=6m` | Session Authenticated | Legacy web dashboard JSON endpoint (returns `stats.active_organizations`, `stats.active_members`, period `metrics`, `chart`, `profile_optimization`, and `upcoming_items`). |
| `GET` | `/api/v1/dashboard/?period=6m\|12m\|lifetime` | Authenticated | Flutter-ready dashboard payload with role scope, `metrics`, `stats`, `chart` series, and `profile_optimization`. |
| `GET` | `/api/v1/availability/` | Authenticated | Lists up to 50 organization-scoped `MemberAvailability` schedule slots. |
| `GET` | `/api/v1/closed-business/` | Authenticated | Lists up to 50 organization-scoped `ClosedBusinessRecord` (TYFCB) entries. |
| `GET` | `/api/v1/learning-credits/` | Authenticated | Lists up to 50 organization-scoped `LearningCredit` (CEU) entries. |
| `GET` | `/api/v1/reports/` | Authenticated | Organization-scoped aggregate referral, CRM lead, meeting, and event counts. |

---

## 3. Core DRF Router ViewSets (`/api/v1/...`)

All ViewSets enforce `IsAuthenticated` + `accessible_organizations(request.user)`:

- **`organizations/`** (`OrganizationViewSet`): List/retrieve/create accessible organizations (supports `?search=`).
- **`users/`** (`UserViewSet`): Read-only listing of co-members sharing active organization memberships.
- **`members/`** (`MemberViewSet`): CRUD for `MemberProfile` (non-managers cannot alter other members or escalate `status`). Filters: `?organization=`, `?status=`, `?search=`.
- **`business-directory/`** (`BusinessDirectoryViewSet`): Read-only active member directory (filters: `?organization=`, `?category=`, `?search=`).
- **`referrals/`** (`ReferralViewSet`): Create/retrieve/update referrals (scoped to sender, recipient, or assigned member) + `POST /api/v1/referrals/<pk>/status/` status transition action.
- **`meetings/`** (`MeetingViewSet`): CRUD for participant-visible (or manager-visible) meetings with participant conflict validation; filters: `?organization=`, `?status=`, `?date=`.
- **`calendar/`** (`CalendarViewSet`): Read-only calendar event list.
- **`crm/`** (`LeadViewSet`): Pipeline CRUD scoped to creator/assignee/organization managers, validating intra-organization assignment.
- **`events/`** (`EventViewSet`) & **`visitors/`** (`VisitorViewSet`): Chapter events and visitor management (including `confirmation_status` and `converted_lead`).
- **`notifications/`** (`NotificationViewSet`): Private user notifications + read/mark-all-read actions (plus web `GET /notifications/count/` returning `401` JSON when unauthenticated).
- **`ai/`** (`AIConversationViewSet`) & `POST /api/v1/ai/chat/`: Conversation history and permission-aware AI interaction.
