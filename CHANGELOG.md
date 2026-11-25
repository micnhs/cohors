# Changelog

## What this page answers

- Which capabilities each tagged version of Cohors contains.
- Where the security policy and the known limitations of a version are described.
- How the version identifiers are formed.

Cohors supports post-market surveillance (PMS) and vigilance for class III implants. It covers the path from an incoming signal through the medical assessment and the reportability decision to the deadline for a serious incident and the manufacturer incident report (MIR) or trend report that a PRRC approves. This changelog records which of these steps a version supports, so that medical reviewers, regulatory affairs (RA), quality assurance (QA) and the PRRC can see what changed before they rely on a version.

> **Not a medical device. No real data.** All data in this repository is fictitious. EUDAMED, HPRA and MHRA are simulated.

The format follows [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/). Version identifiers use the syntax of [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html); the suffix `-capstone` marks the pilot release submitted for the capstone review.

## v1.0.0-capstone – 2026-11-25

First tagged release of the pilot.

### Added

**Workflow and human oversight**

- Case workflow with human gates: medical review, reportability decision by RA, and report approval by a PRRC under the four-eyes principle. The approver must differ from the author and the last editor of the report.
- Mandatory justification for decisions and corrections.
- Fail-safe: if an agent fails, the case goes to `AI_FAILED` and needs a manual assessment or a re-run, so a reviewer never receives an empty review.
- Process stepper per case, derived from the state machine and the ledger.
- Master data correction with justification; shortening a deadline needs an explicit confirmation.
- Follow-up documents arrive as `FOLLOW_UP` signals and return the case to medical review.
- Similar-case links; confirmed duplicates are not counted twice.
- Already-reported check against the manufacturer's own submitted MIRs. It is informational only and never changes a category, deadline or status.

**Deadlines and rules**

- Rule packs for the EU, Ireland, Great Britain and Northern Ireland.
- Deadline clock: deterministic deadlines from the awareness date and the rule pack, tracked by the Deadline Watch job, which escalates to the responsible role as a deadline approaches. Automatic paths may shorten a running deadline but never relax it.
- Protective deadline: at first assessment, the shortest period that any source indicates (agent proposal, medical assessment, verifier, default for insufficient information) applies until a human decision resolves it.

**Agents**

- LLM agents in Microsoft Foundry for signal intake, medical assessment, correlation, risk and criticality, regulatory reporting including PSUR drafts, and literature screening. A mock provider runs the same workflow locally without Azure.
- Blinded verifier: by default, a second medical agent assesses each case independently; disagreement is recorded in the ledger as dissent.
- Deterministic statistics and trend analysis.
- Prompt versions in this release: `medical_assessment` 1.5.1 and `medical_verifier` 1.3.1, whose prompts carry the updated IMDRF code list. The pilot deployment of 2026-11-24 uses 1.5.0 and 1.3.0 with the previous code list. No evaluation run is recorded for either pair ([Limits of the evaluation](docs/evaluation/limitations.md#1-limits-of-the-evaluation)).

**Learning loop**

- Mandatory correction reasons, a precedent index with an anti-anchoring guard, change proposals with four-eyes approval and an eval gate, a versioned gold set and a shadow mode. No fine-tuning.

**Audit trail**

- Audit trail on Azure SQL ledger tables, ledger digests in blob storage with an immutability (WORM) policy that is not locked in the pilot, and a ledger verification API.
- Ledger verification fails closed: if the check against the stored digests fails or their locations cannot be looked up, the verification API reports the ledger as not verified, with the error, and does not fall back to a fresh digest. Without digest storage, as in the local stack, it verifies against a freshly generated digest and flags the result, because such a check has no external anchor.
- PDF export of reports with a draft watermark until approval; each export's SHA-256 hash is written to the audit trail.

**Market sources and submissions**

- Connectors for field safety notices (FSN), EUDAMED master data and literature.
- EUDAMED gateway with an AS4 access point simulator and simulated national channels for HPRA and MHRA, including acknowledgements.
- Service-to-service authentication between backend and EUDAMED gateway: the gateway's routes and the simulator's AS4 endpoint require a shared API key, and the backend accepts acknowledgements only with an HMAC-SHA256 signature over timestamp and body, at most 5 minutes off. Without a configured secret, both refuse every request.
- The simulator's admin API, which the web app's EUDAMED mailbox page calls, is off by default and is switched on deliberately for demos (`SIM_ADMIN_ENABLED`).

**Platform**

- Web app (React, Vite). User interface, agent outputs and reports in English (default) or German.
- Local stack with Docker Compose, without default passwords and with ports published on `127.0.0.1` only; Azure deployment with Bicep and the Azure Developer CLI.
- Optional Fabric add-on (mirroring, SQL views, semantic model, ontology, data agent). It is off by default; this version of the Fabric code has not been verified in a live deployment.

**Repository**

- MIT license, third-party notices, security policy, citation metadata, and a CI workflow that runs the backend, gateway, PLM extension and frontend tests, an offline link check and a secret scan.
- Documentation entry point in [docs/README.md](docs/README.md).

### Known limitations

See [Limitations](docs/evaluation/limitations.md) and the known gaps in the [security policy](SECURITY.md#known-gaps-in-the-demo-configuration). Among them, acknowledgement callbacks have no replay protection within their 5-minute window, and the backend takes the acknowledgement time without a plausibility check; both checks are planned after this release ([Technical limits](docs/evaluation/limitations.md#3-technical-limits)).

Audit chain lock on SQL Server: importing a literature hit (`POST /api/literature/hits/{hit_id}/decide`) keeps the lock while the agent pipeline runs, and submitting a report keeps it during the call to the gateway. Other audit writers wait meanwhile, and a writer that waits longer than 60 seconds fails. A fix is planned after this release ([Technical limits](docs/evaluation/limitations.md#3-technical-limits)).

## Related

- [Documentation overview](docs/README.md)
- [Security policy](SECURITY.md)
- [Limitations](docs/evaluation/limitations.md)
- [Test results](docs/evaluation/test-results.md)
- [Glossary](docs/glossary.md)
- [Citation metadata](CITATION.cff)
- [License](LICENSE)
- [Third-party notices](THIRD_PARTY_NOTICES.md)
