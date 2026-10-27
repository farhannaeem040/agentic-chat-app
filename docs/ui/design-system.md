# Design system

Colours, typography and component rules for the chat app interface. Requirements: FR-UIX-001, FR-UIX-005, FR-UIX-006,
FR-UIX-008 and NFR-ACC-001 to 005 in [srs.md](../srs.md). Wireframe references: [stitch-designs.md](stitch-designs.md).

**Rules**
- Every value below is a CSS custom property (token) in one shared `frontend/src/styles.css` (FR-UIX-006). Components use
  the tokens, never raw hex values, so a dark theme can be added later by redefining them (FR-UIX-008).
- Plain CSS only: no Tailwind, Bootstrap, Material or other UI framework (constitution Principle VII). `@angular/cdk` may be
  used for behaviour such as focus trapping.
- Fonts fall back to the system fonts when Geist or Inter are not installed.

---

## 1. Colours

### 1.1 Brand

| Token | Hex | Usage |
|-------|-----|-------|
| `--color-primary` | `#146B3A` | Brand green: primary buttons, active navigation item, focus ring, links in the interface |
| `--color-primary-hover` | `#0E522C` | Primary button hover |
| `--color-primary-pressed` | `#005128` | Pressed state, high-emphasis green text on light surfaces |
| `--color-primary-tint` | `#EAF6EF` | User message background, success chip background |
| `--color-primary-soft` | `#A2F5B6` | Light green fill for small highlights |
| `--color-primary-muted` | `#87D89C` | Muted green, accent on the dark sidebar |
| `--color-secondary` | `#39A867` | Secondary green accents, progress fills |
| `--color-info` | `#3178A8` | Informational accents and badges |
| `--color-charcoal` | `#17211C` | Sidebar background, high-contrast headings |

### 1.2 Background, surface and border

| Token | Hex | Usage |
|-------|-----|-------|
| `--color-background` | `#F5F7F5` | App background behind the main area |
| `--color-surface` | `#FFFFFF` | Cards, inputs, the composer, dialogs, assistant messages |
| `--color-surface-subtle` | `#EBF6EE` | Subtle callouts |
| `--color-surface-raised` | `#E5F1E8` | Raised fills, hover tint on list rows |
| `--color-surface-header` | `#F9FAF9` | Card headers, the thinking panel header |
| `--color-sidebar-raised` | `#24302A` | Active and hover item fill on the charcoal sidebar |
| `--color-border` | `#DDE4DF` | Default 1 px border on cards and inputs |
| `--color-border-strong` | `#6F7A70` | Strong borders, dividers that must stand out |

### 1.3 Text

| Token | Hex | Usage |
|-------|-----|-------|
| `--color-text` | `#141E19` | Primary text |
| `--color-text-secondary` | `#3F4940` | Secondary text, labels, metadata, the thinking panel text |
| `--color-text-on-primary` | `#FFFFFF` | Text and icons on green buttons |
| `--color-text-on-dark` | `#E8F4EB` | Text and icons on the charcoal sidebar |

### 1.4 Status and error

| Token | Hex | Usage |
|-------|-----|-------|
| `--color-success-bg` / `--color-success-text` | `#EAF6EF` / `#146B3A` | Done or active chip |
| `--color-warning` | `#D98B20` | Warning icons and borders only; too light for text (2.7:1 on white), so warning text uses `--color-text` |
| `--color-neutral-bg` | `#DAE5DD` | Neutral chip (for example a running tool step), with `--color-text-secondary` text |
| `--color-error` | `#BA1A1A` | Error text, invalid field border, error banner accent |
| `--color-error-bg` | `#FFDAD6` | Error banner and failed chip background |
| `--color-error-text` | `#93000A` | Text on `--color-error-bg` |
| `--color-danger` | `#C73D3D` | Solid destructive button (delete thread, delete user) |

Every text and background pair used together must reach a contrast ratio of at least 4.5:1 (NFR-ACC-001). Colour always
reinforces a text label and is never the only signal.

---

## 2. Typography

Two sans-serif families: **Geist** for headings and labels, **Inter** for body text and messages. Sentence case for
headings and buttons; capitals only for tiny metadata labels.

| Style | Font | Size | Weight | Line height | Letter spacing |
|-------|------|------|--------|-------------|----------------|
| Page title (desktop) | Geist | 32 px | 600 | 40 px | -0.02em |
| Page title (mobile) | Geist | 24 px | 600 | 32 px | -0.02em |
| Section title | Geist | 22 px | 600 | 28 px | -0.01em |
| Card heading | Geist | 18 px | 600 | 24 px | -0.01em |
| Body large (messages) | Inter | 16 px | 400 | 24 px | 0 |
| Body (default) | Inter | 14 px | 400 | 20 px | 0 |
| Label | Geist | 12 px | 500 | 16 px | 0.02em |
| Caption, metadata | Geist | 12 px | 500 | 16 px | 0.02em |

Weights in use: 400 (body), 500 (labels), 600 (headings).

---

## 3. Spacing

Base unit **8 px**. Steps: 4, 8, 12, 16, 24, 32 px.

| Token | Value |
|-------|-------|
| `--space-unit` | 8 px |
| `--space-gutter` | 24 px |
| `--space-section` | 24 px (vertical rhythm between sections) |
| `--space-page-desktop` | 32 px (outer margin) |
| `--space-page-mobile` | 16 px (outer margin) |
| `--content-max` | 1440 px |

---

## 4. Border radius

| Token | Value | Applies to |
|-------|-------|-----------|
| `--radius-sm` | 4 px | Small tags |
| `--radius` | 8 px | Buttons, inputs |
| `--radius-md` | 12 px | Cards, messages, dialogs |
| `--radius-lg` | 16 px | Large containers |
| `--radius-xl` | 24 px | Feature panels |
| `--radius-full` | 9999 px | Pills, chips, avatars, status dots |

Interactive elements use 8 px, containers 12 px.

---

## 5. Elevation

Depth comes from tonal layers and 1 px borders, not heavy shadows.

| Level | Treatment |
|-------|-----------|
| Background | `--color-background`, no shadow |
| Card | `--color-surface`, 1 px `--color-border`, shadow `0 2px 4px rgba(23, 33, 28, 0.05)` |
| Dialog, drawer | Stronger shadow over a 40% opacity charcoal backdrop |
| Active list item | 2 px `--color-primary` left border |

---

## 6. Icons

- Line icons with a 2 px stroke.
- Sizes: 18 px for inline actions (copy, message actions), 20 px for list row actions, 24 px for navigation and header icons.
- An icon always has an accessible label; it is never the only carrier of meaning.

---

## 7. Layout

| Element | Rule |
|---------|------|
| Shell | 260 px charcoal sidebar, sticky header, routed main area (FR-UIX-001) |
| Header | Sticky, 64 px high |
| Main area | Fluid, up to `--content-max`, 32 px outer margin on desktop and 16 px on mobile |
| Message column | Centred within the main area |
| Composer | Pinned to the bottom of the main area |

---

## 8. Chat components

| Element | Treatment |
|---------|-----------|
| Sidebar | Navigation tabs on top (New chat, Users for admins), Recents below, user menu at the bottom (FR-UIX-002, FR-UIX-003) |
| Sidebar item | `--color-text-on-dark` text. Hover: `--color-sidebar-raised` fill |
| Active sidebar item | 2 px `--color-primary` left border and `--color-sidebar-raised` fill |
| User message | Right aligned, `--color-primary-tint` background, `--radius-md` |
| Assistant message | Left aligned, plain surface, no heavy border |
| Thinking panel | Collapsible, `--color-text-secondary` text, `--color-surface-header` header fill, "Thought for N s" when collapsed (FR-THK-001, FR-THK-003) |
| Tool step chip | Small pill: running (neutral chip), done (success chip), failed (error chip) (FR-THK-002) |
| Composer | White input, `--color-border`, green focus ring; the Send button becomes Stop while a reply runs |
| Jump to latest | Small floating button above the composer when the user has scrolled up (FR-CHT-012) |
| Compaction divider | Thin line with the centred label "Earlier messages were summarized" in caption style (FR-CMP-007) |
| Inline error | Error banner inside the conversation with a Retry button and the reference ID (FR-CHT-013, NFR-OBS-019) |
| Login | Split-panel layout |

---

## 9. Form controls

- **Inputs:** `--color-surface` background, 1 px `--color-border`, `--radius`. On focus the border turns `--color-primary`
  with a 2 px soft green outer glow.
- **Labels:** above the field, label style, `--color-text-secondary`.
- **Placeholders:** `--color-text-secondary`.
- **Textarea:** same treatment; the composer grows with its content up to a maximum height, then scrolls.
- **Validation:** helper text below the field in `--color-error`, the field border turns `--color-error`, and the message
  uses `role="alert"`.

---

## 10. Buttons

| Variant | Fill | Text | Hover |
|---------|------|------|-------|
| Primary | `--color-primary` | `--color-text-on-primary` | `--color-primary-hover` |
| Secondary | transparent, 1 px `--color-primary` border | `--color-primary` | `--color-primary-tint` fill |
| Destructive | `--color-danger` | white | darker red |
| Ghost | transparent | `--color-text-secondary` | `--color-surface-raised` fill |

All buttons use `--radius` and sentence-case labels. Disabled: opacity 0.6, `cursor: not-allowed`, no hover change.
While an action runs, the button shows a progress label ("Signing in…", "Saving…", "Deleting…") and is disabled.

---

## 11. Chips and badges

- Pill shape (`--radius-full`), label style, small padding.
- **Success / done / active:** `--color-success-bg` background, `--color-success-text` text.
- **Failed / disabled user:** `--color-error-bg` background, `--color-error-text` text.
- **Neutral / running / invited:** `--color-neutral-bg` background, `--color-text-secondary` text.

---

## 12. Tables and lists

Used by the admin Users page and Recents.

- Table header row: small uppercase label style in `--color-text-secondary`, subtle bottom border.
- Rows: 1 px separators, padding on the 8 px grid, `--color-surface-raised` hover.
- Actions in a right-aligned column of icon buttons.
- Status shown as a chip in the row.
- Wide tables scroll inside their own container, never the whole page.

---

## 13. Dialogs

- Centred card over a 40% opacity charcoal backdrop, `--radius-md`, dialog shadow, at most 32 rem wide.
- Title (Geist), body, then right-aligned actions: Cancel (ghost) and the primary or destructive action.
- Focus is trapped inside, and initial focus lands on the safe action (Cancel) (NFR-ACC-004).

---

## 14. States

| State | Treatment |
|-------|-----------|
| Loading | Inline status text ("Loading chats…") or skeleton rows. Buttons show a progress label and are disabled |
| Empty | Centred message with a primary action (for example "No chats yet" with New chat) |
| Error | Inline banner in error colours with plain-language text and the reference ID. Backend detail is never shown (NFR-USA-002) |
| Hover | Buttons darken, list rows and navigation items get a subtle tint |
| Focus | 2 px `--color-primary` focus ring on every interactive element (NFR-ACC-002) |
| Disabled | Opacity 0.6, `not-allowed` cursor, no hover |

Every list and page has a loading, an empty and an error state (FR-UIX-007).

---

## 15. Responsive behaviour

- **820 px and wider:** fixed 260 px sidebar, sticky header, fluid main area.
- **Below 820 px:** the sidebar becomes a slide-in drawer opened from the header, over a backdrop (FR-UIX-005). Outer
  margins drop to 16 px.
- **Minimum width:** 360 px (NFR-COM-002).
- Images and code blocks never widen the page: `max-width: 100%`, and code blocks scroll horizontally.
- Animations respect `prefers-reduced-motion` (NFR-ACC-005).

---

## 16. Scope rule

Style only what the API and the current features provide. The design system must never:

- invent data fields the API does not return;
- show an invite link again after its one-time display (BR-008);
- show passwords, tokens, API keys or internal identifiers;
- add navigation to pages whose features are not built yet.
