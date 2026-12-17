---
type: checklist
domain: general
feature: 20261217-082705-description-configurable-default
created: 2026-12-17
status: completed
---

# General Requirements Quality Checklist

**Purpose:** Validate that the requirements for configurable MTD, RTO, RPO and MASL values are complete, clear and consistent.
**Feature:** Configurable values for MTD, RTO, RPO and MASL (`design.md`, `tasks.md`, decisions 20261217-0829, -0835, -0840 and -0850)

All items are answered. The 14 that were open at first are resolved in decision 20261217-0930-recovery-options-checklist-resolutions.

## Completeness

- [x] CHK001 - Are the default values and the fields that use them listed in full? [Completeness, Design §Default values]
- [x] CHK002 - Are the roles that may change the lists and the audit requirements defined? [Completeness, Design §Admin page]
- [x] CHK003 - Are all ways to save availability values covered, including `update_availability`? [Completeness, Design §Availability forms]
- [x] CHK004 - Is it decided whether `update_availability` stays, given that no page calls it and its outside users are unknown? [Gap, Tasks §Notes]
- [x] CHK005 - Is it specified whether deleting a list value needs a confirmation? [Gap, Design §Admin page]
- [x] CHK006 - Is it specified whether admins can see how many components use a value before they rename or delete it? [Gap, Design §Admin page]

## Clarity

- [x] CHK007 - Is "equivalent" defined precisely enough to decide for any old value whether it is preselected? [Clarity, Decision 0850]
- [x] CHK008 - Is "Not set" explicitly confirmed as a valid choice, given the request that "a value should be selected"? [Clarity, Decision 0829]
- [x] CHK009 - Is the order defined for values with the same length, such as "1 day" and "1 working day"? [Clarity, Design §Data Model]
- [x] CHK010 - Is it specified which durations an admin may enter, such as months, decimals or "immediate"? [Clarity, Design §Admin page]

## Consistency

- [x] CHK011 - Is the rule that "5 working days" differs from "5 days" when preselecting consistent with the rule that they are equal when compared with a tier goal? Choosing "5 working days" with a 5-day goal is stored as "follow tier" and shown as "5 d". [Conflict, Decisions 0835 and 0850]
- [x] CHK012 - Is the mix of notations intentional, with "Follow tier (4 h)" next to the list value "4 Hours"? [Consistency, Design §Availability forms]
- [x] CHK013 - Is the decimal comma in "99,9%" acceptable for English users, given that labels are not translated? [Consistency, Decision 0840]
- [x] CHK014 - Do the rules for saving a value equal to the tier goal match the October decision? [Consistency, Decision 20261021-1655]

## Measurability

- [x] CHK015 - Does each task have acceptance criteria and evidence that can be checked objectively? [Measurability, Tasks]
- [x] CHK016 - Are there concrete examples of values that do and do not match? [Measurability, Design §Validation]

## Coverage

- [x] CHK017 - Is the behaviour defined when an admin deletes every value in a list? [Edge Case, Gap]
- [x] CHK018 - Is the behaviour defined when a value is renamed or deleted while a user has the form open? [Edge Case, Gap]
- [x] CHK019 - Is it specified how the summary export treats MASL when "99.9%" and "99,9%" both occur? It lists each different text today. [Coverage, Gap]
- [x] CHK020 - Is it stated whether the form checks that values fit together, such as an RTO that is longer than the MTD? [Coverage, Design §Not included]
- [x] CHK021 - Are accessibility requirements defined for the "Current value" text and the error, such as linking them to the dropdown for screen readers? [Coverage, Gap]
- [x] CHK022 - Are import, incident plans, migration and downgrade explicitly in or out of scope? [Coverage, Design §Not included and §Validation]

## Summary

- **Total Items:** 22 (all answered)
- **Focus Areas:** completeness (6), clarity (4), consistency (4), measurability (2), coverage (6)
- **Key Gaps Identified (resolved):** working days against tier goals (CHK011), "Not set" as a valid choice (CHK008), the future of `update_availability` (CHK004), changes while a form is open (CHK018)
