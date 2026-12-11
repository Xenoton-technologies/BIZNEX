# BIZNEX REST API v1

Base path: `/api/v1/`. JSON is used for request and response bodies.

## Authentication

`POST /auth/login/`

```json
{"username": "your-biznex-username", "password": "your-password"}
```

Returns Simple JWT `access` and `refresh` values. Send the access token on protected routes:

```http
Authorization: Bearer <access-token>
```

- Access lifetime: 5 minutes.
- Refresh lifetime: 1 day; each refresh rotates the refresh token and revokes its predecessor.
- `POST /auth/token/refresh/` accepts `{"refresh": "<refresh-token>"}`.
- `POST /auth/logout/` requires a valid access token and `{"refresh": "<refresh-token>"}`; it blacklists that user's refresh token.
- `POST /auth/password-reset/` accepts `{"email": "..."}` and returns a generic success response to avoid account enumeration.
- `GET /users/` and `GET /users/{id}/` expose only the authenticated user's own basic identity.
- `GET /profile/` and `PATCH /profile/` return/update the caller's own profile, including theme and accent settings.

Do not store tokens in plain-text mobile preferences. Use iOS Keychain / Android Keystore-backed storage. Production clients must use HTTPS.

## Resources

All list routes are paginated (`count`, `next`, `previous`, `results`), with a default page size of 25. Supported list search uses `?search=...`; where configured, ordering uses `?ordering=field` or `?ordering=-field`. Organization-scoped routes accept `?organization=<id>` where applicable.

| Route | Methods | Scope and notes |
|---|---|---|
| `/organizations/` | GET list/detail | Only active organizations accessible to the caller. Read-only. |
| `/members/` | GET, POST, PUT, PATCH | Accessible organizations; supports `search`, `organization`, and `status`. Create own member profile; profile owner or admins may update. |
| `/business-directory/` | GET list/detail | Active members only in accessible organizations; supports `search`. |
| `/referrals/` | GET, POST, PUT, PATCH | Only caller's sent, received, or assigned referrals. Sender is assigned by the server. |
| `/referrals/{id}/status/` | POST | `{"status": "accepted", "note": "..."}`; only sender or recipient can change a valid status. |
| `/meetings/` | GET, POST, PUT, PATCH | Only caller-created or caller-participating meetings. Supports `date`, `start`, `end`, and `organization`; validates participant membership and time conflicts. |
| `/calendar/` | GET, POST, PUT, PATCH | Same authorized scheduled-meeting records and date filters as `/meetings/`. |
| `/crm/` | GET, POST, PUT, PATCH | Leads in accessible organizations; supports `search`, `organization`, and `status`. Owner is set server-side. |
| `/events/` | GET, POST, PUT, PATCH | Accessible organizations; event creation produces existing in-app notifications. |
| `/visitors/` | GET, POST, PUT, PATCH | Visitors for accessible event organizations; supports `search`, `event`, and `status`. |
| `/reports/` | GET | Actual organization, member, referral, meeting, event, visitor, and lead totals/conversion rates. |
| `/notifications/` | GET | Caller-owned notifications only; supports `?unread=true`. |
| `/notifications/{id}/read/` | POST | Marks one caller-owned notification read. |
| `/notifications/mark-all-read/` | POST | Marks the caller's notifications read. |
| `/ai/` and `/ai/{id}/` | GET | Caller-owned assistant conversations only. |
| `/ai/chat/` | POST | `{"message": "...", "conversation_id": 1, "action_payload": {...}}`; maximum 2,000 characters; all actions execute server-side through BIZNEX AI services. |

Writable serializers explicitly omit sensitive ownership/actor fields. Organization IDs, recipient/assignee membership, meeting participants, and event relationships are validated against caller permissions. Unauthorized records are excluded from querysets (detail requests return 404 rather than disclosing their existence).

## Errors and throttling

- Validation errors return HTTP 400 with field-specific details.
- Missing/invalid bearer credentials return HTTP 401.
- Permission failures return HTTP 403 or a scoped 404.
- Default limits are 60 anonymous requests/hour and 500 authenticated requests/hour; auth/password-reset endpoints use an additional 10/minute scope.
- AI chat is additionally limited to 30 messages/minute per authenticated user.
- API and provider errors must be handled by the client; do not assume failed requests have succeeded.

## Current gaps

- No published OpenAPI schema or generated client yet.
- No email/SMS or push provider/device registration is configured.
- The configured local email backend writes reset messages to the console; production mail transport must be set up.
- Flutter Android/iOS implementation is not part of this phase.
- The AI API is available only through the existing server assistant logic; a real provider response still depends on valid server-side provider configuration.
