# PDF exports

The app makes PDFs with [WeasyPrint](https://weasyprint.org/), a library that lays out HTML
and CSS. There is no browser: no script runs, and nothing outside the document is loaded.
Only `data:` addresses work.

## Two layouts

| `PDF_EXPORT_LAYOUT` | Page | Look |
| --- | --- | --- |
| `screen` (default) | one long page, 1280 px wide | like the page on screen, in the user's theme |
| `print` | A4 with page numbers | from print templates and a stylesheet you can replace |

The setting applies to every PDF of the app. HTML and CSV exports do not change.

A PDF page can be at most 14,400 pt (200 inch) high in many readers. A longer `screen` export
continues on a second page.

## Your own house style

1. Make a folder with any of these parts:

   ```
   house-style/
     pdf_print.css                      replaces the built-in stylesheet
     templates/pdf/document_frame.html  cover, page header, table of contents
     templates/bia/context_detail.print.html   replaces one print template
     fonts/                             .ttf, .otf or .ttc files
   ```

2. Mount it read-only in the `web` **and** the `worker` container, and set the two settings:

   ```
   PDF_EXPORT_LAYOUT=print
   PDF_EXPORT_CUSTOM_DIR=/house-style
   ```

   ```yaml
   volumes:
     - ./house-style:/house-style:ro
   ```

3. Restart both, and check what the app found:

   ```bash
   docker compose exec web flask pdf-export-info
   ```

The user `app` (uid 10001) must be able to read the files. A missing or empty folder, or an
unknown layout, stops the start with a message that names the setting. After a change in a
template, restart the containers. A change in the stylesheet or the fonts works at once.

Start from the built-in files: [pdf_print.css](../scaffold/static/css/pdf_print.css) and
[document_frame.html](../scaffold/templates/pdf/document_frame.html).

A file in `templates/` only replaces a print template (`pdf/…` or `….print.html`). It can
never replace a page of the app.

### Example

A cover, a table of contents and a page header in the house font:

```css
@page {
  size: A4;
  margin: 45mm 25mm 20mm 28mm;
  @top-left { content: element(details); vertical-align: top; padding-top: 12mm; }
}
@page :first { margin: 0; @top-left { content: none; } }

html { font: 9.5pt/14pt "House Sans", Arial, sans-serif; }
.frame-cover { background: #123456; box-sizing: border-box; break-after: page; color: #fff; height: 297mm; padding: 60mm 28mm; }
.frame-header, .doc-head { display: none; }
.frame-details { position: running(details); }
.page-number::after { content: counter(page) " / " counter(pages); }
.toc { break-after: page; }
.toc a::after { content: leader(".") target-counter(attr(href), page); }
```

### Logos

Put a logo in the stylesheet or in `document_frame.html` as a `data:` address, for example
`background: url("data:image/svg+xml;base64,…")`. Files and web addresses are not loaded.

### Fonts

- Put the font files in `fonts/` and use the name of the font in the stylesheet
  (`font-family: "House Sans"`). No `@font-face` is needed. `flask pdf-export-info` lists the
  names.
- A font that is not there is skipped; the next name in the list is used.
- The fonts are only used for the `print` layout. PDFs in the `screen` layout do not change.
- The image has these fonts: Liberation Sans, Serif and Mono (as wide as Arial, Times New
  Roman and Courier New), FreeSans, FreeSerif, FreeMono, WenQuanYi Zen Hei, IPA Gothic and
  Mincho, and Noto Color Emoji.
- Font files are not in the repository or the published image. Check that the licence of a
  font allows use on a server and embedding in documents. That is up to who deploys the app.

## The classes

These names are the agreement between the print templates and a stylesheet.

| Class | What it is |
| --- | --- |
| `.document-frame` | everything from `document_frame()`; hidden by the built-in stylesheet |
| `.frame-cover`, `.frame-header`, `.frame-details` | cover, page header, table with details |
| `.frame-kind`, `.frame-title` | kind of document, name of the subject |
| `.frame-date`, `.frame-classification`, `.frame-page` | rows of `.frame-details` |
| `.page-number` | empty cell for the page number |
| `.toc`, `.toc-title` | table of contents; hidden by the built-in stylesheet |
| `.doc-head` | heading at the top of the document |
| `.doc-title`, `.subtitle`, `.eyebrow` | title, line under it, small line above it |
| `.doc-tags`, `.tag`, `.tag-classification` | labels, and the information label |
| `.doc-meta` | table with date, owner and other details |
| `.section`, `.section-head`, `.section-body` | a section with its heading |
| `table.grid` | table with column headings; `.compact` when it has many columns |
| `table.kv` | labels with a value |
| `.metrics`, `.card`, `.metric` | numbers next to each other; a card also stands alone |
| `.impact[data-impact=…]` | a level: `insignificant`, `minor`, `moderate`, `major`, `catastrophic`, `low`, `medium`, `high`, `critical`, `prohibited`, `high-risk`, `n/a` and others |
| `.badge` | a status |
| `.qa`, `.answer` | a question with its answer |
| `.text-block` | text of a user; keeps its line breaks |
| `.note`, `.muted`, `.small` | remark, less important text, small text |
| `.radar` | the chart of Cloud Sovereignty |

## Print templates

A print template stands next to the normal template: `bia/export_all_tiers.html` has
`bia/export_all_tiers.print.html`. It gets the same variables, plus `print_css` and
`export_date`. It extends `pdf/base.print.html`, sets `doc` and fills the block `body`:

```jinja
{% extends "pdf/base.print.html" %}
{% from "pdf/parts.html" import headings, section %}
{% set doc = {'eyebrow': 'Report', 'title': item.name, 'meta': [('Owner', item.owner)]} %}
{% block body %}
{% call section(toc, 'Components') %}
<table class="grid">{{ headings(['Name', 'Tier']) }}…</table>
{% endcall %}
{% endblock %}
```

`doc` has `eyebrow` and `title`, and optionally `subtitle`, `classification`, `tags` (a list)
and `meta` (a list of label and value). `section()` also adds the section to the table of
contents. `pdf/parts.html` has the macros `section`, `facts`, `headings`, `metrics`, `impact`
and `empty`.

`document_frame.html` has two macros, with these arguments:
`document_frame(kind, title, date, classification=none)` and `table_of_contents(entries)`,
where an entry has an `id` and a `title`.

To add an export:

1. In the route, use `render_export_template(name, as_pdf=…, **context)` and
   `html_to_pdf_bytes(html)` from `scaffold.core.pdf_export`.
2. Add the `.print.html` template. `tests/test_pdf_print_templates.py` fails without it.

## The PDF of the tools

The Cloud Sovereignty and AI Act pages send the answers of the questionnaire. The server works
out the result and makes the page and the PDF. It never accepts HTML.

| Setting | Default | Meaning |
| --- | --- | --- |
| `TOOLS_PDF_EXPORT_REQUIRE_LOGIN` | `true` | only signed-in users can export; the pages stay public |
| `TOOLS_PDF_EXPORT_RATE_LIMIT` | `6 per minute; 30 per hour` | per address; above it the answer is 429 |
| `TOOLS_PDF_EXPORT_MAX_BYTES` | `65536` | largest request; above it the answer is 413 |

Every export is in the audit log as `tools.exported`.

## How the `screen` layout works

- `scaffold/core/pdf/css.py` rewrites the Tailwind stylesheet for WeasyPrint and a window of
  1280 × 800 px. The image build does this once and writes `scaffold/static/css/app.pdf.css`.
  Without that file, or when `app.css` has changed, the app does it itself on the first export.
- `scaffold/static/css/pdf_screen.css` has the rules that only a PDF needs.
- `scaffold/core/pdf/widths.py` corrects four width calculations of WeasyPrint. That is why
  its version is fixed; after an update, run `tests/test_pdf_export.py`.
- `docker/fontconfig-local.conf` chooses the fonts. The Kola fonts (Inter, Space Grotesk) are
  not in the PDFs; an export has never been able to load them.
