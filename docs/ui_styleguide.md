# UI Style Guide

The scaffold application uses **Tailwind CSS** (standalone CLI build) with a dark-mode-first design. Bootstrap was removed entirely in release 2026.2.12. The compiled output is `scaffold/static/css/app.css`, generated from `scaffold/static/css/tailwind.css` (see [Tailwind Build](#tailwind-build)).

## Kola brand

The app is called **Kola** and uses the Kola brand colours, fonts and logo. The brand's own guide is [kola-styleguide.md](kola-styleguide.md); this section describes how the app applies it.

### Fonts

- Body text uses **Inter**, headings (`h1`–`h3`) use **Space Grotesk**. Both are self-hosted variable fonts in `scaffold/static/fonts/` (SIL OFL 1.1) and are declared with `@font-face` in `tailwind.css`.
- HTML exports inline `app.css` without the font files, so they fall back to `system-ui`.

### Theme

- Dark is the default. The `<html>` element gets the `dark` class and `data-theme="dark"`. Users who choose light in their profile (`theme_preference`) get `data-theme="light"`. Visitors who are not signed in always see dark.
- The Kola tokens (`--page`, `--surface`, `--ink`, `--ink-muted`, `--line`, `--brand`, `--on-brand`, `--link`, `--focus` and the status colours) are defined on `:root` for dark and on `html[data-theme='light']` for light.
- The app's semantic variables map onto those tokens: `--color-bg`, `--color-surface`, `--color-card`, `--color-border`, `--color-text`, `--color-muted`, `--color-accent`, `--focus-ring`, `--shadow-soft`.
- Light mode is partial: some pages still have hard-coded colours that read poorly in light.

### Palette remap

The `@theme` block in `tailwind.css` keeps the Tailwind palette **names** but gives them Kola colours. **Class names therefore no longer describe the colour you see**: `bg-indigo-600` is orange, `text-slate-400` is a warm grey.

| Classes in templates | Rendered as |
|----------------------|-------------|
| `slate-*`, `gray-*` | Kola neutrals (warm browns and greys) |
| `primary-*`, `indigo-*`, `purple-*`, `pink-*` | Kola orange (brand) |
| `red-*`, `rose-*` | Kola error red |
| `yellow-*`, `amber-*`, `orange-*` | Kola warning amber |
| `green-*`, `emerald-*`, `teal-*` | Kola success green |
| `blue-*`, `sky-*`, `cyan-*` | Kola info lila |

- `slate-500` is tuned for muted text (4.6:1 on the dark surface). Do not put white text on it; use `slate-600` for a solid grey badge.
- **Primary buttons:** an unlayered rule in `tailwind.css` gives `.text-white` on `bg-primary-500/600/700` (and the `indigo` aliases) the dark-brown `--on-brand` colour, because white on Kola orange fails contrast.
- **New templates:** prefer the semantic variables (`bg-[var(--color-card)]`, `text-[var(--color-muted)]`, `border-[var(--color-border)]`) over palette classes. Use `var(--brand)` and `var(--on-brand)` in page styles instead of hex values.
- Do not add colours outside the remapped palettes; check new text/background pairs for WCAG AA (4.5:1).

### Logo and icons

- Logos and favicons live in `scaffold/static/brand/`. The navigation shows `kola-logo-donker.svg` in dark and `kola-logo.svg` in light; the login page shows a larger dark logo. Do not show the logo narrower than 80 px; use `kola-icoon.svg` below that.
- `base.html` and the standalone error pages link `favicon.ico`, `favicon.svg` and `apple-touch-icon.png`; `base.html` also links `site.webmanifest`.
- Icons stay **Font Awesome**; the Lucide advice in the Kola guide is not applied.

## Theme System

- CSS custom properties expose surface colours (`--color-surface`, `--color-border`, `--color-text`, `--color-muted`) so components remain theme-neutral. See [Kola brand](#kola-brand) for how they are defined.
- Supply the `data-theme` toggle attribute on the `<body>` or a parent element to override locally where needed.

## Layout

- The base template (`scaffold/templates/base.html`) renders a full-height flex column: `flex flex-col min-h-screen`.
- Page content areas use `container mx-auto max-w-5xl px-4 sm:px-6` by default; override via the `main_container_class` block for wide dashboards.
- Navigation components hide the mobile-menu button at large breakpoints using standard Tailwind responsive prefixes (`lg:hidden`).
- Detail views use `flex flex-col lg:flex-row` to keep a growing main table alongside a pinned sidebar across viewport widths.
- Dashboard widget rows use `grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3` (or `auto-fit` patterns via inline `style` overrides) to avoid wrapping on mid-sized screens.

## Components

- **Alerts / flash messages**: use the CSS-variable-backed surface colours with a left coloured border. Critical errors use a red/`rose` border; warnings use amber; success uses green.
- **Tables**: no `table-dark` class — apply `w-full text-sm` and row hover via `hover:bg-[var(--color-surface-hover)]`. Wrap in a `overflow-x-auto` container for responsiveness.
- **Forms**: standard Tailwind form ring and focus styles; display validation errors with `text-red-500 text-xs mt-1` below the field.
- **Form tooltips**: use the `render_field_with_tooltip` macro which wraps the input with a `tooltip-wrapper` group and a visually-hidden description linked via `aria-describedby`.
- **Buttons**: primary actions use the `btn-primary` utility class defined in `app.css`; secondary navigation uses the outlined variant. Admin shortcuts can use amber tones for emphasis.
- **Dropdowns**: implemented as relative/absolute positioned Tailwind panels toggled with a small Alpine.js or vanilla JS `hidden` toggle — no Bootstrap JS dependency.
- **Cards**: `rounded-xl border border-[var(--color-border)] bg-[var(--color-surface)] p-4 shadow-sm` is the standard card shape.
- **Badges / status chips**: inline `px-2 py-0.5 rounded text-xs font-medium` with semantic colour fills (`bg-green-500/15 text-green-400` for success, etc.).

## Tailwind Build

Run these from the repository root:

```bash
# One-shot build; commit the resulting app.css
poetry run tailwind -i scaffold/static/css/tailwind.css -o scaffold/static/css/app.css --minify

# Watch mode during development
poetry run tailwind -i scaffold/static/css/tailwind.css -o scaffold/static/css/app.css --minify --watch
```

The `tailwind_cli.py` helper downloads the standalone Tailwind binary for the host platform and passes your arguments on. It adds no paths of its own, so `-i` and `-o` are required. The version is `DEFAULT_VERSION` in that file. After changing it, rebuild `app.css`; `tests/test_tailwind_build.py` fails if the two do not match.

### Configuration

Tailwind 4 is configured in `scaffold/static/css/tailwind.css`. There is no separate config file.

- **Theme:** colours, fonts, radius and shadow are in the `@theme` block.
- **Scanned files:** each `@source` line names a location to search for class names: the templates, the Python files under `scaffold/apps/` and the JavaScript in `scaffold/static/js/`. Add a line if you use classes anywhere else, otherwise they are missing from `app.css`.
- **Class names:** write them in full. Tailwind cannot find a name that is put together at runtime, such as `"bg-" + colour`.

### Working with Tailwind 4

- **`<style>` blocks override Tailwind classes.** This happens whenever a rule in a template sets the same property as the class. Limit such rules to a class of that page. A rule for `*` or `main` also changes the navigation and the page layout.
- **Do not combine `hidden` with `inline-flex`, `inline-block` or `table`** on one element. The element stays visible. Put `hidden` on a wrapper, or use `flex` or `block`, which `hidden` does override.
- **Give every border a colour**, for example `border border-[var(--color-border)]`. Without one, a border or `<hr>` takes the text colour.
- **Opacity is part of the colour:** use `bg-black/50`, not `bg-opacity-50`.

### Supported Browsers

Tailwind 4 needs Chrome or Edge 111, Safari 16.4 or Firefox 128, or a later version. This also applies to anyone who opens an HTML export.

## Icons & Visuals

- Font Awesome (free, vendored in `scaffold/static/vendor/fontawesome/`) is loaded in the base template for common `fa-*` icons.
- Keep charts accessible; provide textual summaries alongside visual renderings.

## Accessibility

- Maintain contrast ratios WCAG AA or better (verify against the dark and light theme variants).
- Ensure forms include ARIA descriptions (`aria-describedby`) for MFA inputs and tooltip text.
- Provide a skip-to-content navigation link at the top of the page.

## Export Styling

- HTML/PDF exports inline `app.css` directly into the `<style>` tag using `export_css` so downloaded reports render offline without CDN assets.
- Navigation and action buttons are hidden during export via the `export_mode` template variable.

## Future Work

- Continue consolidating BIA, CSA, and threat module templates into shared partials under `scaffold/templates/partials/`.
- Document the full component catalogue once partials are extracted.
