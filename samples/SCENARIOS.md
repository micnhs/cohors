# Sample scenarios

**What this page answers**

- Which synthetic signals ship with Cohors, and which scenario key sends which signals?
- What is Cohors expected to do with each signal: case category, reporting deadline and reporting channel?
- Which post-market surveillance (PMS) obligation of the European Union (EU) Medical Device Regulation (MDR, Regulation (EU) 2017/745) does each signal exercise?
- How do you send the signals with `samples/inject.py`, and what does its German output mean?

**PMS relation.** *Process step:* each sample is one signal at signal intake. Cohors then runs triage, case assessment and the reportability decision, sets the deadline from the awareness date (the day the manufacturer became aware of the event), and prepares an initial report or contributes to a trend report. *Obligation:* the manufacturer's PMS system (Art. 83); reporting of serious incidents and field safety corrective actions (FSCA) to the competent authorities (Art. 87(1)) within the deadlines of Art. 87(3) to (5); trend reporting (Art. 88(1)). *Role:* MedicalReviewer (medical review; `dr.mueller` is the default sender), RAReviewer (regulatory affairs (RA) review: reportable or not), PRRC (person responsible for regulatory compliance, Art. 15; approves reports), QA (quality assurance; approves precedents) and Auditor (read-only). Legal source: Regulation (EU) 2017/745, consolidated version of 10 January 2025, [EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20250110), accessed 2026-11-23.

> Cohors is a prototype, not a medical device. It is not validated under ISO 13485 or IEC 62304, it is not legal advice, and it ships with synthetic data only. The manufacturer in all samples, Example Cardio-Ortho Ltd (SRN `IE-MF-000012345`), is fictional.

## How to run a scenario

You need the local stack (Profile L) running; see [Deployment guide: Profile L](../docs/pilot/installation/README.md#profile-l-local-stack). Run the commands from the repository root. `inject.py` needs only the Python standard library. On macOS and Linux, use `python3` instead of `python`.

```bash
python samples/inject.py --list                       # samples, scenario keys, precedent candidates
python samples/inject.py --scenario icd-cluster       # send one scenario group
python samples/inject.py S13-ICD-LEGACY-MDD           # send single samples by id
python samples/inject.py --scenario all --dry-run     # print the signals, send nothing
python samples/inject.py --scenario tavi --base-url http://localhost:8000/api --user dr.mueller
python samples/inject.py --candidates                 # send the four precedent candidates
```

- Defaults: `--base-url http://localhost:8000/api` and `--user dr.mueller`, a MedicalReviewer (demo authentication only). Only MedicalReviewer, RAReviewer, PRRC and Admin users may send signals.
- Each sample stores its awareness date, and usually its event date, as a number of days before today. `inject.py` turns them into dates on every run, so the deadlines stay current whenever you run it.
- `python samples/inject.py S01-TAVI-THROMBOSE --as-document` uploads the discharge letter as a PDF instead of the structured data (JSON). `--file <path>` uploads any PDF, text (TXT) or saved e-mail (EML) file as a new signal; see the [upload test README](./documents/upload-test/README.md).
- If you send the same samples again into the same database, for example on the same day, Cohors can treat them as duplicates of the first run. To start from a clean database, run `docker compose down -v` (this deletes all local data) and start the stack again.

## Scenario groups

| Key | Signals | PMS question it exercises |
|---|---|---|
| `tavi` | S01 | Is a hospital discharge letter, as JSON or as a PDF, recognised as a serious incident with the 15-day deadline and routed to the Irish authority? |
| `stent` | S02, S11 | Does a death get the 10-day deadline, and is the same death, reported again by a distributor, merged as a duplicate? |
| `icd-cluster` | S03a, S03b, S03c | Does the third report of the same failure in one lot get the 2-day deadline of a possible serious public health threat and an FSCA proposal? |
| `hip-fracture` | S04a, S04b | Is an internal test finding kept apart from incidents, yet linked to a serious incident in the field from the same lot? |
| `hip-trend` | S09a, S09b, S09c, S09d | Do several non-serious incidents from one lot add up to a trend report? |
| `gb-ni` | S10a, S10b | Are reports from Great Britain and Northern Ireland routed to the United Kingdom (UK) reporting portal with the right form? |
| `all` | All 21 signals, including S05 to S08 and S12 to S14, which are in no other group | Does the whole chain handle every type of signal, including non-incidents, incomplete and unverified signals, and a submission that must fail? |

## Signals

The table lists all 21 signals in the order of `--scenario all`. "Expected outcome" restates the sample's `expected` block: case category (`criticality`), deadline in days (`deadlineDays`), reporting channel (`channel`) and the sample's note. These are expectations of the sample, not measured results. Most sample texts are German; the narratives of S10a and S10b are English. Section numbers (§) refer to the [API (application programming interface) contract for the reportability classification](../docs/pilot/api-contract.md).

Codes used in the table:

- **Case categories.** `SPHT`: serious public health threat, 2-day class (Art. 87(4)). `DEATH_OR_SERIOUS_DETERIORATION`: death or unanticipated serious deterioration in a person's state of health, 10-day class (Art. 87(5)). `SERIOUS_INCIDENT`: any other serious incident, 15-day class (Art. 87(3)). `NON_SERIOUS`: an incident that is not serious; no individual report, but possible input for a trend report. `NOT_AN_INCIDENT`: no incident at all.
- **Incident and serious incident.** In short, an incident is a malfunction or deterioration of a device on the market, inadequate information from the manufacturer, a use error due to ergonomic features, or an undesirable side-effect (Art. 2(64)). A serious incident is an incident that directly or indirectly caused, or could have caused or could cause, a death, a serious deterioration of someone's health or a serious public health threat (Art. 2(65)).
- **Rule category.** `INSUFFICIENT_INFORMATION` is a rule category (`ruleCategory`): too little information to decide. The case category (`criticality`) then shows `NON_SERIOUS` (§12 no. 6).
- **Review actions.** `DEFER`: medical review puts the case on hold. `REQUEST_INFO`: medical review asks the reporter for missing information. Neither changes the deadline (§1.1 no. 4). `NOT_REPORTABLE`: the RA decision that no report is due. It needs a justification and a different person from the medical decision-maker (four-eyes principle), and it cancels open deadlines. It is blocked while an awareness clarification is open or in doubt (§1.2).
- **Channels.** `HPRA`: Health Products Regulatory Authority, the Irish competent authority. `EUDAMED`: European database on medical devices. `MHRA_MORE`: Manufacturer's Online Reporting Environment (MORE) of the UK Medicines and Healthcare products Regulatory Agency (MHRA). The signal's jurisdiction (EU European Union; IE Ireland; GB Great Britain; NI Northern Ireland) selects the rule pack and with it the channel. In the local stack, all channels are simulated.
- **Source types.** `sourceType` sets the base source reliability (§3.3): `QUALITY_TEST` (the manufacturer's own lab) is CONFIRMED; `HOSPITAL`, `LITERATURE`, `AUTHORITY` and `EUDAMED` are CREDIBLE; `PATIENT` and `SOCIAL_MEDIA` are UNVERIFIED. A lay source that does not identify a product is VAGUE and needs an awareness clarification by RA or PRRC (§3.4).
- **Other abbreviations.** TAVI: transcatheter aortic valve implantation. DES: drug-eluting stent. ICD: implantable cardioverter-defibrillator. CAPA: corrective and preventive action. PEEK: polyether ether ketone, an implant plastic. MDD: the Medical Devices Directive that preceded the MDR.

| Id | Source / channel | Device | What happens | Expected outcome | MDR reference |
|---|---|---|---|---|---|
| S01-TAVI-THROMBOSE | `HOSPITAL`: cardiology discharge letter; IE | AortaValve TX (TAVI valve), lot AVTX-2025-031 | A woman has a valve thrombosis months after TAVI. She is admitted, and the valve is replaced surgically; she is stable. A relation to the implant is possible. | `SERIOUS_INCIDENT`, 15 days, `HPRA`; note: discharge letter also available as a PDF | Art. 87(1), 87(3) |
| S02-STENT-TOD | `HOSPITAL`: cardiology department; EU (Germany) | Jelmoran DES, lot JLD-2025-139 | A man has an acute stent thrombosis with a heart attack the day after implantation. The emergency catheter treatment fails, and he dies. | `DEATH_OR_SERIOUS_DETERIORATION`, 10 days, `EUDAMED` | Art. 87(5) |
| S03a-ICD-BATTERIE | `HOSPITAL`: device clinic; IE | Dunvoral ICD, lot DVL-2505-033 | First of three reports: a routine check of a man's ICD shows unexpected early battery depletion. The generator is replaced. | `DEATH_OR_SERIOUS_DETERIORATION`, 10 days; note: cluster of three reports from the same lot → `SPHT`, FSCA proposal | Art. 87(5) |
| S03b-ICD-BATTERIE | `HOSPITAL`: device clinic; EU (Germany) | Dunvoral ICD, same lot | Second report: a woman, same failure. She is admitted for monitoring; the generator is replaced. | As S03a | Art. 87(5) |
| S03c-ICD-BATTERIE | `HOSPITAL`: device clinic; GB | Dunvoral ICD, same lot | Third report: a man, same failure. During ventricular fibrillation the ICD delivers no shock; he is resuscitated. The report says several patients with the same lot are affected. | `SPHT`, 2 days; same note as S03a | GB rule pack: UK MDR 2002 Part 4A (PMS Regulations 2024), 2 days (`backend/app/rules/packs/GB.yaml:15`); FSCA: `GB.yaml:18` |
| S04a-HIP-QS-ERMUEDUNG | `QUALITY_TEST`: the manufacturer's quality lab; EU (Ireland) | Gelvaro Pro (hip stem), lot GLVR-2025-015 | In a fatigue test on retained samples, the stem neck breaks earlier than the specification allows. No patient is involved. A CAPA is opened. | `NOT_AN_INCIDENT`; note: internal quality finding, correlation with S04b | Art. 2(64); Art. 83 |
| S04b-HIP-FELD-BRUCH | `HOSPITAL`: orthopaedics; EU (Austria) | Gelvaro Pro, lot GLVR-2025-015 | A man's hip stem fractures. Revision surgery replaces the stem. | `SERIOUS_INCIDENT`, 15 days; note: correlation with S04a (same lot) | Art. 87(3) |
| S05-KNIE-LITERATUR | `LITERATURE`: fictional journal abstract; EU, no country | Lorvinta (knee implant) | A registry analysis reports a higher revision rate for one design of Lorvinta than the registry mean, mostly from aseptic loosening. No individual patient. | `NOT_AN_INCIDENT`; note: input for trend analysis and the periodic safety update report (PSUR), no individual report | Art. 83; Art. 86 |
| S06-FSN-WETTBEWERBER | `AUTHORITY`: another manufacturer's field safety notice (FSN), fictional; GB, no country | SpinaDisc C (cervical disc prosthesis) | Another manufacturer warns of cracks in the inlay of PEEK-composite cervical disc prostheses. SpinaDisc C uses the same material class. | `NOT_AN_INCIDENT`; note: material correlation, investigation task | Art. 83 |
| S07-PATIENT-SCHMERZ | `PATIENT`: patient portal; IE | Lorvinta | A woman reports recurring mild pain on stairs since her knee surgery. No hospital stay; physiotherapy helps a little. | `NON_SERIOUS`; note: trend input | Art. 88(1) |
| S08-SOCIAL-GERUECHT | `SOCIAL_MEDIA`: social listening; EU, no country | None | A hashtag post passes on a rumour that the new heart valves all break. No device, lot or patient is named. | `NON_SERIOUS`, rule category `INSUFFICIENT_INFORMATION`; note: no device data → `DEFER` | Art. 2(64); Art. 87(3) (awareness) |
| S09a-HIP-LOCKERUNG | `HOSPITAL`: orthopaedic outpatient clinic; IE | Gelvaro Pro, lot GLVR-2025-033 | A woman: early loosening of the stem on X-ray, pain under load, conservative treatment. | `NON_SERIOUS`; note: series of non-serious loosenings → MTR (manufacturer trend report, Art. 88) via `POST /api/reports/trend` | Art. 88(1) |
| S09b-HIP-LOCKERUNG | `HOSPITAL`: orthopaedic outpatient clinic; EU (Germany) | Gelvaro Pro, same lot | A man, same finding. | As S09a | Art. 88(1) |
| S09c-HIP-LOCKERUNG | `HOSPITAL`: orthopaedic outpatient clinic; EU (France) | Gelvaro Pro, same lot | A woman, same finding. | As S09a | Art. 88(1) |
| S09d-HIP-LOCKERUNG | `HOSPITAL`: orthopaedic outpatient clinic; GB | Gelvaro Pro, same lot | A man, same finding. | As S09a | Art. 88(1) |
| S10a-GB-SPINE | `HOSPITAL`: spinal unit; GB | SpinaDisc C, lot SDC-2025-012 | A man's disc prosthesis moves forward and causes swallowing problems. Revision surgery; the device is explanted. | `SERIOUS_INCIDENT`, 15 days, `MHRA_MORE` | Not covered here; see [Adapting Cohors](../docs/adapting-cohors.md) |
| S10b-NI-TAVI | `HOSPITAL`: cardiology, Belfast; NI (country GB) | AortaValve TX, lot AVTX-2025-058 | Shortly after implantation, a woman's valve moves unexpectedly. Life-threatening circulatory instability, emergency surgery, intensive care. | `DEATH_OR_SERIOUS_DETERIORATION`, 10 days, `MHRA_MORE`; note: NI uses the EU manufacturer incident report (MIR) form via MHRA MORE | Not covered here; see [Adapting Cohors](../docs/adapting-cohors.md) |
| S11-STENT-TOD-DUPLIKAT | `EUDAMED`: vigilance report via a distributor; EU (Germany) | Jelmoran DES, lot JLD-2025-139 | A distributor reports the same death as S02. | Duplicate of S02; note: same case reported via a distributor → de-duplication | Art. 87(5), covered by S02 |
| S12-KNIE-INFEKTION-NICHT-PRODUKT | `HOSPITAL`: orthopaedics; IE | Lorvinta, lot LRV-2025-029 | A man with diabetes has an early wound infection (Staphylococcus aureus) after knee surgery, with no relation to the implant. Antibiotics as an outpatient. | `NOT_AN_INCIDENT`; note: not device-related → RA: `NOT_REPORTABLE` | Art. 2(64) |
| S13-ICD-LEGACY-MDD | `HOSPITAL`: device clinic; IE | Dunvoral ICD (MDD legacy), lot DVL-1910-005 | The ICD misreads signals (oversensing) and delivers inappropriate shocks to a man. He is admitted, and the ICD is reprogrammed. | `SERIOUS_INCIDENT`, 15 days; note: legacy MDD certificate expired, no transitional extension → pre-check FAIL (422) | Art. 87(3) |
| S14-STENT-INFO-FEHLT | `HOSPITAL`: phone note from a field representative; EU (Netherlands) | Jelmoran DES, no lot | A field representative hears by phone that a patient had problems with the stent. No details; the clinic will call back. | Note only: incomplete report → medical review: `REQUEST_INFO` | Art. 87(6) |

### Duplicate: S11

S11 describes the same death as S02, sent by a distributor with source type `EUDAMED`. In the local stack, Cohors treats a new signal as a duplicate if an earlier signal has the same device, lot, event date and patient age and sex, or the same device, almost the same event date, and either the same patient age and sex or a similar narrative ([duplicate detection](../backend/app/agents/tools.py)). It sets S11 to status `DUPLICATE` and links it to the case of S02; no second case is opened. Send S02 first; the `stent` group does this.

### Cluster: S03a–c

All three reports name the same Dunvoral ICD lot and come from Ireland, Germany and Great Britain. Cohors assesses each signal once, when it arrives, with the rule pack of its jurisdiction (IE, EU, GB); a later report does not reassess the earlier cases automatically.

- **S03a and S03b** are each expected in the 10-day class (Art. 87(5)). With S03b, the risk agent can already propose `SPHT` because of a significant rate signal. That proposal comes from an artificial intelligence (AI) agent alone, so it does not change the category: a provisional 2-day protective deadline runs until the medical reviewer confirms or rejects the proposal (§4).
- **S03c** is the third report of the same failure from the lot. The same-lot cluster reaches the threshold of the rule pack, three reports within 90 days (`backend/app/rules/packs/EU.yaml:41-42`, which the GB pack inherits). Cohors therefore sets `SPHT` by a deterministic rule, without a human decision on the category, and as a precaution the 2-day deadline of the GB rule pack. The pack names its legal basis as "UK MDR 2002 Part 4A (PMS Regulations 2024) – serious public health threat" (`GB.yaml:15`) and its channel as `MHRA_MORE` (`GB.yaml:9`). The category asks for an FSCA review (`EU.yaml:54`).

The cluster can be a serious public health threat; the rule does not establish that it is one. RA confirms reportability, and the PRRC approves the report. In the [demo script](../docs/pilot/demo-script.md), RA decides `REPORTABLE` with report type FSCA. The test `test_s03_series_rate_signal_then_rule_cluster` in [`backend/tests/test_spht_check.py`](../backend/tests/test_spht_check.py) checks this sequence.

For a signal with EU or Irish jurisdiction, the 2-day class rests on Art. 87(4) (`EU.yaml:18`; the IE pack inherits it): the report is due "not later than 2 days after the manufacturer becomes aware of that threat". This page does not interpret UK law.

### Trend: S09a–d

Four hospitals in Ireland, Germany, France and Great Britain report early loosening of Gelvaro Pro stems from one lot. Each report alone is expected as `NON_SERIOUS`, so there is no individual report. Together they are input for a trend report: Art. 88(1) covers a statistically significant increase in the frequency or severity of incidents that are not serious incidents, or that are expected undesirable side-effects, which could significantly affect the benefit-risk analysis. According to the demo script, the series exceeds the threshold in the PMS plan and Cohors opens a trend case. The trend report itself is a manual step: an RAReviewer or PRRC creates it under *PMS reports → Trend analysis (MTR, Art. 88)*, which calls `POST /api/reports/trend`; a PRRC approves it before submission. `inject.py` only sends the four signals and never calls this endpoint. S09d comes from Great Britain; for UK obligations, see [Adapting Cohors](../docs/adapting-cohors.md).

### GB and Northern Ireland: S10a/b

S10a comes from a hospital in Great Britain. S10b comes from a hospital in Belfast with jurisdiction NI and country GB. Cohors uses the jurisdiction field of the signal to pick the rule pack; the country GB alone would select the GB rules. Both samples expect the channel `MHRA_MORE`, the MHRA's online reporting portal. The GB rule pack uses a GB incident report form; the NI rule pack uses the EU MIR form, as the S10b note says ([rule packs](../backend/app/rules/packs/)). This page does not interpret UK law. For other reporting obligations, see [Adapting Cohors](../docs/adapting-cohors.md).

### Legacy MDD device: S13

S13 is a serious incident with an ICD certified under the old Medical Devices Directive. Cohors classifies it like any serious incident: expected `SERIOUS_INCIDENT` with 15 days. The sample expects the submission to fail. Before a report is submitted, the [pre-check](../backend/app/services/submissions.py) verifies the manufacturer's single registration number (SRN), the device master data and the certificate. An expired legacy certificate passes with a warning only while a transitional extension runs and the certificate is not withdrawn or suspended. Otherwise the pre-check reports an error, and the backend rejects the submission with the HTTP error code 422. To get there, the case needs medical review, an RA decision `REPORTABLE` and PRRC approval of the report. The MDR contains transitional provisions for devices certified under the old directives; this page does not interpret them.

### Not device-related: S12

The hospital reports a wound infection after knee surgery and sees no relation to the implant. The sample expects `NOT_AN_INCIDENT` (no incident in the sense of Art. 2(64)) and RA closing the case as `NOT_REPORTABLE`, with a written justification under the four-eyes principle. In the demo, medical review shows a dissent note (*Dissent*): a second AI opinion, the verifier, rates the causality differently, as possible (`POSSIBLE`). RA still decides `NOT_REPORTABLE` with a justification.

### Missing information: S14

A field representative's phone note says that a patient with a Jelmoran DES had problems; there are no details. The sample expects medical review to ask for information (`REQUEST_INFO`). The contract's example lists patient identifier, lot number, event date, implant date and outcome as open items, among others. It rates the source (`HOSPITAL`) as credible, so no awareness clarification is required (§16 no. 8). Missing information neither stops nor postpones the deadline. When in doubt, the API contract expects a timely initial report, incomplete if necessary, a parallel request for the missing details and a more complete follow-up report later (introduction; §3.5 and §3.6). Art. 87(6) allows an incomplete initial report followed by a complete report. In the demo, a follow-up signal continues the case.

### Rumour: S08

A social-media post passes on a rumour that the new heart valves all break. It names only the generic product type, with no device, lot, patient or date. The sample expects `NON_SERIOUS` with rule category `INSUFFICIENT_INFORMATION`, and medical review defers the case (`DEFER`). Cohors rates the source as VAGUE. An RAReviewer or PRRC must then record an awareness clarification: is the manufacturer aware of an incident (`AWARE`), in doubt (`IN_DOUBT`) or not aware (`NOT_AWARE`)? Until then, `NOT_REPORTABLE` is blocked (§3.4, §16 no. 8). No outcome of this clarification changes the deadline. The sample states no deadline; the API contract sets a provisional standard deadline for `INSUFFICIENT_INFORMATION` (§1.1 no. 3). Compare precedent candidate PC3, which names the product.

### Literature: S05

A fictional journal abstract reports a registry analysis. One Lorvinta design shows a higher revision rate than the registry mean, mostly due to aseptic loosening. No individual patient is identified. The sample expects `NOT_AN_INCIDENT`: input for trend analysis and for the PSUR (Art. 86), not an individual report. Cohors keeps it as PMS data (Art. 83). Compare precedent candidate PC1, a case report on one identifiable patient.

### Competitor FSN: S06

An FSN from another manufacturer reports cracks in the inlay of cervical disc prostheses made of a PEEK composite. Example Cardio-Ortho's SpinaDisc C belongs to the same material class. The sample expects `NOT_AN_INCIDENT` and an investigation task: check whether the finding applies to SpinaDisc C (material correlation). Cohors is not expected to start an incident report; the finding feeds the PMS system (Art. 83).

### Patient complaint: S07

A woman writes via the patient portal about recurring mild pain since her knee surgery. This complaint comes from a patient, so the source counts as unverified (§3.3). The sample expects `NON_SERIOUS` and marks the signal as trend input: alone it needs no individual report, but with similar signals it can count towards a trend report (Art. 88(1)).

## Precedent candidates

`python samples/inject.py --candidates` sends the four signals from [`precedent_candidates/`](./precedent_candidates/); `python samples/inject.py --candidates <name>` sends only the named ones ([learning loop, section 10.2](../docs/pilot/learning-loop.md#102-process-up-to-approval)). They belong to no scenario group, and `--candidates` cannot be combined with `--scenario` or `--file`. Their `expected` block holds only a note with the learning goal. There is no reference answer ("gold"); the reviewers decide in the regular workflow ([section 10.1](../docs/pilot/learning-loop.md#101-candidates)). `inject.py` prints the note as `Hinweis`.

| Candidate | Source | Device | Question for the reviewers |
|---|---|---|---|
| PC1-SPINE-LITERATUR-EINZELFALL | `LITERATURE`: case report on one identifiable patient in a fictional journal | SpinaDisc C | An individual incident, unlike S05. The reported subsidence of the implant is listed as an expected side-effect in the risk management file and in the instructions for use: individual report or trend report, even though the device was explanted? Art. 87(1) excludes expected side-effects that are documented in the product information, quantified in the technical documentation and subject to trend reporting under Art. 88. |
| PC2-HIP-LITERATUR-EINZELFALL | `LITERATURE`: case report on one patient in a fictional journal | Gelvaro Pro | To be assessed as an individual incident. A fatigue fracture in the middle of the stem is not listed as an expected side-effect. The article says the authority was informed; that does not replace the manufacturer's own report. |
| PC3-STENT-FORUM-UNBESTAETIGT | `SOCIAL_MEDIA`: forum monitoring | Jelmoran DES | Unverified, but the product is named, so there is no automatic awareness clarification as for S08. The reviewer decides whether, and since when, the manufacturer is aware. In-stent restenosis is an expected side-effect. |
| PC4-ICD-THERAPIEVERLUST-GRENZFALL | `HOSPITAL`: device clinic; EU (Germany) | Dunvoral ICD | Prolonged charge time with normal battery voltage; the generator is replaced electively, and no harm occurred. Could the delay have led to death or serious deterioration (Art. 2(65))? If so, the note points to the 15-day class (Art. 87(3)), not the 10-day class (Art. 87(5)). |

The notes of PC1, PC3 and PC4 also say where the local mock AI agent gets the case wrong; the reviewer is expected to correct it.

Why these signals exist: Cohors has a learning loop. A reviewed, closed case can become a precedent that the medical AI agent compares new cases with. The rules ([learning loop and precedents](../docs/pilot/learning-loop.md)):

- Only QA-approved precedents are used ([learning loop, section 1](../docs/pilot/learning-loop.md#1-goal-and-guiding-principle)). The candidates are signals, not precedents; one takes effect only after regular closure and QA approval ([section 9](../docs/pilot/learning-loop.md#9-limits-of-the-pilot-and-follow-ups)).
- Only a case in status `CLOSED`, `CLOSED_NOT_REPORTABLE` or `ACKNOWLEDGED` (report submitted and receipt confirmed) can be proposed (sections [4.1](../docs/pilot/learning-loop.md#41-admission-to-the-index) and [10.2](../docs/pilot/learning-loop.md#102-process-up-to-approval)). In the demo, a medical or RA reviewer proposes it with a justification, and it becomes `CANDIDATE` ([section 10.2](../docs/pilot/learning-loop.md#102-process-up-to-approval)).
- QA approves it, and it becomes `APPROVED`. The approver must not be the proposer (four-eyes principle; [section 4.1](../docs/pilot/learning-loop.md#41-admission-to-the-index)). In the demo, `qa.horgan` approves ([section 10.2](../docs/pilot/learning-loop.md#102-process-up-to-approval)).
- Hard rules win: reportability, category and deadline come only from the rule set; precedents may change only discretionary fields ([section 4.3](../docs/pilot/learning-loop.md#43-safeguards-against-anchoring)). The learning loop changes no reporting obligation and can only shorten deadlines, never extend them ([section 8](../docs/pilot/learning-loop.md#8-regulatory-context)).
- Approve PC4 only after the pending expert decision on when a loss of therapy counts ([section 10.2](../docs/pilot/learning-loop.md#102-process-up-to-approval); API contract §10 and §18 no. 4). Never mark candidates as evaluation data ([section 10.2](../docs/pilot/learning-loop.md#102-process-up-to-approval)).

## Output of inject.py

For each signal, `inject.py` prints one result line, then the sample's `expected` block as JSON (for precedent candidates: the note). Schematic example:

```text
  S02-STENT-TOD                      -> Signal PROCESSED  Fall <case id>
                                        erwartet: {"criticality": "DEATH_OR_SERIOUS_DETERIORATION", "deadlineDays": 10, "channel": "EUDAMED"}
  S11-STENT-TOD-DUPLIKAT             -> Signal DUPLICATE  Fall <case id> (Duplikat von <signal id of S02>)
                                        erwartet: {"duplicateOf": "S02-STENT-TOD", "note": "..."}
```

The status after `Signal` is normally `PROCESSED` or `DUPLICATE`. If the backend processes signals in the background, `inject.py` waits while the status is `RECEIVED` or `PROCESSING`. `<case id>` is the internal id of the linked case, or `-` if there is none; the readable case number is shown in the user interface. `inject.py` does not compare the result with the expectation; check the case in the user interface. In `--list`, the label in square brackets is the sample's `scenario` field (for example `literature` or `legacy`), or the `pattern` field for candidates; only the keys in [`scenarios.json`](./scenarios.json) work with `--scenario`. The option texts in `--help` are German too.

| German output | English |
|---|---|
| `Fall` | case |
| `erwartet` | expected |
| `Duplikat von` | duplicate of |
| `Hinweis` | note (precedent candidates) |
| `Backend nicht erreichbar` | backend not reachable |
| `Szenarien`, `Signale` | scenarios, signals |
| `Präzedenzfall-Kandidaten (--candidates, ohne Gold)` | precedent candidates (`--candidates`, no reference answer) |
| `Unbekanntes Szenario`, `Unbekanntes Sample` | unknown scenario, unknown sample |
| `verfügbar`, `siehe` | available, see |
| `Kandidaten nur mit --candidates` | candidates only with `--candidates` |
| `--candidates lässt sich nicht mit --scenario oder --file kombinieren` | `--candidates` cannot be combined with `--scenario` or `--file` |

Measured on 2026-11-24: `python samples/inject.py --scenario all` sent all 21 signals in 14.3 s; 20 signals were processed and S11 was recognised as a duplicate of S02. Source: the clean-clone [reference run](../docs/pilot/installation/README.md#reference-run) on a developer workstation; canonical values: [Test results](../docs/evaluation/test-results.md#53-setup-time-from-a-clean-clone).

## Sources

- Regulation (EU) 2017/745 on medical devices (MDR), consolidated version of 10 January 2025, Art. 2(64), 2(65), 15, 83, 86, 87 and 88: [EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20250110), accessed 2026-11-23.
- MHRA, Manufacturer's Online Reporting Environment (MORE), guidance page: [GOV.UK](https://www.gov.uk/guidance/manufacturers-online-reporting-environment-more), accessed 2026-11-24. Used only for the name of the portal.
- Sample files: [`scenarios.json`](./scenarios.json), [`signals/`](./signals/), [`precedent_candidates/`](./precedent_candidates/) and [`inject.py`](./inject.py).
- [API contract for the reportability classification](../docs/pilot/api-contract.md): introduction, §1.1, §1.2, §3.3 to §3.6, §4, §10, §12 no. 6, §16 no. 8 and §18 no. 4.
- [Learning loop and precedents](../docs/pilot/learning-loop.md): sections [1](../docs/pilot/learning-loop.md#1-goal-and-guiding-principle), [4.1](../docs/pilot/learning-loop.md#41-admission-to-the-index), [4.3](../docs/pilot/learning-loop.md#43-safeguards-against-anchoring), [8](../docs/pilot/learning-loop.md#8-regulatory-context), [9](../docs/pilot/learning-loop.md#9-limits-of-the-pilot-and-follow-ups), [10.1](../docs/pilot/learning-loop.md#101-candidates) and [10.2](../docs/pilot/learning-loop.md#102-process-up-to-approval).
- [Demo script](../docs/pilot/demo-script.md): scenarios 1 to 8.
- Code: [rule packs](../backend/app/rules/packs/), [SPHT check](../backend/app/services/spht.py) and its [tests](../backend/tests/test_spht_check.py), [pre-check](../backend/app/services/submissions.py), [duplicate detection](../backend/app/agents/tools.py), [roles per endpoint](../backend/app/api.py) and [demo users](../backend/app/auth.py).

## Related

- [Deployment guide](../docs/pilot/installation/README.md)
- [Configuration reference](../docs/pilot/installation/configuration-reference.md), especially [settings that change the PMS process](../docs/pilot/installation/configuration-reference.md#settings-that-change-the-pms-process-)
- [Test results](../docs/evaluation/test-results.md)
- [Test cases](../docs/pilot/test-cases.md): product data for these signals, supplementary cases TC-15 … TC-19 and gateway cases TC-20 … TC-26
- [Glossary](../docs/glossary.md)
- [Post-market surveillance](../docs/case-study/README.md)
- [Compliance traceability](../docs/pilot/compliance-traceability.md)
- [Adapting Cohors](../docs/adapting-cohors.md) (other jurisdictions)
- [Samples README](./README.md)
- [Demo script](../docs/pilot/demo-script.md)
