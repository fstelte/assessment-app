# Release notes: Alpine images and PDF export without a browser

Version `2026.12.5`.

## What's new

- **PDFs without a browser.** WeasyPrint, a library that lays out HTML and CSS, makes every
  PDF. Chromium, Playwright and Node.js are gone. No script runs while a PDF is made, and
  only `data:` addresses are loaded.
- **Smaller images on a pinned base.** The app, backup and restore images are built on
  `python:3.14.11-alpine3.25`, pinned by digest. The app image went from 2191 MB to 412 MB
  on disk (arm64) and has 80 OS packages instead of 298. The backup image is 121 MB with 42
  packages, the restore image 82 MB with 34.
- **The app no longer runs as root.** `web`, `worker` and `api` run as the user `app` (uid
  10001). The image has no compiler, Poetry or pip.
- **Your own house style for PDFs.** With `PDF_EXPORT_LAYOUT=print` the PDFs are A4
  documents. A deployment can replace the stylesheet, the page frame and the fonts from a
  mounted folder. See [docs/pdf_export.md](../../docs/pdf_export.md).
- **The server makes the results of the tools.** The Cloud Sovereignty and AI Act pages send
  the answers; the server works out the result for the screen and for the PDF.

## Upgrade

1. **Change the owner of the mounted folders once.** They belong to root, because the app
   used to run as root:

   ```bash
   docker compose --env-file .env.production -f docker/compose.prod.yml run --rm --user 0 web \
     chown -R 10001:10001 /app/instance /backups /restore /maintenance
   ```

   Add the folder of `AUDIT_LOG_PATH` if you mount one. If you skip this step, the `web`
   container stops at start and shows the folders and the command.
2. **Leave out `poetry run`** in commands inside a container:
   `docker compose exec web flask db upgrade`.
3. There is no database migration. New settings are optional.

To go back, start the 2026.12.4 image. It runs as root and can use the folders.

## Behaviour changes

- **The tool PDF export asks for a login.** `POST /tools/export-pdf` was open to everyone.
  Visitors who are not signed in see a hint instead of the button. Set
  `TOOLS_PDF_EXPORT_REQUIRE_LOGIN=false` to open it again.
- **The tool PDF export takes answers, not HTML.** Any other field gives a 400. There is a
  rate limit (429) and a size limit (413).
- **The results of the two tools need a request** (`POST /tools/<tool>/results`). The Cloud
  Sovereignty page no longer loads Chart.js from a CDN.
- **`GET /bia/export/status/<job_id>` is gone**, with the background task it reported on.
  Nothing in the app used them.
- **A wrong PDF setting stops the start**, with a message that names the setting.
- **A build with another `TAILWINDCSS_VERSION`** also needs `TAILWINDCSS_SHA256`.

## New settings

| Variable | Default | Meaning |
| --- | --- | --- |
| `PDF_EXPORT_LAYOUT` | `screen` | `screen`: like the page on screen. `print`: A4 from print templates. |
| `PDF_EXPORT_CUSTOM_DIR` | empty | folder with your own `pdf_print.css`, `templates/` and `fonts/` |
| `TOOLS_PDF_EXPORT_REQUIRE_LOGIN` | `true` | only signed-in users can export a tool PDF |
| `TOOLS_PDF_EXPORT_RATE_LIMIT` | `6 per minute; 30 per hour` | per address |
| `TOOLS_PDF_EXPORT_MAX_BYTES` | `65536` | largest request |

`DEV_UID` and `DEV_GID` (default 1000) set the user of the development compose file.

## Security

- **Closed: script execution and SSRF through `POST /tools/export-pdf`.** Anyone who could
  reach the app could have Chromium, as root and without a sandbox, run their HTML and
  fetch internal addresses. Checked on the new image with a page that points at a listener
  on loopback and at a local file through stylesheets, `@import`, fonts, images, SVG,
  frames, objects and attachments: no request arrived, no file was read, no script ran.
- **Roles:** the other 13 routes need a login, as before. **Audit:** their events are the
  same; the tool export now writes `tools.exported`.
- **Pinned and checked:** base image, Python packages of the build and the helpers, and the
  Tailwind binary. Dependabot proposes newer base images and workflow actions.

### Scan results (2026-12-29)

Local arm64 images; Grype 0.124.0 and Trivy 0.76.0, OS and language packages.

| Image | Grype | Critical | High | Trivy |
| --- | --- | --- | --- | --- |
| app, 2026.12.4 | 5873 | 600 | 2153 | 2337 |
| app, 2026.12.5 | 25 | 0 | 2 | 1 |
| backup, 2026.12.5 | 23 | 0 | 2 | 0 |
| db-restore, 2026.12.5 | 23 | 0 | 2 | 0 |

- **The two high findings** are CVE-2026-154739 and CVE-2026-154740 in `sqlite-libs`. This
  package belongs to the Python image. Alpine has no fixed package yet; the weekly build
  picks it up. The 23 findings are the same in all three images: 14 in `sqlite-libs` and 9
  in Python.
- The app image adds one finding in `pixman` (CVE-2023-37769) and one in Pillow
  (CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9), both without a fix.
- Trivy does not report Alpine findings that have no fix yet, and does for Debian. Part of
  the drop in Trivy is that difference.
- **Neither scanner sees** CVE-2026-152871 in python3-saml 1.16.0, which the dependency scan
  of the pipeline reported. There is no fixed version. The base image does not change that.

## How the PDFs compare with the old ones

All 19 PDFs (14 routes with their variants) were made with the old image (Chromium) and the
new one from the same data. The 17 route PDFs were made in both themes, with the same result
in each. The two tool PDFs follow no theme setting.

| # | PDF | Page (pt), old → new | Words | Result |
| --- | --- | --- | --- | --- |
| 1 | BIA item | 1002 × 2914 → 960 × 2758 (−5.3%) | same | changed on purpose |
| 2–7 | eight BIA overviews | same size within 1 pt | same | same: within 0.3 pt |
| 8 | SSP | 960 × 4767 → 4794 (+0.6%) | same, plus ten bullets | line breaks |
| 9 | CSA, both modes | same size within 1 pt | same | same: within 0.1 pt |
| 10 | Maturity | 960 × 2256 → 2432 (+7.8%) | without "Download PDF" | repaired |
| 11, 12 | Threat, STRIDE (direct and queued) | 960 × 2074 → 2012 (−3.0%) | same | slightly shorter |
| 11b | Threat, PASTA | 960 × 1518 → 1460 (−3.8%) | same | slightly shorter |
| 13 | Incident scenario | 960 × 608 → 608 | labels translated | repaired |
| 14 | Cloud Sovereignty | 1378 → 1371 high (−0.5%) | plus chart labels | chart redrawn |
| 14b | AI Act | 1785 → 1789 high (+0.2%) | plus the title | title shown |

Each PDF takes at most 1.9 seconds on the test machine. Gunicorn stops a request after 30.

### Differences that are meant

- **BIA item.** The side column covered the last columns of the component table. The three
  cards now stand under the tables and the tables use the full width. The page is as wide as
  the other exports.
- **Maturity.** The old PDF had no styling and showed a "Download PDF" link.
- **Incident scenario.** Dark text on dark cards, and translation keys instead of the labels
  for RTO and RPO.
- **AI Act.** The title of the classification was hidden by a mistake in the print rules.
- **Cloud Sovereignty.** The labels of the radar chart were cut off. They are text now.

### Differences that come with WeasyPrint

- Cards have no shadow: WeasyPrint draws a blurred shadow with visible seams.
- List bullets are text, so they come along when text is copied from the SSP.
- A line can break at another word, because the rules for hyphens differ.
- The threat reports are 3 to 4% shorter: their templates set no line height.
- Italic text in WenQuanYi Zen Hei stands upright, and two headings of the tool PDFs with
  weight 800 are not bold. That font has no such styles and WeasyPrint does not imitate them.
- The ⚠ sign in the PASTA report comes from FreeSerif instead of FreeSans.
- An export longer than 14,400 pt continues on a second page. Many readers cannot open a
  longer page.

### Known and not changed

- The CSA export in the light theme has dark cards with dark text, in the old PDF too.
- On the AI Act page, the "none" button stays marked after another choice. The answers that
  are sent are right.

## Verification

- **Test suite:** 1147 passed, 60 failed, 18 skipped. On the unchanged code: 1053 passed and
  the same 60 failed. The skipped tests need a PostgreSQL address.
- **Stack test** with the new images, PostgreSQL 18 and Redis: the start stops with a clear
  message when a folder belongs to root and works after the `chown`; migrations; a queued
  PDF by the worker; the API; a backup with its healthcheck (fresh and stale); a restore.
- **SAML building blocks:** a signed response is accepted and a changed one refused.
- **Scoring of the tools:** 550 random sets of answers give the same scores and texts as the
  old JavaScript. Both pages were clicked through in a real browser.
- **House style:** a neutral example with a cover, table of contents, page header and its own
  font, for the 17 route PDFs. The fonts of the standard PDFs do not change when the
  folder is mounted.

### Not done

- **The house style of the owner's organisation**, measured against the PDF from Word. The
  template, the PDF and the fonts were not on this machine.
- **`linux/amd64`**, which the pipeline builds. The images were built and tested on arm64.
- **A run of the pipeline**, and a sign-in at a real identity provider.
- **`graphify update .`**: graphify is not installed here.
