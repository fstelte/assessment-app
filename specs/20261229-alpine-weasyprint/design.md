---
feature: alpine-weasyprint
status: implemented
created: 2026-12-29
branch: 20261229-alpine-weasyprint
decisions:
  - 20261226-2300-pdf-export-weasyprint-no-browser
  - 20261226-2305-alpine-pinned-base-images
  - 20261226-2310-pdf-two-layouts-screen-and-print
  - 20261226-2330-tools-export-login-by-default
  - 20261226-2335-tools-export-server-renders-from-answers
  - 20261226-2340-remove-unused-bia-pdf-task
  - 20261226-2345-repair-maturity-and-incident-pdf
  - 20261226-2350-standard-pdf-keeps-the-fonts-of-the-current-exports
  - 20261226-2355-app-image-runs-as-non-root
---

# Alpine images and PDF export without a browser: design

## Overview

Three things change together, because each makes the next possible:

1. **PDF export without a browser.** Playwright and its Chromium leave the app.
   WeasyPrint renders every PDF.
2. **Alpine base images.** Without Chromium nothing ties the app image to glibc,
   so all three images (app, backup, restore) move from `python:3.14-slim-trixie`
   to a pinned Alpine release.
3. **`POST /tools/export-pdf` is closed.** Today anyone who can reach the app can
   have a root-owned, unsandboxed Chromium process run their HTML and JavaScript
   and fetch internal addresses (SSRF). After this change no script runs and no
   address is fetched.

On top of that a deployment can give the PDFs its own house style, with its own
fonts, without rebuilding the image.

The design and its decisions were made on 2026-12-26. The code of that session was not
available any more; it was built again on 2026-12-29 from this design. Where the new build
differs, this document describes the new build.

Starting point (commit `4509ffd`, version 2026.12.4): 19 different PDFs from 14 routes. All
are one long page of 960 pt (1280 px) wide, except the BIA item export, which is 1002 pt
wide. None of them uses the Kola fonts (Inter, Space Grotesk): the stylesheet is inlined in
the export and its relative font addresses cannot be loaded, so the fonts are the defaults
of the image (WenQuanYi Zen Hei, Liberation Sans, and Liberation Serif for the unstyled
maturity report).

## Goals and non-goals

- **A. Images:** app, backup and restore on Alpine, pinned by tag and digest; no
  Chromium, Playwright or Node; no compiler or Poetry in the final image; the app
  image runs the web app, the RQ worker and the API service.
- **B. PDF export:** WeasyPrint only; nothing is loaded from outside the document
  (only `data:`); `html_to_pdf_bytes(html)` stays the one entry point.
- **C. Standard layout:** the PDFs look like today's, for all 14 routes. One
  wanted difference: the BIA side column no longer covers the component table.
- **D. Custom layout at deployment:** own stylesheet, own page frame and own fonts
  from mounted folders, for all 14 routes.
- **E. Security:** no script execution, no fetching; size limit and rate limit on
  `POST /tools/export-pdf`.

Not in this change: things found earlier that do not touch the conversion (status
route of the asynchronous threat export, audit
`format` values, Chart.js from a CDN, CSV formula escaping, the BIA debug route).

## Constitution check

| Principle | How this change meets it |
| --- | --- |
| I. Module boundaries | Rendering is shared by seven modules and lives in `scaffold/core/`. Print templates live beside each module's own export template. |
| II. Security and audit | See "Security". Roles are unchanged for routes 1–13. Route 14 changes who can export only if the login decision says so. Audit events are unchanged. |
| III. Tests | New pytest files for the CSS conversion, the renderer, the fetch block, the limits on route 14, the settings check at start-up and the print templates. The whole suite is compared with a run on the unchanged code. No schema change, no migration. |
| IV. UI and localisation | Print templates use the same translation keys as the screen templates. No new UI text except the messages of route 14. |
| V. Operations | `docker/README.md`, `docs/deployment.md`, both env examples, the compose examples and the Ansible env template change in the same change. |

## Components

### 1. Renderer: `scaffold/core/pdf/` and `scaffold/core/pdf_export.py`

```
scaffold/core/pdf_export.py   entry point for the app: html_to_pdf_bytes(),
                              render_export_template(), init_pdf_export()
scaffold/core/pdf/css.py      rewrites the Tailwind stylesheet for WeasyPrint
scaffold/core/pdf/render.py   HTML -> PDF bytes, two layouts, fetch block
scaffold/core/pdf/widths.py   four corrections to width calculations of WeasyPrint 70.0
```

`scaffold/core/pdf/` imports nothing from the app, so it can be used and tested on
its own.

**Fetch block.** Every render uses
`URLFetcher(allowed_protocols=("data",), allow_redirects=False)`. `http:`,
`https:`, `file:` and `ftp:` addresses are refused wherever they appear: images,
stylesheet links, `@import`, `@font-face`, attachments, SVG images. A refused
address is skipped; the PDF is still made. WeasyPrint has no JavaScript engine.

**WeasyPrint is pinned to one version** (`weasyprint = "70.0"`). The standard
layout measures the content through `Page._page_box`, which is not public, and
the CSS conversion is tuned against this version. A test fails when either stops
working, so an upgrade is a deliberate step.

### 2. Standard layout ("screen")

The export HTML and its inlined Tailwind stylesheet are used as they are, so the
PDF keeps looking like the page.

- `css.py` rewrites the stylesheet for a browser window of 1280 × 800 px:
  width rules (`sm:`, `lg:`) are applied or dropped, nested rules are written
  out, selectors WeasyPrint does not know are removed from their lists,
  `@property`, `color-mix()`, `clamp()`, `position: sticky` and window units
  (`vh`, `vw`) are worked out.
- The conversion of `app.css` runs once, in the image build, and is written to
  `scaffold/static/css/app.pdf.css`, tied to its source by a hash. At run time
  the result is looked up by that hash. Any other stylesheet (route 14, a
  developer's checkout) is converted on the spot and cached in the process.
- `scaffold/static/css/pdf_screen.css` holds the rules added after the export's
  own: what a PDF needs (no scroll boxes, full-width tables) and what WeasyPrint
  does differently from a browser. It also holds the BIA repair.
- **One layout pass instead of two.** The content is laid out on a very tall page
  and the page is then cut off under the content (`Page.height`). The trial
  rendered everything twice. A second pass happens only when content sticks out
  of the 1280 px window, as a browser would widen the page.
- **Longer than 14,400 pt** (the page size many PDF readers stop at): the export
  is split over pages of that height instead of written as one page no reader
  opens.

**BIA repair.** The three `div`s of the BIA detail layout get the classes
`bia-detail-layout`, `bia-detail-main` and `bia-detail-side`. The screen and the
HTML export do not change. `pdf_screen.css` puts the side column under the main
column in the PDF, its three cards next to each other, so the tables get the full
width.

- The extra page width (1002 pt instead of 960 pt) did not come from the table, as
  the hand-over assumed, but from the decorative glow in the header: the old export
  switched off the header's clipping, so the glow stuck out of the page. The
  clipping is back, as on screen, and the page is 960 pt wide.
- The rule from the trial that made every flex and grid item `position: relative`
  is gone: after the repair it changes no pixel in any export.

### 3. Custom layout ("print")

| | Standard (`screen`) | Custom (`print`) |
| --- | --- | --- |
| HTML | the existing export templates | print templates, one per export |
| Stylesheet | adapted `app.css` + `pdf_screen.css` | `pdf_print.css`, replaceable at deployment |
| Page | one long page, 1280 px wide | A4 with page numbers, or what the stylesheet says |
| Result | as the PDFs are now | decided by the stylesheet |

- **Settings** (through `scaffold.config.Settings`):
  - `PDF_EXPORT_LAYOUT` = `screen` (default) or `print`.
  - `PDF_EXPORT_CUSTOM_DIR` = a folder, mounted read-only, with
    `pdf_print.css` and/or `templates/`.
- **Print templates** sit next to the screen template with `.print.html` as
  ending: `bia/context_detail.html` → `bia/context_detail.print.html`. They take
  the same variables, plus `print_css`. They extend `pdf/base.print.html` and use
  one set of class names (`.doc-head`, `.doc-title`, `.subtitle`, `.tag`,
  `.impact[data-impact]`, `.badge`, `.metrics`, `.card`, `.section`,
  `.section-head`, `.section-body`, `table.grid`, `table.compact`, `table.kv`,
  `.qa`, `.answer`, `.note`, `.text-block`, `.muted`, `.small`, `.toc`,
  `.document-frame`). Those names are the contract between the app and a
  stylesheet and are documented in `docs/pdf_export.md`.
- **`pdf/document_frame.html`** has two macros, `document_frame(...)` and
  `table_of_contents(entries)`: what a house style puts around the text. The
  built-in version is neutral and carries no organisation's details; the built-in
  stylesheet hides it.
- **Routes** call `render_export_template(name, ...)` instead of
  `render_template(name, ...)`. For a PDF in the print layout it renders the print
  template; in every other case the template it was given. `html_to_pdf_bytes`
  recognises a print document by a `<meta>` marker, so the RQ worker, which gets
  rendered HTML, needs no extra argument.
- **Template search order.** The custom folder's `templates/` is searched first,
  but only for print templates (`pdf/...` and `*.print.html`). A file there can
  restyle a PDF; it can never replace a page of the app.
- **Start-up check.** A wrong `PDF_EXPORT_LAYOUT`, a `PDF_EXPORT_CUSTOM_DIR` that
  does not exist or that holds neither a stylesheet nor templates stops the start
  with a message that names the setting.
- **Logos** go into the stylesheet as `data:` addresses. Loading files from the
  custom folder is not offered: "only `data:`" then holds without exception.

### 4. Fonts for a custom layout

- A deployment puts TTF or OTF files in `fonts/` inside its custom folder, mounted
  read-only in the web and the worker container. The stylesheet names the font
  (`font-family: Georgia`); nothing is loaded by address.
- Without the folder everything works; a missing font falls through to the next
  name in the stylesheet's list.
- At start the log lists the font families found there (`flask pdf-export-info`).
- **The fonts are known to the print layout only.** The first idea, a folder that
  fontconfig always searches, would have changed the standard PDFs: their
  templates name Arial and Inter. WeasyPrint reads the fontconfig configuration
  again for every document, from the file named in `FONTCONFIG_FILE`. For a print
  document that is a generated file that includes the system configuration and
  adds the folder. Checked by rendering the 17 standard PDFs with and without the
  folder: `pdffonts` is the same for all of them.
- Font files are not in the repository and not in the published image. Whether a
  font may be used on a server is up to who deploys; the documentation says so.

### 5. `POST /tools/export-pdf` (route 14)

The owner chose the thorough option: the browser posts the answers and the server
makes the HTML (decision 20261226-2335).

- The questions, scoring and texts of both tools live in Python
  (`scaffold/apps/tools/cloud_sovereignty.py`, `ai_act.py`). The page's remaining
  JavaScript gets its data from there.
- `POST /tools/<tool>/results` returns the results screen as an HTML fragment;
  `POST /tools/export-pdf` renders the same results as a PDF. One implementation,
  so screen and PDF cannot differ.
- Every posted value is checked against what the questionnaire can send; anything
  else, an `html` field included, is refused with 400. No route renders
  HTML from a browser any more, so the first design's separate rendering process
  for hostile HTML was dropped again.
- **Login** by default (`TOOLS_PDF_EXPORT_REQUIRE_LOGIN`, decision 20261226-2330),
  **rate limit** (`TOOLS_PDF_EXPORT_RATE_LIMIT`, `6 per minute; 30 per hour`) and
  **size limit** (`TOOLS_PDF_EXPORT_MAX_BYTES`, 65,536 bytes, checked before the
  body is read).
- **Audit:** `tools.exported` with the tool name.
- Both tools have a print template, so a custom layout works for them like for
  every other export.
- The radar chart is inline SVG made by the server; the page no longer loads
  Chart.js from a CDN.

### 6. Images

- **Base:** `python:3.14.11-alpine3.25@sha256:9d944bbb…e193` for all three. A
  fixed Python release, a fixed Alpine release and the digest.
- **App image, three stages:** `base` (what the app needs to run), `build`
  (compiler, `-dev` packages, Poetry, Tailwind) and the final image (`base` plus
  `/opt/venv` and the app). No compiler, Poetry or pip in the final image.
- **Runs as a non-root user** (`app`, uid/gid 10001; decision 20261226-2355). The
  entrypoint checks that the mounted folders are writable and names the one-time
  `chown` when they are not.
- **Build tools are pinned too:** Poetry is installed from a hash-pinned
  requirements file; the Tailwind binary (musl build on Alpine) is checked
  against the SHA-256 from its release before it is run; the `# syntax=` line,
  which pulled an unpinned Dockerfile frontend, is removed.
- **Backup and restore:** Alpine, `postgresql18-client`, their two or three
  Python packages from hash-pinned requirements files, wheels only.
- **Poetry cache:** the cache mount gets an id per base image. Wheels that Poetry
  compiled itself (`lxml`, `xmlsec`) are tied to the libc of the image they were
  built in; with a shared cache a Debian build picked up musl wheels and produced
  an image in which `lxml` could not be imported.
- **How the pin moves.** A pinned digest does not follow new base images; the
  weekly rebuild keeps applying `apk upgrade` inside the pinned release. To move
  to a newer base, `.github/dependabot.yml` proposes the new tag and digest as a
  pull request (Docker and GitHub Actions ecosystems, weekly). `docker/README.md`
  describes the same step by hand.

## Security

- **Closed:** script execution and SSRF through route 14. No route renders HTML
  from a browser. Chromium, Node.js and Playwright leave the image.
- **Reduced:** the app no longer runs as root; no compiler or package installer in
  the images; base image, build tools and the Tailwind binary are pinned and
  checked.
- **Roles and audit:** routes 1–13 are unchanged: a login is required and the same
  audit events are written. Route 14 now needs a login by default and writes
  `tools.exported`. `POST /tools/<tool>/results` is public, like the tool pages.
- **Operational risk:** an existing deployment has to change the owner of its
  mounted folders once; the entrypoint stops with the command when that was
  forgotten. Anonymous visitors lose the tool export until the setting is turned
  off.
- **Remaining:** python3-saml 1.16.0 (CVE-2026-152871, no fixed version yet) is
  independent of the base image. `sqlite-libs` of Alpine 3.25 has findings without
  a fixed package yet. With the login turned off, anonymous visitors can use CPU
  for rendering within the rate limit.

## Validation

- pytest: new tests as listed in the constitution check; full suite compared
  with the run on unchanged code.
- Per PDF, against the Chromium reference of this version: same words in the same
  order (`pdftotext`), same page width, height within 5%, landmark words at the
  same x and within 5% vertically, same fonts (`pdffonts`), side-by-side picture,
  in both themes.
- A hostile document with a script and addresses of a listener on loopback, with `file:`
  attachments, `@import`, `@font-face` and SVG images.
- Images: build, start with PostgreSQL and migrations, worker, API service,
  backup healthcheck, a restore; Trivy and Grype; package count.
- House style: the mechanism is tested with a neutral example and a free font. The real
  house style of an organisation, measured against the PDF Word makes, is still to do:
  that material was not on the machine.

## Decisions taken by the owner (2026-12-26)

1. Login on `POST /tools/export-pdf`: a setting, login required by default.
2. Maturity and incident PDFs: repair.
3. Fonts: the PDFs follow what the Kola app (2026.12.4) produces today, so the
   Kola fonts are not embedded.
4. Route 14: the server builds the HTML from the answers.
5. The unused PDF task in `scaffold/apps/bia/tasks.py`: removed.
6. The app container runs as a non-root user.

## Found on the way

- **Poisoned build cache.** Poetry keeps the wheels it compiles itself in its
  cache. With one cache shared by a Debian and an Alpine build, the Debian image
  got `lxml` built for musl and could not import it. The cache mount now has an id
  per base image.
- **`--tw-x: initial`.** WeasyPrint takes `initial` on a custom property literally.
  Tailwind sets its own variables to `initial` on every element and reads them
  with a fallback (`line-height: var(--tw-leading, ...)`), so every Tailwind line
  height became `normal` and pages came out 2–12% too short. The conversion points
  such a property at a variable that does not exist, which is what `initial` means
  in a browser.
- **Widths in flex rows and tables.** WeasyPrint 70 gives an `inline-flex` box the full
  width, leaves gaps out of the width a flex row asks for, reads `min-width` without
  `box-sizing`, and widens a table until its column percentages fit. `widths.py` corrects
  these four; a test per correction fails when it stops working or is no longer needed.
- **Letter spacing of 0.1em.** WeasyPrint writes letter spacing as gaps. From a
  tenth of the font size a PDF reader takes a gap for a space: "B USINESS". The
  conversion writes 0.096em.
- **Box shadows.** WeasyPrint 70 draws a blurred shadow as a patchwork with visible
  seams. Shadows are off in the standard layout.
- **CSA export in the light theme** has dark cards with dark text, in the old
  Chromium PDF and in the new one alike. It is a defect of the template and was
  left as it is; it is not part of this change.
