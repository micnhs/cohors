# Publication-only fixture identity mapping

This release applies one deterministic mapping to retired fixture identity
labels in the evaluation report, diagnostic and citation text, gold snapshots,
and expert-review CSV/XLSX. The complete source-to-marker mapping is retained
with the private projection evidence; this document does not repeat the
replaced labels.

| Marker | Meaning |
|---|---|
| `[FIXTURE_PRODUCT_A]` | Distinct measured fixture product label A |
| `[FIXTURE_PRODUCT_B]` | Distinct measured fixture product label B |
| `[FIXTURE_PRODUCT_C]` | Distinct measured fixture product label C |
| `[FIXTURE_PRODUCT_D]` | Distinct measured fixture product label D |
| `[FIXTURE_LOT_A]` | Fixture lot prefix associated with product label A |
| `[FIXTURE_LOT_B]` | Fixture lot prefix associated with product label B |
| `[FIXTURE_LOT_C]` | Fixture lot prefix associated with product label C |
| `[FIXTURE_LOT_D]` | Fixture lot prefix associated with product label D |
| `[FIXTURE_DEVICE_MODEL_A]` | Fixture device-model label associated with product label A |
| `[FIXTURE_ORGANIZATION_A]` | Distinct fixture organization label |
| `[FIXTURE_CLINIC_A]` | Distinct fixture clinic label |

The markers are technical editorial notation, not proposed product,
manufacturer or institution names. The offline collision check covers current
master-data labels and prefixes, the glossary, application enums/message codes,
and the report's clinical and AI terminology. `DEVICE_MODEL` identifies an
implant model, not an AI model. The markers do not convey an MDR legacy-device
status. No external brand search or other external access was performed.

Uppercase `[FIXTURE_...]` markers identify substitutions made for publication.
Lowercase annotations such as `[pseudonymised]` and `[redacted]` originate in the
source. All substitutions, including those inside model, judge and expert
quotations, use square brackets. Capitalization variants of the same retired
product label share a marker; clinic labels are matched case-sensitively as
whole names. Current names, current lots and existing source annotations are
not replaced.

Numeric lot and device-model suffixes remain attached to their marker without
alteration. The same mapping applies inside fixture filenames and source IDs.
These projected references identify measured private inputs symbolically;
they are not replacement files or a prescription to replay the evaluation.
The distinction between fixture labels and current master-data identities is
retained rather than repaired.

For both upload-set gold interpretations, `source_docs` and `generator` retain
their `evals/fixtures/upload-test-2/` paths and identify them in English as paths
in the private working repository. The private branch annotation is removed.
Renamed material under `samples/documents/upload-test-2/` in this release is not
asserted to be identical to the measured source version. These are provenance
metadata changes only; the expected answers are unchanged.

All measured numbers, category/deadline decisions, coding judgments, citation
verdicts and expert-grading fields are preserved. The CSV and XLSX review cells
remain equivalent. Chart OCR checks labels only; it is not a source for
measurement values. Chart bytes are retained when no retired label is found.

The [publication manifest](publication_manifest.json) retains the original and
measurement-projection hashes and adds separate release-projection hashes.
The [validation record](publication_validation.json) links the earlier
measurement validation to this projection's offline checks; the
[finalization record](finalization.json) preserves the earlier completion and
power-release evidence. File hashes, byte counts and newly added provenance
metadata necessarily differ; the scientific values do not.
