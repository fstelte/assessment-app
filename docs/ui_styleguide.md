# UI Style Guide

The scaffold application uses **Tailwind CSS** (standalone CLI build) with a dark-mode-first design. Bootstrap was removed entirely in release 2026.2.12. The compiled output is `scaffold/static/css/app.css`, generated from `scaffold/static/css/tailwind.css` (see [Tailwind Build](#tailwind-build)).

## Theme System

- Dark mode is the default. The `<html>` element receives the `dark` class and a `data-theme="dark"` attribute, both driven by the user's `theme_preference` profile setting.
- CSS custom properties under `[data-theme]` selectors expose surface colours (`--color-surface`, `--color-surface-hover`, `--color-border`, `--color-text`, `--color-muted`) so components remain theme-neutral.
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

- Font Awesome (free, CDN) is loaded in the base template for common `fa-*` icons.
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
