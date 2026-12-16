# BMC Design System

**Product:** BMC – Business Master Communion
**Primary Palette:** Dark Forest Green · Light Olive/Lime Green · White · Warm Gold
**Theme Modes:** Light (`light`), Dark (`dark`), System (`system`)
**Primary Stylesheets:** `static/css/design-system.css`, `static/css/dashboard.css`, `static/css/theme-emerald-gold.css`

---

## 1. Color Tokens (`static/css/design-system.css`)

### Core Brand Tokens

| Token | Value (Light) | Value (Dark) | Purpose |
| :--- | :--- | :--- | :--- |
| `--bmc-primary` | `#064E2B` | `#064E2B` | Primary BMC Dark Green buttons, sidebar & headers |
| `--bmc-primary-deep` | `#163F13` | `#04381E` | Deep forest green extracted from official BMC logo |
| `--bmc-primary-hover` | `#04381E` | `#0A6E3E` | Hover/active state for primary actions |
| `--bmc-primary-light` | `#EAF5EE` | `#102B1C` | Subtle green wash for badges & soft containers |
| `--bmc-secondary` | `#65A30D` | `#84CC16` | Accent lime/light-green progress bars & highlights |
| `--bmc-gold` | `#D4A017` | `#E5B83B` | Gold icons, active nav rail accent, featured badges |
| `--bmc-gold-soft` | `rgba(212, 160, 23, .14)` | `rgba(229, 184, 59, .18)` | Soft gold icon containers & notice pills |
| `--surface-primary` | `#F6F9F5` | `#0B1610` | Page canvas background |
| `--surface-elevated` | `#FFFFFF` | `#12231A` | Cards, panels, modals, dropdowns |
| `--surface-secondary` | `#EDF4EE` | `#182E22` | Input surfaces, nested panels, pill tracks |
| `--text-primary` | `#0F2417` | `#ECF6EE` | Headings & primary body copy |
| `--text-secondary` | `#355240` | `#B8D2C0` | Supporting descriptions & labels |
| `--text-muted` | `#5E7A68` | `#89A894` | Captions, table metadata, empty hints |
| `--border-default` | `#D8E6DB` | `rgba(134, 200, 154, .18)` | Subtle card and table dividers |

### Tailwind Theme Extension (`templates/base.html` & `templates/base/auth_base.html`)

Tailwind utility tokens mirror the CSS variables (`bmc.950: #04381E`, `bmc.900: #064E2B`, `bmc.800: #163F13`, `bmc.600: #15803D`, `bmc.500: #65A30D`, `bmc.100: #EAF5EE`, `gold.500: #D4A017`). Legacy `biznex-*` alias tokens are retained solely to preserve utility compatibility without rewriting unrelated templates.

---

## 2. Dark-Green Sidebar & Top Navigation Architecture

- **Sidebar (`templates/components/layout/sidebar.html`):** Fixed dark green gradient (`linear-gradient(172deg, #04381E 0%, #064E2B 58%, #094426 100%)` in Light mode; deep green charcoal `#06140C`–`#0D2B1B` in Dark mode) with a gold border glint (`rgba(212,160,23,.2)`), high-contrast off-white nav items (`rgba(240,249,243,.9)`), and a `3px` gold left indicator bar on `.active` links.
- **Popups:** Floating drawer menus (`NETWORK`, `OPERATIONS`, `REPORTS`) automatically move outside `.sidebar` when collapsed or on desktop so overflow clipping never hides menu items (`static/js/app.js`).
- **Top Header (`templates/components/layout/header.html`):** Full-flex search input submitting directly to `business_directory`, Light/Dark toggle (`bi-sun` in Light mode, `bi-moon` in Dark mode), Notification inbox badge, and Profile dropdown.

---

## 3. Zero-Flash Theme Persistence

- `templates/base.html` and `templates/base/auth_base.html` evaluate the saved `theme_mode` (`light`, `dark`, `system`) and `bmc_accent` / `biznex_accent` cookies inline in `<head>` before body render.
- `static/js/core/theme.js` (`window.BmcTheme`) synchronizes header icon state, `document.documentElement.dataset.theme`, `.theme-dark` class, and asynchronous persistence to `/auth/theme-preference/`.

---

## 4. Brand Logo Assets (`static/img/`)

- `bmc-logo.png`: Official BMC Business Master Communion crest.
- `bmc-logo-tight.png`: Horizontal/tight header lockup used in auth brand panel & landing navigation.
- `bmc-mark.png`: Square emblem mark used in compact sidebar header & public registration cards.
- `bmc-favicon.png`: 64×64 browser favicon & manifest icon (`static/manifest.webmanifest`).
