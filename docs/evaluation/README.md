# Evaluation of the pilot

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

## What this page answers

- Which documents hold the numbers, the method and the limits of the pilot evaluation?
- Why do some of them carry no phase banner of their own?

`docs/evaluation/` belongs to the pilot. It stays at this path because the publication manifest pins the paths of its files.

## Documents

| Document | Content | Phase banner |
|---|---|---|
| [Test results](test-results.md) | The canonical number table: measured, estimated, pending and open values, each with its source | Own banner |
| [Limitations](limitations.md) | What the tests and the evaluation rounds do not show, the safeguards and their limits, the interim rules and what was not built | Own banner |
| [Evaluation methodology](methodology.md) | How Cohors measures triage quality: kinds of evidence, scoring by error direction, data sets, gold answers and reproduction | This page; SHA-pinned |
| [Cleanroom evaluation r10 and r11](agent-quality-r10-r11.md) | Report of the cleanroom evaluation r10 and r11, completed on 2026-11-27 | This page; SHA-pinned |
| [Artifacts r10 and r11](artifacts/r10-r11/) | Metrics, per-signal results, diagnostics, frozen gold scoring and the publication manifest | — |
| [Fixture identity mapping](artifacts/r10-r11/projection-mapping.md) | The markers that replace retired fixture labels in the published artifacts | This page; SHA-pinned |

## SHA-pinned files

[`publication_manifest.json`](artifacts/r10-r11/publication_manifest.json) pins the SHA-256 values of `methodology.md`, `agent-quality-r10-r11.md` and `artifacts/r10-r11/projection-mapping.md`, together with the artifact files. These files stay byte-identical, so they carry no phase banner; this page carries it for them. Their links to pages that moved in v1.0.3 resolve through the stubs at the old paths, and these stubs stay permanently.

## Related

- [Pilot](../pilot/README.md)
- [Phase register](../decisions/phase-register.md)
- [Documentation index](../README.md)
