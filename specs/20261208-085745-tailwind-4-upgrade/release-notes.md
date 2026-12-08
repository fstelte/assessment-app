# Release notes: Tailwind CSS 4

Version `2026.12.2`, together with
[impact areas from the threat model](../20261208-063256-threat-risk-impact-areas/release-notes.md).

## What's new

- **Tailwind CSS 4.3.5** replaces 3.4.10. The app works the same; some details look
  different.
- **Missing badge colours are back.** Some BIA, CSA and DPIA badges had no background or
  the wrong text colour, because their classes were missing from the stylesheet.

## Check before you upgrade

**Minimum browsers: Chrome or Edge 111, Safari 16.4, or Firefox 128.** Pages may look
broken in older versions. This also applies to anyone who opens an HTML export made with
this release.

## What looks different

- Some colours are brighter, most visibly red and green.
- Shadows and the blur behind dialogs are stronger.
- Badges and some spacing are slightly tighter.
- Some rows and buttons now get a background when you point at them.
- A column on the admin controls page is narrower, as intended.
- In high-contrast mode, some fields no longer show an outline when selected.

## Upgrade

- No migration and no new settings.
- The Docker build downloads a larger Tailwind binary (about 109 MB) and removes it
  afterwards.
- If your build sets `TAILWINDCSS_VERSION` or `TAILWIND_VERSION` to a 3.x version, remove
  it. The new stylesheet source does not work with Tailwind 3.

## For developers

- `tailwind.config.cjs` is gone. The configuration is in
  `scaffold/static/css/tailwind.css`.
- The [UI style guide](../../docs/ui_styleguide.md#tailwind-build) has the build command
  and the rules that changed for templates.

## Known limitations

The pages were compared in Chromium only, not in Firefox or Safari.

These problems existed before this release:

- The maturity PDF has no styling, and the incident PDF has dark text on a dark
  background. Use the HTML export instead.
- The Export button on a security plan is hard to see in the light theme.
- The Edit buttons for authentication methods and information labels in the admin
  section do not open.
- Creating a threat scenario from the library gives a server error.
