# BIZNEX Theme Design System

## Visual direction

BIZNEX uses a quiet, premium SaaS visual language: cool white and pale blue-grey surfaces, restrained cyan reflections, rounded cards, subtle shadows, and clear dark typography. This applies the written reference description while retaining BIZNEX's networking identity; no Zenvest branding or banking content is used. The shared attachment contained the written brief, not a separate reference image.

## Semantic tokens

`static/css/design-system.css` defines the semantic CSS variables used by the templates:

| Token | Light | Dark |
|---|---|---|
| `--surface-primary` | `#f7fafc` | `#111b26` |
| `--surface-secondary` | `#edf3f7` | `#182635` |
| `--surface-elevated` | `#ffffff` | `#1d2c3b` |
| `--text-primary` | `#182a3a` | `#edf3f8` |
| `--text-secondary` | `#526779` | `#c2d0dc` |
| `--text-muted` | `#778a99` | `#9aabba` |
| `--border-default` | `#dce6ed` | `#344858` |
| `--accent-primary` | palette-specific | palette-specific |
| `--accent-hover` | palette-specific | palette-specific |
| `--accent-button` | palette-specific | darker palette-specific surface |
| `--success`, `--warning`, `--danger` | semantic status colors | accessible dark-mode variants |

The stylesheet applies the tokens to navigation, forms, cards, tables, calendar, AI chat, dropdowns, and authentication surfaces. Focus rings use the selected accent. Dark mode sets `color-scheme: dark` so native controls follow the selected appearance.

Dark mode also remaps legacy text-color utilities and older component color variables, so muted text, generated form labels, validation messages, and helper text remain legible on dark surfaces.

## Theme and palette preferences

- Modes: Light, Dark, and Use device setting.
- The authenticated root element is rendered with the saved profile preference before styles load to avoid a theme flash.
- The header sun/moon control changes the theme immediately without reloading and saves it to `UserProfile`.
- System mode follows `prefers-color-scheme`.
- Accent palette selection has a live in-page preview and is saved from Settings. The saved palette is also editable from Profile.
- Public landing and account pages use the same accent; an allow-listed first-party cookie carries the saved palette across sign-out.
- Choices: Ocean Blue, Soft Indigo, Sky Blue, Lavender, Teal, and Rose.
- Primary action buttons keep white text in both themes; dark mode uses a deeper accent surface to maintain contrast.
- `POST /auth/theme-preference/` requires the user's session and CSRF token; valid mode/accent pairs are allow-listed server-side.
- Migration `accounts.0003` maps the former Emerald/Gold-era values to the nearest supported palette without removing profile data.

## Responsive navigation

- Desktop and laptop: persistent sidebar and compact top bar.
- Tablet/mobile (991px and below): the sidebar becomes a drawer opened from the compact top-bar menu. No bottom navigation bar is shown.
- Mobile page content and the floating AI assistant respect device safe-area insets.
- Forms use a single-column layout on narrow screens; tables remain locally scrollable rather than widening the page.
- Touch controls have a minimum 44px target.

## Known limitations

- The page currently loads Tailwind from its CDN; this is convenient for the Python-only development workflow but is not recommended by Tailwind for production.
- Dark-mode form labels and representative utility text were manually checked for contrast; a dedicated WCAG contrast scanner has not been run.
- Chart rendering remains dependent on the existing dashboard/report templates; no new charting package or Node build pipeline was added.
