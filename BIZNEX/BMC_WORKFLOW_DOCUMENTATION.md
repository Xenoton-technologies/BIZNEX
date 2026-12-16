# BMC Workflow Documentation

All core business networking workflows operate end-to-end across Django ORM models with server-side validation, audit logs, and automatic notification dispatch.

---

## 1. Member Journey & Discovery

`Login (/auth/login/)` → `Dashboard (/dashboard/)` → `Business Directory (/directory/)` → `Member Detail (/members/<pk>/)` → `Connections (/organizations/connections/)`

- Members search directory listings by name, business name, skills, industry category, or authorized chapter.
- `MemberAvailability` slots visible on member profiles and `/members/availability/` indicate open meeting times.
- Connection requests in `/organizations/connections/` create `MemberConnection` rows scoped strictly within the same shared organization, send notifications to the recipient, and log an `AuditLog` event upon request, acceptance, or decline.

---

## 2. Referral & Closed Business (TYFCB) Lifecycle

`Create Referral (/referrals/create/)` → `Recipient Notification` → `Accept / Reject / Update Status (/referrals/<pk>/)` → `Record Closed Business (/referrals/closed-business/)` → `Admin Approval` → `Dashboard & Reports Aggregation`

- `ReferralForm` restricts `recipient` and `assigned_member` to active members of the chosen organization and blocks self-referrals.
- Every status transition logs a `ReferralStatusHistory` entry and notifies the counterparty.
- Once deal revenue closes, members submit a `ClosedBusinessRecord` (`status='pending'`) linked optionally to a `Referral`. Chapter admins/leaders (`is_organization_manager`) approve or reject submissions via `POST /referrals/closed-business/<pk>/<approve|reject>/`. Only `approved` records are counted toward Dashboard `TYFCB Given` totals.

---

## 3. Visitor-to-Member / CRM Lead Lifecycle

`Event Creation (/events/create/)` → `Public Portal (/events/register/<token>/) or Internal Invite (/events/visitor/add/)` → `Duplicate Email & Honeypot Protection` → `Attendance & Follow-Up Tracking (/visitors/)` → `Convert to CRM Lead (/events/visitor/<pk>/convert-lead/)`

- Public event portals enforce organization active status, upcoming event dates, honeypot bot traps, IP rate limiting (10 attempts per 10 minutes), and case-insensitive duplicate email checks per event.
- Authorized chapter users convert attendees directly into `Lead` records (`status='qualified'`) with linked `converted_lead` foreign key and initial `LeadActivity` audit entry.

---

## 4. One-to-One Meetings & Attendance

`Calendar (/meetings/calendar/)` → `Schedule Meeting (/meetings/create/)` → `Participant Conflict Check` → `Check In (/meetings/<pk>/attendance/)` → `Completion & Analytics`

- Scheduling validates `end_time > time`, enforces participant membership in the selected chapter, and prevents overlapping `scheduled` meetings for the organizer or selected participants (while allowing parallel 1-to-1s between distinct chapter pairs).
- Participants record `Meeting.action_items` and check in via `POST /meetings/<pk>/attendance/` (`MeetingAttendance`).

---

## 5. Community Groups & Chapter Operations

`Network Groups (/organizations/groups/)` → `Join Group (/organizations/groups/<pk>/membership/join/)` → `Group Feed (/organizations/groups/<pk>/)` → `Posts / Comments / Likes`

- Group membership is restricted to active members of the group's owning organization.
- Members publish `GroupPost` updates, post `GroupComment` replies, and toggle likes (`liked_by`).
- Chapter leaders manage goals (`ChapterGoal`), bulletins (`ChapterNews`), private email campaigns (`ChapterEmailCampaign`), access-controlled documents (`ChapterDocument`), and member inbox messages (`ChapterMessage`).

---

## 6. AI Assistant Workflow

`Prompt (/ai-assistant/)` → `Intent Classification & Scope Check (apps/ai_assistant/services.py)` → `Authorized ORM Lookup` → `Draft Action / Confirmation` → `Backend Mutation`

- User prompts query only organizations returned by `accessible_organizations(request.user)`.
- Write actions (such as creating referrals or cancelling meetings) generate draft payloads requiring explicit user confirmation before persisting records.
- If `OPENAI_API_KEY` is unconfigured, the assistant gracefully provides rule-based scoped workspace guidance and notes missing external LLM configuration.
