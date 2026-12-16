# BMC – Business Master Communion Project Architecture

**Product:** BMC – Business Master Communion (Unified Business Networking Platform)
**Repository Branch:** `BMS_App`
**Core Stack:** Python 3.12 · Django 5.2 · Django ORM · Django REST Framework · SimpleJWT · HTML5 · CSS3 · Tailwind CSS · JavaScript / jQuery 3.7

---

## 1. High-Level Architectural Overview

BMC preserves the proven monolithic modular-app Django architecture while centralizing visual tokens, public-facing product branding, reusable template components, client-side utilities, and organization-scoped REST endpoints for the web app and future Flutter clients.

### Layered Structure

1. **Configuration & Brand Layer (`config/`)**
   - [`config/settings.py`](config/settings.py): Environment-driven SQLite/PostgreSQL database configuration (`DATABASE_URL`), session/CSRF hardening, DRF + SimpleJWT authentication, and context processors.
   - [`config/brand.py`](config/brand.py): Centralized `BRAND` metadata and `brand_context` template context processor exposing `{{ brand.name }}`, `{{ brand.full_name }}`, `{{ brand.title }}`, `{{ brand.tagline }}`, static logo paths, and core palette values across all templates without hardcoded brand duplication.
   - [`config/urls.py`](config/urls.py): Root URL routing for web views, protected media serving (`gallery_image_by_path`, `group_image_by_path`, `chapter_document_by_path`), and `/api/v1/` versioned endpoints.

2. **Domain Apps (`apps/`)**
   - `apps.accounts`: Django `ModelBackend` authentication (username & email support), reusable auth flows, password reset & change views, user profiles, and persisted theme/accent preferences (`theme_mode`, `accent`).
   - `apps.organizations`: Multi-tenant chapters (`Organization` with `currency_code`), `OrganizationMembership` roles (`admin`, `leader`, `employee`), `AuditLog`, chapter operations (`ChapterGoal`, `ChapterNews`, `ChapterDocument`, `ChapterMessage`, `ChapterEmailCampaign`), and community features (`NetworkGroup`, `GroupPost`, `GroupComment`, `MemberConnection`, `MemberTestimonial`, `GalleryPhoto`).
   - `apps.members`: Chapter-scoped `MemberProfile`, `MemberAvailability` schedule slots, and `LearningCredit` (CEU) submissions + manager approval workflows.
   - `apps.referrals`: `Referral` lifecycle, `ReferralStatusHistory`, and `ClosedBusinessRecord` (TYFCB) recording + manager approval workflows.
   - `apps.crm`: Organization-scoped sales `Lead` pipeline and `LeadActivity` notes/audit trail.
   - `apps.meetings`: `Meeting` scheduler with participant-scoped conflict detection, native date/time pickers, `action_items`, and `MeetingAttendance` check-in tracking.
   - `apps.events`: Chapter `Event` management, `Visitor` invite/confirmation/attendance lifecycle, visitor-to-CRM lead conversion, and rate-limited public registration portals.
   - `apps.dashboard`: Role-scoped business analytics service (`apps/dashboard/services.py`) supporting `6m`, `12m`, and `lifetime` aggregation, profile optimization calculation, upcoming meetings/events, and interactive SVG charting.
   - `apps.notifications`: In-app notification inbox, unread badge counter (`401` JSON for unauthenticated requests), and bulk creation on workflow events.
   - `apps.ai_assistant`: Permission-aware networking assistant (`AIConversation`, `AIMessage`) backed by configurable environment credentials (`OPENAI_API_KEY` / LLM service) and real database search/action confirmation.
   - `apps.api`: DRF ViewSets & APIViews under `/api/v1/` with JWT + Session auth for web widgets and future Flutter mobile clients.

3. **Presentation & Asset Layers**
   - `templates/base.html`, `templates/base/auth_base.html`: Shared HTML shells with zero-flash theme initialization, Tailwind config (`bmc` + `gold` color tokens), Bootstrap 5.3, Bootstrap Icons, and core JS loading.
   - `templates/components/`: Reusable layout partials (`sidebar.html`, `header.html`), authentication partials (`auth_brand_panel.html`, `login_form.html`, `register_form.html`, `forgot_password_form.html`), and common UI primitives (`button.html`, `input_field.html`, `password_field.html`, `checkbox.html`, `select_field.html`, `alert.html`, `form_error.html`, `loading.html`, `modal.html`, `badge.html`, `empty_state.html`, `pagination.html`, `search_field.html`).
   - `static/css/design-system.css` & `static/css/dashboard.css`: Centralized BMC Green & Gold CSS custom properties driving Light and Dark themes.
   - `static/js/core/`: Modular JavaScript utilities (`csrf.js`, `http.js`, `form-utils.js`, `validation.js`, `notification.js`, `modal.js`, `theme.js`) alongside page modules (`dashboard.js`, `calendar.js`, `ai-assistant.js`, `authentication/*`, `app.js`).

4. **Rebranding & Data Compatibility Guarantees**
   - All product-facing UI copy, page titles, manifests, and logo assets (`static/img/bmc-logo*.png`, `bmc-mark.png`, `bmc-favicon.png`) reflect **BMC – Business Master Communion**.
   - Internal database table names, app labels (`apps.*`), URL paths, and API response structures remain unchanged to preserve existing migrations, data, and backward compatibility.
