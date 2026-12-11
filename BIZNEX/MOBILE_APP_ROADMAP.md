# BIZNEX Mobile App Roadmap

## Target architecture

```text
Flutter Android/iOS client
  -> versioned HTTPS REST API (/api/v1/)
  -> existing Django models, permissions, and business services
  -> existing BIZNEX database (single source of truth)
```

The current work prepares the Django web application and backend; it does not migrate the project to Flutter or create a mobile-only database.

## Backend preparation implemented

- Django REST Framework and Simple JWT are declared in `requirements.txt`.
- JWT access tokens last five minutes; refresh tokens last one day, rotate on refresh, and are blacklisted after rotation.
- Authenticated logout revokes the submitted refresh token. The token must belong to the authenticated user.
- Password reset uses Django's existing password reset form and generic success response.
- API queries use `accessible_organizations()` and resource-specific participant/owner checks.
- Explicit serializers expose client-required fields only; API users cannot write ownership, sender, actor, or organization membership fields.
- Pagination is enabled (25 items per page), with scoped search/ordering and query filters on list resources.
- Default API rate limits: 60 anonymous requests/hour and 500 authenticated requests/hour; login/password-reset routes are scoped to 10/minute.
- In-app referral, meeting, event, and visitor notifications continue through the existing notification records.
- AI calls go through Django; provider keys remain server-side.
- No push provider or device registration has been configured; mobile push notifications are future work.
- Mobile web navigation uses the hamburger/sidebar drawer; there is no fixed Home/Organizations footer bar.
- The public landing page routes to the existing web app and marks Android/iOS downloads as coming soon until the native apps are published.

## Flutter project (future phase)

Create `biznex_mobile/` when native development starts:

```text
lib/
  core/          api client, auth, errors, theme tokens
  routing/       authenticated routes
  widgets/       shared mobile components
  features/
    dashboard/
    organizations/
    members/
    referrals/
    meetings/
    calendar/
    crm/
    events/
    visitors/
    reports/
    ai_assistant/
    notifications/
    profile/
```

Keep UI, ViewModels, repositories, and API services separate. Store access/refresh credentials with the platform secure storage plugin (iOS Keychain / Android Keystore-backed storage); never write tokens to plain-text preferences. Use HTTPS in production and keep AI provider credentials exclusively on the Django server.

## Future implementation sequence

1. Define and review client workflows and OpenAPI schema.
2. Build Flutter authentication, token refresh/revocation, and secure storage.
3. Implement dashboard and read-only discovery against existing API data.
4. Add referrals, meeting/calendar, CRM, events, visitors, and notifications using API permissions.
5. Add shared light/dark/accent design tokens and native-feeling screen layouts.
6. Configure a push provider, device registration, and event delivery; verify on real devices before claiming push support.
7. Release Android and iOS builds after HTTPS deployment, rate-limit review, and authorization testing.

## Deployment prerequisites

- Set a stable secret `DJANGO_SECRET_KEY`, `DEBUG=False`, and production `ALLOWED_HOSTS`.
- Serve API traffic only over HTTPS.
- Configure a real email backend before relying on password reset delivery.
- Review rate limits for expected client volume and enable monitoring.
- Use a persistent database and scheduled cleanup for expired outstanding/blacklisted refresh token rows.
- Add and publish an OpenAPI schema before external client rollout.
