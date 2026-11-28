# ADR-NNN: Decision title

> **Phase:** {phase, for example Pilot (as built)} · **Status:** {status in that phase, for example Implemented} · **As of:** {YYYY-MM-DD}

<!--
How to use this template
- Copy it to ADR-NNN-short-title.md and register the record in README.md (index) and in phase-register.md.
- Keep the section order. Replace every {curly-brace} placeholder; delete these comments.
- Document a decision that was actually taken. Record the day of the decision under "Decided" ("not recorded" if
  no source gives it) and the day it was first implemented under "Implemented". A decision that is adopted but not
  implemented yet shows "— (not implemented before publication, *open*)" there.
- Cite files, tests and dates, never commit hashes or branch names: the published snapshot is a single commit. Name
  a measured value by the deployment it ran against, for example "pilot deployment of YYYY-MM-DD".
- Where the repository does not evidence a rationale, write it as an AUTHOR-INPUT comment instead of a claim.
- Label every number as measured, estimated, observed, configured, PENDING or open, with source and date (see the
  conventions in README.md). Canonical evaluation values live in
  ../evaluation/test-results.md; copy them verbatim. Costs are linked, never copied (../pilot/installation/cost-model.md).
- Cite ISO standards by clause number with your own paraphrase only; never quote standard text.
-->

## What this page answers

- Which post-market surveillance (PMS) obligation drives this decision?
- Which options were compared, against which criteria, and which one won?
- What does the decision cost, how is it evidenced, and when should it be revisited?

**PMS link.** {Process step, for example complaint intake, reportability decision, submission of a manufacturer
incident report (MIR)}. Driving obligation: {for example MDR Art. 87(3)}. Accountable role: {for example RA reviewer,
PRRC, QA}.

| Field | Value |
|---|---|
| Status | {Proposed \| Accepted \| Superseded by ADR-NNN \| Deprecated} |
| Phase | {Pilot (as built) \| Pilot target \| Production}; status per phase: [phase register](phase-register.md) |
| Decided | {YYYY-MM-DD, or "not recorded"} |
| Implemented | {YYYY-MM-DD (what was first implemented), or "— (not implemented before publication, *open*)"} |
| Last amended | {YYYY-MM-DD (what changed), or "not amended"} |
| Priority | {Must \| Should} |
| Decision owner | Project owner |

## Context

{Facts only: which problem in the PMS process forced a decision, and what constrained it. Link files and tests.}

## Decision drivers

| ID | Driver | Origin |
|---|---|---|
| D1 | {criterion phrased as a requirement} | {obligation, standard clause or requirement document} |
| D2 | {...} | {...} |

## Considered options

1. **{Option A}** (chosen)
2. **{Option B}**
3. **{Option C}**

| Driver | Option A | Option B | Option C |
|---|---|---|---|
| D1 | Strong | Partial | Weak |
| D2 | {...} | {...} | {...} |

Rating scale: **Strong** meets the driver as built. **Partial** meets it only with extra effort or workarounds.
**Weak** does not meet it. **Not permissible** conflicts with a legal obligation and excludes the option.

## Decision

{One or two paragraphs: what was chosen and why it wins on the drivers. Mark unevidenced reasoning as AUTHOR-INPUT.}

## Consequences

**Positive**

- {...}

**Negative**

- {At least one. Name the cost, the residual risk or the lock-in honestly.}

## Evidence

| What it shows | Kind | Where | Date |
|---|---|---|---|
| {...} | {code \| test \| measurement \| document} | {path or test name} | {YYYY-MM-DD} |

## Revisit when

- {Observable trigger, for example a new MDCG revision, a module declared functional, a measured regression.}

## Sources

- {Title}, {issuer}, {version or date}. {link}. Retrieved {YYYY-MM-DD}.

## Related

- [Decision index](README.md)
- {links to related ADRs and documents; German documents marked "(German)"}
