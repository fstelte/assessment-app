---
feature: alpine-weasyprint
status: implemented
created: 2026-12-29
chunk_size: adaptive
total_tasks: 9
branch: 20261229-alpine-weasyprint
---

# Alpine images and PDF export without a browser: tasks

Design: [design.md](design.md). Decisions: `20261226-2300` … `20261226-2355` in
`.minispec/knowledge/decisions/`. Result and evidence: [release-notes.md](release-notes.md).

## Task list

- [x] **1. Reference set.** All 19 PDFs with Chromium and a test run on the unchanged code.
- [x] **2. Backup and restore on Alpine.** `docker/backup/`, `docker/restore/`,
  `docker/healthcheck.sh`. Pinned base, hashed packages, a date format BusyBox reads.
- [x] **3. Renderer and standard layout.** `scaffold/core/pdf_export.py`,
  `scaffold/core/pdf/`, `scaffold/static/css/pdf_screen.css`, settings.
- [x] **4. Routes and repairs.** All routes use `render_export_template`; BIA side column,
  maturity and incident repaired; unused BIA task and its status route removed.
- [x] **5. Tool export from answers.** `scaffold/apps/tools/`: questions and scoring in
  Python, results from the server, login setting, rate limit, size limit.
- [x] **6. Print layout.** 17 print templates, `scaffold/templates/pdf/`, `pdf_print.css`,
  custom folder with stylesheet, templates and fonts, `flask pdf-export-info`.
- [x] **7. App image.** Three stages on Alpine, user `app`, `docker/check_folders.py`, Tailwind
  checksum, Dependabot.
- [x] **8. Tests and scans.** `tests/test_pdf_css.py`, `test_pdf_export.py`,
  `test_pdf_print_templates.py`, `test_tools_export.py`, `test_supply_chain_pins.py`;
  Trivy and Grype; stack test.
- [x] **9. Documentation.** `docs/pdf_export.md`, `docs/deployment.md`, `docker/README.md`,
  env examples, compose examples, Ansible, history, version 2026.12.5.

## Open

- [ ] Measure the house style of the owner's organisation against the PDF from Word, with the
  real fonts mounted. The material stays outside the repository.
- [ ] First pipeline run on `linux/amd64`.
