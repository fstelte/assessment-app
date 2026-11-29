---
type: decision
id: 20261129-1312-control-csf-function-field-and-datasets
date: 2026-11-29
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/csa/models/control.py
  - scaffold/apps/csa/services/control_importer.py
  - scaffold/apps/admin/forms.py
  - scaffold/apps/admin/templates/admin/controls.html
  - scaffold/apps/admin/templates/admin/control_edit.html
  - iso_27002_controls.json
  - nist_sp_800-53r5_controls.json
tags: [csa, control, csf, import]
participants: [Ferry Stelte, Claude]
---

# A control has one optional NIST CSF 2.0 function, set in the datasets and editable by admins

## Context

Controls need a category: Govern, Identify, Protect, Detect, Respond or
Recover (the NIST CSF 2.0 functions). The importer already uses the word
`category` internally for the JSON `domain`, so we use a different name.

## Decision

- `Control.function`: a nullable enum `CsfFunction` with the values `govern`,
  `identify`, `protect`, `detect`, `respond`, `recover`. There is one function
  per control. NULL means "not classified", and the reduction is then 0.
- Datasets: the ISO JSON gets a `"function"` key per control. The NIST text
  file gets a `function <Name>` line per control. Claude proposes the values
  (NIST: a default per family plus exceptions per control) and the engineer
  reviews the diff.
- Importer: reads `function` without regard to case. An unknown value is an
  import error for that entry. When the key is present it overwrites the
  stored value, the same way description is handled today. When it is absent
  the stored value is kept.
- Admin: the control list shows a function column, and the control edit form
  gets a function select.
- Existing installations: the migration adds the column as NULL. Admins
  re-run the built-in import to fill it. This goes in the release notes.

## Consequences

- ✅ Simple to filter and display. One function per control matches the
  request ("is of a category").
- ⚠️ Some controls fit several functions (for example IR-4 is Respond and
  Recover). We pick the main one.
- ⚠️ Re-importing overwrites a function that an admin changed by hand.
