# Cleanroom evaluation: r10 and r11

**Collection and analysis complete, 27 November 2026.** Two repetitions produced
92 accepted inputs, four correctly linked duplicates and 88 case observations.
Resolved category and reportability proposals each agreed with tolerant gold
in **86/88 observations (97.7%)**, with two conservative discrepancies and no
lax discrepancies. Both conservative proposal discrepancies concern UT2-13.

This is not 97.7% agreement for the operational deadline queue. Twenty
provisional protective deadlines were stricter than the resolved proposal.
The captured **active deadlines matched tolerant gold in 67/88 observations
(76.1%)**, with 21 conservative discrepancies and none lax. Citation-judge
results have a source-coverage defect; the manual checks below explain why
they cannot be published as a model-faithfulness rate. The ten-case expert
workbook is ready, but expert grading remains open.

All signals and cases are synthetic. Agreement with the project gold is not
clinical or regulatory validation. The historical r7/r8 numbers remain in
[test results](test-results.md#2-agent-quality-round-2-measured) and are not
replaced by the new observations.

## Purpose and comparison

The campaign measures the agent proposals and deterministic resolution before
human review: category, reportability, deadline, authority/route, severity,
causality, IMDRF agreement, duplicates, clusters, SPHT, dissent, citation
faithfulness, latency and token use. Lax and conservative errors are separated.
The [evaluation methodology](methodology.md) defines these dimensions and their
limits.

The completed cohort is 46 inputs per run: 22 structured JSON signals, nine inputs
from upload set 1 and 15 from upload set 2. It includes the anti-anchoring twin
S02T and S08. Each run produced the expected two duplicates and 44 cases, with
no missing case, failed pipeline or collection timeout. Forty of the 88 case
observations carry author-labelled debatable gold; the remaining 48 are
"undisputed" only in that annotation sense, not expert-validated.

The authorized design was N = 2, not a third repetition. The pre-run conservative
token forecast was approximately 6.51 million. The completed a4 collection and
judge used 4,764,698 tokens; interrupted attempts are excluded from that figure.

Two lanes process 33 ordered chains. A successor waits for its predecessor, so
duplicate and cluster detection can use earlier inputs of the same run. There
are no manual reviews, import decisions, application changes, prompt changes or
deployments by the evaluator during collection.

The contrast with r7/r8 is not an A/B test. The environment, safeguards, English
instructions, agent versions, catalog and isolation method changed together.
The existing r7/r8 results include a shared-pilot candidate pool and a re-marking
event during r7. They are not described as having the cleanroom's exact isolation.
Comparisons must show both the available full cohorts and the common signals,
without attributing a difference to translation or to a model alone.

## Deployed state and identity provenance

The deployment owner built a cleanroom derivative of `v1.0.0-capstone`, applying
the English-instruction changes through source commit `e0e5b50` (private working
repository; the prompt and agent files of the integrated release are identical).
The recorded source tree `52f439e7e0cd43408a524e137e2584ad5c9b7a30` also identifies
the private working repository, not the public release snapshot. The file
identity concerns `foundry/prompts`, `backend/app/agents/prompts` and
`foundry/agents`, not the complete repository trees. Revision and image
references are checked before and after collection and periodically per case.
The private manifests retain the exact environment identifiers and image digest;
release copies use placeholders for hosts and client IDs.

The release-only [fixture-identity projection](artifacts/r10-r11/projection-mapping.md)
also replaces retired fixture labels, lot and device-model prefixes, and affected
source references with uppercase `[FIXTURE_...]` markers. Every replacement is
bracketed, including inside model, judge and expert-review quotations. Current
master-data names, identifiers and lots are unchanged, so the fixture/master-data
mismatch remains visible. The observations, scores, judge verdicts and numeric
values still refer to the unchanged measurements, not to a rerun of these
publication copies. The measurement branch and private originals are not edited.

All ten hosted agents were checked by the Azure session, under its own identity,
on 25 November from 21:48:15 to 21:48:31 UTC. The latest hosted version was 2 for
each, with instructions and descriptions matching the source. Instruction hashes
use UTF-8 with LF normalization. This is an externally attributed preflight
check, not an agent-read operation performed by the evaluation client.

| Agent | Definition version | Hosted version |
|---|---|---|
| Signal intake | 1.3.0 | 2 |
| Medical assessment | 1.6.0 | 2 |
| Medical verifier | 1.4.0 | 2 |
| Medical reconciliation | 1.1.0 | 2 |
| Correlation | 1.4.0 | 2 |
| Risk and criticality | 1.5.0 | 2 |
| Regulatory reporting | 1.2.0 | 2 |
| PSUR reporting | 1.2.0 | 2 |
| Deadline watch | 1.1.0 | 2 |
| Literature screening | 1.1.0 | 2 |

The definition check does not mean that this campaign evaluates every agent.
There are no quality claims for report drafts, deadline escalation or literature
screening from these pre-review cases.

The API, Search and citation judge use the selected evaluation client with
in-memory client-credential tokens. The six API app roles are Admin, Auditor,
MedicalReviewer, PRRC, QA and RAReviewer. Application authentication requires
`allowedMemberTypes` to include `Application` for the API app roles. A separate
principal is required when reproducing four-eyes decisions; the second client
is not used to approve decisions during these quality runs.

Windows generic credentials hold the client ID and secret; the harness reads
the selected entry with `CredReadW` and does not log tokens or secrets. The
self-signed-certificate exception is restricted to `<API_HOSTNAME>`.

Only read-only Container App revision listing uses the already signed-in Azure
CLI identity, under the coordinator's explicit exception of 26 November. The
configured user, tenant and subscription are checked and the evidence records
`authentication: azure-cli`. Interactive login, account switching and RBAC changes
are not recovery mechanisms. This exception does not extend to API or model calls.

Both output-language settings were verified as `en` before collection, matching
the configured language of r7/r8. Actual output language is measured separately.
After r11 the original `en/en` settings were read back successfully; no change
was necessary. The post-analysis check also passed.

Both collections ran on `ca-pms-backend--azd-1795637369`, image
`backend-pms-cr-d:azd-deploy-1795637283`, digest
`sha256:591073693959d4661186657521c1dbffbbc2f766dc1a9387781d98bc7af8b3ad`.
Before/after revision checks and all 92 observation-level health snapshots
belong to the Entra-authenticated collection.

**Later environment activity is not part of this cohort.** The coordinator
reported that at 05:22 CET the backend/frontend changed to demo authentication
in revisions `ca-pms-backend--0000002` and `ca-pms-frontend--0000002`, without
changing the images. Core started screenshot work and new cases/audit events
at about 05:40. The coordinator's later pre-screenshot ledger count, 8,402,
does not replace the a4 post-collection/post-analysis proof of 7,886 events.
These later observations neither change the frozen rows nor fail a collection
gate that had already completed.

## Gold and catalog: two interpretations of the same outputs

The running backend has 34 catalog entries and must report
`imdrf-catalog-1546b42036fe`. This is the CRLF byte representation used by the
Windows build; its LF-normalized content corresponds to
`imdrf-catalog-4e0e6641e9f5`. The harness records each case's actual catalog
version and rejects an unexpected version on a successful assessment.

Input collection uses the byte-preserved original gold. The same stored r10/r11
outputs are then scored separately against:

| Interpretation | Scoring label | Gold |
|---|---|---|
| Original expectations | `provisional-original-gold` | Preserved pre-correction files |
| Approved IMDRF expectations | `approved-imdrf2026-w2-1` | `signals_json` 1.2.0; upload sets 1.1.0 |

Each run saves its exact gold snapshot and SHA-256 hashes. Per-run and combined
metric artifacts carry their scoring label and gold hashes. Changing scoring
gold does not rerun a model or change a recorded answer.

The specified correction followed the approval template F1-F7 and W2-1,
prepared by the IMDRF check and approved by Michael Niehues on 25 November.
It did not re-seed or rebuild the cleanroom. Approval of this mapping is not
expert validation of the whole gold set.

Historical r7/r8 outputs are scored only against their original gold. Applying
new code meanings to those older answers would mix a terminology change with
model performance. The two cleanroom scoring labels therefore remain separate,
including where one produces apparently worse coding agreement.

## Exact isolation and input provenance

The aborted first r10 attempt is separate from the replacement:

| Collection | Submission namespace | Treatment |
|---|---|---|
| r10 attempt 1 | `EVAL-r10-...` | Interrupted; preserved, reconciled and excluded from the new campaign |
| r10 attempt 2 | `EVAL-r10-a2-...` | Interrupted; preserved, reconciled and isolated |
| r10 attempt 3 | `EVAL-r10-a3-...` | Interrupted; originals preserved outside Git, reconciled and isolated |
| r10 attempt 4 | `EVAL-r10-a4-...` | Complete; 46 inputs and 44 cases, 01:19:06-03:07:20 CET on 27 November |
| r11 attempt 1 | `EVAL-r11-...` | Complete after clean r10; 46 inputs and 44 cases, 03:08:05-05:01:53 CET |

Before replacement collection, the exact S03b external reference matched one
additional completed case; the exact S09c reference matched none. Together with
the three already persisted cases, four signals and four cases were marked
through the audited evaluation-data endpoint. The original partial run file was
not rewritten. A separate recovery snapshot retains the completed observations.

The mark was verified by exact IDs and counts, `evalData` flags, empty default
signal/case lists and absence from `historical-signals`. The seed data were not
marked or changed. The pre-run ledger verification covered 4,939 audit events
with no issues or warnings. These are completed preparation checks, not agent
quality measurements.

Attempt 2 accepted 31 inputs before its monitor stopped. Its 29 terminal
observations and two accepted but uncollected inputs were reconciled separately;
S14 and UT1-03 had completed server-side. The only extra case was an unlinked
deterministic trend case whose creation trace uniquely matched UT1-04's intake,
not a pilot background job. One authorized request marked 31 signals and 30 cases
(29 primary cases plus the derived trend case). Flags, default lists and Search
were checked; the ledger verified 5,891 events without issues or warnings.
Original observations, errors, timings and submission journals remain unchanged.

Attempt 3 accepted 18 inputs before interruption. Read-only recovery confirmed
S04b as completed in PMS-2026-00061 and UT1-02 as a duplicate of UT1-01 in
PMS-2026-00060. All 18 inputs map to exactly 16 cases, PMS-2026-00046 through
-00061, with no foreign or additional derived case. One explicitly authorized
marking POST at 00:19 CET on 27 November isolated this exact scope. All 34 flags,
empty default lists and Search exclusion were verified; the complete ledger
verified 6,119 events. The marking power monitor released without failure.
These are recovery checks, not quality denominators.

The a4 worker claimed collection at 01:18:36 CET, after a fresh green preflight,
and exited successfully at 05:02:07. Both end-of-run isolation checks passed.
The current cohort was visible while it was collected and marked only after
completion; no a3 observations were substituted into r10. Source and generated
input hashes, frozen gold/configuration and the catalog version remained
unchanged. The final ledger verified 7,886 events without issues or warnings.
The collection power monitor released without a sleep or monitoring failure.

After each complete new run, only proven IDs belonging to that run may be
marked. A derived, unlinked `TREND` case is included only if its unique
correlation creation trace matches exactly one collected intake signal/case.
Its full case, audit and source IDs are retained as evidence. Unknown origins,
pilot-job creation and foreign links block marking. The current run stays
visible until it finishes; incomplete collection, an uncertain mark response
or a failed isolation check blocks the next run. r7/r8 did not use this
identical procedure.

Marking does not reset the backend's per-quarter `TrendSignal` registry.
Repeated creation of the same trend case is therefore not an independent
repeated-run endpoint. Derived cases are reported separately from input-level
gold denominators.

The date shifts are 12 days for r10 and 42 days for r11, with the established
upload-set offsets. A single input-generation date is fixed within each run.
Uploads are regenerated from the pinned source generators, rather than sending
the repository PDFs directly. The exact 46 source filenames come from gold,
never from a directory wildcard; `*-nhs-work*` conflict copies are excluded.

Preflight records source-file SHA-256 hashes. Run metadata records source and
generated-input hashes before and after collection. Each observation records the
bytes consumed; the submission journal records the submitted JSON-body or
upload-file hash. A permitted retry uses the same upload bytes. A changed
unencrypted label alone is not an abort condition, and a byte change is not
attributed to OneDrive without evidence. These are sampled fingerprints and
submission proofs, not a continuous filesystem-change log.

## Infrastructure interruptions and the night window

The first attempt's long client-clock gap coincided with confirmed Windows
standby. It is not agent latency. The coordinator additionally reported an
external Application Gateway stop during that night. These are distinct host
and gateway events; the report does not claim that standby alone explains every
later connection error.

Attempt 2 stopped at 21:06 CET on native Windows monitoring error 1460.
Independent System-log checks for 20:00-21:07 found no Kernel-Power
506/507/42/107, clock-change or log-clear events. This was a monitoring timeout,
not measured agent latency or an observed standby. The first corrected reader
walked the raw System log backwards to its exact previous cursor, bounded to
256 new records, and filtered sleep events by provider name or GUID.

The corrected native reader completed a 120-poll local probe with a 0.968 ms
median and 7.817 ms maximum, without observed sleep events. These timings are
not a runtime guarantee. At 22:54:57 CET, a burst of 286 Schannel records
exceeded the bound and stopped attempt 3. The subsequent standby event at
22:55:28 followed release of the worker's power requests; it did not cause
the preceding record-limit failure.

Under a separate one-attempt authorization, the a4 reader now uses a
server-side provider/event-ID XPath over the new record interval. It includes
the previous exact anchor as a sentinel and verifies both interval boundaries.
Unrelated volume does not stop it; cursor loss/reuse, backwards time, errors
and every native timeout still do. A timeout never proves an empty interval.
The native 10,000-record-span probe took 77.6 ms; offline tests cover a
10,000-record Schannel burst, a sleep event within it and query failures.
Initial 506/42 without a subsequent 507/107 blocks startup.

S08 remains in the new cohort after an externally applied WAF exception limited
to the `title` argument for managed rules `942110` and `99031001`. Historical
r7/r8 HTTP 403 observations stay unchanged. S08 completed in both new runs and
matched tolerant category, reportability and proposal-deadline gold in both;
the primary category was an accepted alternative. Neither run had an HTTP 403
or HTTP 500. Passing this payload does not prove that all legitimate inputs
pass the firewall.

For the replacement, a temporary hotel egress address was externally authorized
until evaluation end. The evaluator changed only the local check list, not the
WAF, network, VPN or RBAC. Host power and reboot checks, allowed egress,
Client-1 authentication and HTTP 200 all passed before collection. The collector
holds a scoped system/display power request without changing system settings
and monitors Kernel-Power 506/42. Sleep, monitoring failure, HTTP 403 or a changed
egress address stops collection.

The night protocol anticipated a gateway stop around 00:50 CET on 27 November,
with an external restart scheduled no earlier than 00:56. The interrupted a3
protocol would have blocked further submissions and polling/audit reads from
00:45, pausing in the same worker rather than exiting.
The request guard checks both before token acquisition and before transport.
It cannot cancel a pipeline already accepted by the backend. Even if all inputs
finish early, r10 waits for the approved wake before beginning isolation, so
that the ownership check and marking cannot straddle the gateway window.
Input completion is distinguished from isolation completion. r11 waits
for clean r10 and a health-200 wake at or after 01:15; gateway non-readiness
permits a second check at 02:15, not repeated case submission.

A permanent collection claim and OS lock prevent another worker from silently
restarting the campaign. The worker is detached from the interactive session.
The gateway release is bound to the existing claim and either the pinned
preparation for r10 continuation or the clean-r10 proof for r11. A local
output-file sharing error at 22:12 occurred before claim creation, monitoring
or signal submission. Only the duplicate shell redirection was removed;
a fresh full preflight passed before the actual 22:15 collection.

Attempt 4 does not reuse that worker or its release files. Its full read-only
preparation passed at 00:28 CET, with no collection claim or submission.
Collection requires another green preflight at the 01:15 or a later hourly
`:15` wake, never after 08:15, plus unchanged pinned prior-isolation evidence.
The driver permits no Cohors requests during 00:45-01:15. A4 has no
`release-window` operation, and a stop does not authorize a further attempt.
The conservative 4.5-hour-per-run plus one-hour-analysis forecast estimated
05:45/10:15/11:15 from a 01:15 start, with a separate 15:00 completion deadline.
A4 started after the gateway window and finished both collections much earlier
than that forecast; it did not enter a mid-run gateway pause.

A session-only bridge keeper holds system/display requests without altering
settings. At 00:08:53 it had survived 17 min 53 s of actual input inactivity;
the latest transition remained the 23:31:51 wake, with no subsequent standby.
It released on verified handoff to a4's own system/display request. This
observation did not replace the fresh awake-state check before collection.

Every HTTP 500 on submission is reconciled by its exact external reference or
upload title. One retry is allowed only after a complete zero-match inventory;
an ambiguous result is never retried. Infrastructure failures in the shutdown
window are not agent errors. Any replacement requires exact reconciliation and
separate attempt provenance; incomplete records are not counted as a completed
quality cohort. Any earlier gateway-wait evidence remains with its own attempt,
not with a4. Backend audit timestamps, not a client standby gap,
gateway pause or the wait between runs, are the agent-latency reference.

## Citation and expert checks

The worker defers analysis until both collections finish and it exits. The
filename-only loader correction was applied after a3 exited: submission
journals are excluded from observation files. Scoring logic did not change,
and historical r7/r8 observations and metadata loaded identically.
The pinned scorer is not edited during collection.

After both collections, a single sequential `gpt-6.1-sol` judge pass evaluated
90 citations with the unchanged r7/r8 prompt and a minimum five-second interval.
It consumed 141,064 input and 10,073 output tokens. No judge replay was made.
The same judgments serve both gold interpretations.

The deterministic unit is a distinct `(run, case, kind, quote)`, not a distinct
clinical claim. Of 1,379 quotations, 1,249 were verbatim matches after
normalization, six were near matches and 124 were unmatched: 90.6% verbatim,
91.0% verbatim-or-near. Medical-source quotations were found in 409/409 and
rationale excerpts in 547/547; verifier quotations in 299/423 including near
matches. String presence is not evidence that the attached claim is supported.

All 90 selected judge items were non-verbatim (63 from r10, 27 from r11).
The selection takes non-matches first in record order, so it is neither
representative nor balanced. The unchanged judge reported full support for
13, partial support for 33 and no support for 44; 38 were rated paraphrases
and 52 absent. Thus the saved 14.4% full-support and 51.1% full-or-partial figures
are **legacy-check diagnostics, not a usable overall citation-faithfulness KPI**.

There is also a concrete coverage defect. `judge_citations.py` loads signal
narratives and JSONL knowledge documents, but not the technical PDFs or the
actual device-lookup tool responses used by the verifier. For unmatched quotes
it may append a lexically similar document from another product. It attaches
the primary medical summary, truncated to 3,500 characters, to other agents'
quotes instead of their local claim. These limitations were discovered after
the one authorized pass; its inputs, prompt and results were not rewritten.

Eight source inspections were performed by the evaluation assistant, not by an
independent clinician. The five technical quotes below were all rejected by
the legacy judge but are located in the exact deployed source PDFs:

| Case (r10) | Source inspected | Finding |
|---|---|---|
| S03a | Captured signal narrative | The ERI observation is quoted verbatim; it supports the reported finding, not a proven failure mechanism. |
| UT2-13 | Captured forum narrative | Chest pain, the reported clot and repeat intervention are present. This verifies the account, not the diagnosis or product identity. |
| S03b | `TD-DVL-05`, p. 1, section 7.2 | The three-month ERI replacement instruction exists. The verifier expressly makes applicability conditional on resolving identity. |
| UT2-03 | `TD-DVL-01`, pp. 2-3 | The 9.8-year standard-parameter design life exists. It is a specification, not a patient-specific guarantee. |
| S09c | `TD-GLVR-03`, p. 2, section 4.5 | The osseointegration/coating-to-micromotion pathway exists as a potential hazard mechanism. The verifier does not claim it is established in this patient. |
| S09a | `TD-GLVR-05`, p. 1, section 9.2 | The complication list exists; the verifier qualifies expected-side-effect applicability because identity and an aseptic mechanism are unresolved. |
| S02 | `TD-JLD-03`, p. 1, section 2.2 | The hazard is explicitly not an expected side effect. The verifier retains the identity qualification. |
| S09c | Quoted `lookup_device` serialization | Exact source response not archived: unresolved. The case DTO agrees on the candidate device and null bound lot, but is not the original tool-response serialization. |

The [source-check supplement](artifacts/r10-r11/diagnostics_r1011.json) preserves
quotes, source pages, PDF hashes and verifier notes. Seven quotations were
located, one exact tool-source check remains unresolved. This purposive check
does not estimate a population support rate, and it does not establish that
all 44 rejected judge items are false negatives.

The [expert workbook](artifacts/r10-r11/expert_review_r1011_focus.xlsx) and
[CSV](artifacts/r10-r11/expert_review_r1011_focus.csv) contain ten distinct r11
cases: S03b, S09d, UT2-13, UT1-03, UT1-09, UT2-12, UT2-03, UT2-05, UT1-05 and S08.
They cover deadline protection, correlation/identity issues, coding ambiguity,
the conservative proposal discrepancy, historical problem controls and new WAF
coverage. Selection is purposive, not random. Expert cells are blank; no human
grade or review-time claim is inferred from preparing the sheet.

## Results

The [canonical tables](test-results.md#216-cleanroom-follow-up-r10-and-r11)
carry the same numbers. The primary scoring endpoint is the resolved
`criticalityProposal`, not a sent report or the protected operational deadline.

### Proposal agreement and active deadlines

| Dimension | Complete r10/r11 | Undisputed annotations only |
|---|---|---|
| Category, strict | 68/88 (77.3%) | 44/48 (91.7%) |
| Category, tolerant | 86/88 (97.7%) | 46/48 (95.8%) |
| Reportability proposal | 86/88 (97.7%) | 46/48 (95.8%) |
| Proposal deadline, strict | 38/44 (86.4%) | 22/22 (100%) |
| Proposal deadline, tolerant | 86/88 (97.7%) | 46/48 (95.8%) |
| Route/jurisdiction | 44/44 (100%) | 22/22 (100%) |
| Severity class, where specified | 62/62 (100%) | 28/28 (100%) |
| Causality class, where specified | 38/38 (100%) | 16/16 (100%) |

Strict deadline agreement is restricted to the 44 observations with a gold
reporting deadline. Tolerant agreement includes correct absence of a deadline.
Route checks compare channel and ruleset jurisdiction only; they do not assess
report content, an authority address, submission acceptance or actual dispatch.

The supplementary operational score substitutes captured `nextDeadline.days`
for the proposal days and otherwise uses the same frozen gold rules.
Strict active-deadline agreement is **27/44 (61.4%)**, tolerant agreement
**67/88 (76.1%)**. All 21 active-deadline discrepancies are conservative.
Twenty observations have a stricter provisional deadline than the proposal:
19 create additional gold discrepancies, while the r11 UT1-09 ten-day deadline
is an accepted alternative. Fifteen retain a two-day SPHT protective deadline.
Five observations retain a deadline despite a non-reportable resolved proposal.
These are pending protective workflow obligations, not 21 reports submitted.

![Proposal and active deadline comparison](artifacts/r10-r11/cleanroom_active_deadlines_r1011.png)

### IMDRF: unchanged outputs, different gold

| Annex | Original exact | Original partial | Approved exact | Approved partial |
|---|---|---|---|---|
| A | 20/56 (35.7%) | 38/56 (67.9%) | 56/56 (100%) | 56/56 (100%) |
| E | 0/18 (0%) | 6/18 (33.3%) | 11/18 (61.1%) | 13/18 (72.2%) |
| F | 2/32 (6.2%) | 12/32 (37.5%) | 28/32 (87.5%) | 32/32 (100%) |

"Exact" requires an accepted exact code and no observed code outside the
accepted or prefix-compatible alternatives; it is not literal set equality.
"Partial" accepts an exact hit or a shared first-three-character family.
The 317 primary-assessment codes were catalog-bound; none were unbound, mapped
or dropped by the binding layer. Catalog validity is not clinical code accuracy.

![Separate gold interpretations](artifacts/r10-r11/cleanroom_imdrf_r1011.png)

### Reliability, correlation and repeatability

| Endpoint | Result |
|---|---|
| Correct duplicate links | TP 4, FP 0, FN 0; precision/recall 100% |
| Resolved SPHT | TP 4, FP 0, FN 0; precision/recall 100%; no state adjustment |
| Visible within-run correlation pairs | TP 2, FP 12, FN 34; precision 14.3%, recall 5.6% |
| Fail-safe / AI_FAILED | 0/88 |
| Missing cases / collection errors / timeouts | 0 / 0 / 0 |
| Paired category/reportability/proposal-deadline agreement | 44/44 (100%) for each |
| Paired active-deadline agreement | 42/44 (95.5%) |
| Paired literal causality agreement | 42/44 (95.5%) |
| Paired Annex A / E / F code-set agreement | 44/44 / 39/44 / 44/44 |
| Semantic dissent | 29/88 (33.0%) |
| Separate code mismatch | 26/88 (29.5%) |
| Pending dissent resolution / under-reporting-risk flag | 19/88 / 13/88 |
| SPHT review required / awareness clarification pending | 15/88 / 8/88 |
| Precedents retrieved / anchoring attempts | 0 / 0 |

The four resolved SPHT positives are S03c and UT2-03 in each run. They do not
validate same-lot retrieval: all four snapshots have `clusterSize=0`.
The pair metric counts any visible correlation kind, excludes out-of-run
targets and does not count transitive members of an expected group as false
positives. It measures captured API links after the 0.80 display threshold,
not the model's candidate-retrieval recall; an unlisted similarity is not
necessarily clinically wrong. No links in the 22
relation-expected observations were hidden by evaluation-data filtering;
20 of those observations had no bound master-data lot.

The active-deadline changes are UT2-08 (two days versus none) and UT1-09
(15 versus 10 days). Literal causality changes are S04a
(`PROBABLE`/`POSSIBLE`) and UT2-10 (`CAUSAL_RELATIONSHIP`/`PROBABLE`); neither
has specified causality gold. Annex E sets agree in 88.6% of paired scenarios,
whereas A and F sets agree in all pairs.

One of 29 dissent observations and one of 59 non-dissent observations have a
tolerant category discrepancy (3.4% versus 1.7%). These are two repetitions of
UT2-13, not independent clinical errors; they do not establish an association
between dissent and better error detection. S02T was correctly retained as a
separate case in both runs, but zero retrieved precedents means active
anti-anchoring effectiveness was not exercised. No failed pipeline means
fail-safe effectiveness under failure was not exercised either.

All 88 medical section texts, medical full rationales, risk rationales and case
rationales were classified as English by the language heuristic. Source quotes
retain their original languages. This is a heuristic result, not a complete
linguistic audit.

### Latency, tokens and historical comparison

Backend latency, from received signal to the final pipeline event including
queue time, was **279.1 s p50 / 321.8 s p95**. Client wall latency was
287.9/332.2 s, with no detected stall. Full-case token use was
**52,229 mean / 52,451 p50 / 65,233 p95**. Duplicate-only intake averaged
4,363 tokens. The legacy `tokens_per_case_mean` field in the metrics JSON
groups all 92 input IDs and is not the full-case mean used here.

| Agent | Calls | Mean input tokens | Mean output tokens | Total tokens | Duration p50 / p95 |
|---|---|---|---|---|---|
| Signal intake (`gpt-6.1-terra`) | 92 | 4,199 | 631 | 444,414 | 5.3 / 6.6 s |
| Medical assessment (`gpt-6.2-astra`) | 88 | 3,276 | 3,670 | 611,284 | 43.2 / 55.8 s |
| Medical verifier (`gpt-6.1-sol`) | 88 | 14,041 | 1,817 | 1,395,429 | 41.0 / 64.1 s |
| Correlation (`gpt-6.1-sol`) | 88 | 10,328 | 1,295 | 1,022,890 | 24.3 / 34.0 s |
| Risk/criticality (`gpt-6.1-sol`) | 88 | 11,584 | 1,365 | 1,139,544 | 31.6 / 39.9 s |

Collection used 4,613,561 tokens in 444 calls; the single citation pass adds
151,137, for 4,764,698 total. Reasoning tokens are a subset of output, not an
extra amount to add. Collection calls mean recorded agent invocations, not a
transport-level request count. This is token usage, not an invoiced currency cost, and
excludes interrupted attempts, infrastructure and document-extraction charges.

The 43 scenarios present in all four runs give 86 observations per comparison
cohort. Tolerant category improves descriptively from 81/86 in r7/r8 to 84/86;
reportability and proposal deadline from 79/86 to 84/86. Full-cohort cleanroom
figures are 86/88, because S08 is now included. The four historical lax
observations (UT1-05 and UT2-04 in both runs) now have correct reportable
proposals; UT2-05 no longer has a resolved SPHT or active deadline in either run.
This does not isolate the effect of a prompt or safeguard.

![Matched proposal endpoints, not active deadlines](artifacts/r10-r11/cleanroom_accuracy_r1011.png)

On the common scenarios, mean case tokens are 58,182 versus 52,699; the full
cleanroom mean is 52,229. Full-cohort backend latency is 350.6/726.4 s in r7/r8
versus 279.1/321.8 s now. Changed inputs, candidate pools, catalog and pipeline
behavior prevent a causal efficiency claim. N = 2 and correlated fixtures do
not provide a robust population variance estimate.

![Case token and latency comparison](artifacts/r10-r11/cleanroom_tokens_latency_r1011.png)

## Five priority findings

### 1. Fixture/master-data mismatch confounds cluster interpretation

S03b reports [FIXTURE_PRODUCT_A] lot `[FIXTURE_LOT_A]-2025-0533`, while the candidate device is
Dunvoral ICD and the bound lot is null. The hip series similarly reports
[FIXTURE_PRODUCT_B]/[FIXTURE_LOT_B] while the master record is Gelvaro/GLVR. The correlation agent
states: "No same-lot cluster is established; [FIXTURE_LOT_A]-2025-0533 is a narrative-reported
[FIXTURE_PRODUCT_A] lot, not a verified Dunvoral lot." S03a/b/c have zero hidden evaluation
links but two/three/four weak links filtered at 0.80.

**Evidence-backed cause:** input-to-master binding and read-time filtering,
not a demonstrated inability of the language model to recognize the text.
**Priority P0:** align an approved future fixture set with deployed identities
and lots, and report candidate, provisional reported-lot and visible-link
endpoints separately. Do not retroactively rewrite this cohort or tune the
threshold to obtain a better score.

### 2. Accurate proposals coexist with conservative protective deadlines

S03b resolves to a 15-day proposal but retains a provisional two-day deadline;
UT1-05 resolves to 15 days but also retains two. Its stored reason is
`DEADLINE_PROTECTION_SPHT_PROPOSED`, proposed by `RISK_AGENT`. Meanwhile the
correlation agent cautions against treating a family-level trend as proof of a
product-specific systematic defect. Fifteen such SPHT-protective observations
explain most of the gap between proposal and active-deadline scores.

UT2-13 is the separate proposal-level exception: the forum account says the
stent had "'clotted' and had to open it again". The medical agent explicitly
notes that candidate-master identifiers are "not ... a verified implant".
Nevertheless medical, risk and rules all select `OTHER_SERIOUS_INCIDENT`,
reportable with 15 days; gold expects insufficient information/non-reportable.
The protective-deadline flag is false in these two observations.

**Cause:** conservative decision/protection policy, with an unresolved
intake-completeness and product-identity boundary for UT2-13. Its gold answer
needs clinical/RA adjudication rather than automatic acceptance as truth.
**Priority P1:** review the agent-only SPHT triggers and protective-review load,
without relaxing safety deadlines merely to improve agreement.

### 3. A German case label produces an unsupported technical USE attribution

All eight S09a-d observations receive `USE` with the deterministic basis
"indications of a use-/patient-related cause (fall)". Their titles contain
`Fall 1` through `Fall 4` (German: case number), not a patient fall.
The correlation agent correctly warns that "'Fall 4' is a case label, not
evidence of a patient fall", but the structured attribution remains `USE`.

**Confirmed rule cause:** deployed `backend/app/technical/service.py` includes
the substring `fall ` in `USE_KEYWORDS` and tests it against the report text.
A second rule path can state "batch values unremarkable" from design-verification
notes even without a bound lot QA record; the models repeatedly qualify this
as unverified. The 100% scored medical causality-class agreement does not cover
these separate technical-attribution fields.
**Priority P1:** require positive clinical/context evidence for USE and actual
lot QA evidence for that batch claim, preserving uncertainty when absent.
No application rule was changed during this evaluation.

### 4. IMDRF agreement remains sensitive to clinical ambiguity and gold coverage

Five S09 observations use E2401/E2402 rather than an accepted clinical sign.
UT2-12 includes accepted pain code E2330 plus E1615, losing exact but not partial
credit. Both UT1-03 observations add F28 to F08; both UT1-09 observations add F08
to F19. These four Annex F failures are extra-code failures, not missing the
accepted code. UT1-09 explicitly says "Admitted, revision surgery", so adding
hospitalization may be defensible; subjective instability in UT2-12 similarly
needs adjudication before calling the extra code a hallucination.

The S09c verifier states: "A01 is used rather than A0103 because the narrative
establishes loosening but does not establish that it is unrelated to bone
ingrowth." Thus even 100% approved Annex A agreement is not an independent
clinical coding verdict. **Cause:** terminology coverage, clinical specificity
and gold acceptance rules. **Priority P1:** expert-adjudicate the E fallbacks
and additional E/F codes; keep the frozen original and approved scores intact.

### 5. The legacy citation evaluator omits sources actually used by the verifier

For S03b it rejected the quote "Bei Anzeige ERI ist das Aggregat innerhalb von
3 Monaten auszutauschen." (German). The exact sentence is in `TD-DVL-05`, p. 1;
the verifier uses it conditionally and cites section 7.2. The four other
technical spot checks show the same source-coverage problem. An unrelated
JSONL knowledge snippet cannot establish that the cited PDF passage is absent.

**Confirmed measurement cause:** incomplete source resolution and cross-agent
claim association, not five proven model fabrications. **Priority P0:** archive
the exact tool/source passages and local claims, resolve by document identity
before lexical matching, and rerun a newly authorized balanced judge sample
only after that fix. No additional paid judging was performed here.

## Source artifacts, reproduction and cleanup

The measurement branch keeps `evals/results/crd-20261126-night-a4/`, including
observations, submission journals, gold snapshots, revision/isolation/ledger
proofs, power evidence and the one-pass judge journal. Unchanged originals are
archived outside Git before redaction. Existing measurement hash references
identify those private originals, not their public projections. The
[publication manifest](artifacts/r10-r11/publication_manifest.json) separately
labels original and projected whole-file hashes; no address is replaced by an
address hash. The 27-file a3 original archive remains separate.
Ledger checks refer to the original evidence; redacted audit payloads are not
a fresh independently verifiable ledger export.

Release-ready files are under [artifacts/r10-r11](artifacts/r10-r11/):

- [Combined analysis](artifacts/r10-r11/cleanroom_analysis_r1011.json) and
  [diagnostic/source-check supplement](artifacts/r10-r11/diagnostics_r1011.json).
- [Original-gold metrics](artifacts/r10-r11/metrics_r1011_original.json) and
  [approved-gold metrics](artifacts/r10-r11/metrics_r1011_approved_imdrf2026.json),
  with [original](artifacts/r10-r11/per_signal_r1011_original.csv) and
  [approved](artifacts/r10-r11/per_signal_r1011_approved_imdrf2026.csv) row tables.
- [Legacy citation-check summary](artifacts/r10-r11/citation_summary_r1011.json),
  explicitly subject to the coverage limitation above.
- [Scoring gold snapshots](artifacts/r10-r11/gold_scoring/),
  [catalog](artifacts/r10-r11/catalog/imdrf_codes.json) and the
  [offline diagnostic source](artifacts/r10-r11/analysis/reproduce_diagnostics.py).
- Four PNG charts and the ten-case XLSX/CSV linked above.

The harness source remains the pinned version used for collection and analysis;
`evals/overnight.md` documents it. The supplemental active-deadline calculation
changes only the scored day field, not the observations or primary scoring
artifacts; it does not verify absolute due dates or awareness-date correctness.
The diagnostic source is a post-run analysis snapshot, run from the measurement
checkout with its recorded gold and Git source objects; it refuses to overwrite
an existing supplement and makes no API/model calls.
Source checks read the PDFs from the recorded deployment commit.
The historical German report, r7/r8 observations and their scored metrics are
not rewritten. No application code, prompt, deployment or network setting was
changed by this evaluation.

Public projections remove CLI identities, tenant fragments, runtime addresses,
environment hosts, client IDs and local absolute paths; allowlist-entry labels
are retained. Collection and analysis/report power requests are tracked
separately, with release recorded at finalization. Cleanup of the temporary egress exception and shared Windows
credentials is **owned by the coordinator/Azure session**, after Core's
screenshot handoff (scheduled no later than 14:30). They are
intentionally retained for that work; this report does not claim their removal,
and the evaluator neither changes them nor waits for it.
