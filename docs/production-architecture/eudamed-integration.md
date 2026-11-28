# EUDAMED integration

> Part of the [production architecture concept](README.md) (section 4.5). Status: concept, not implemented. As of 2026-11-25.

## What this page answers

- Which reporting routes does the Submission Port serve, and when does Cohors switch from the NCA route to EUDAMED?
- How do outbox, inbox, identifiers and retries make sending to EUDAMED reliable and idempotent?
- When does the deadline clock close, and what happens if an acknowledgement is missing, implausible or negative?
- Which options exist for the access point and its keys, and which fallback routes remain if M2M or EUDAMED fails?

![EUDAMED integration – reporting route with acknowledgements, idempotency and evidence](diagrams/10-eudamed.png)

*Diagram 10 – EUDAMED integration, applies to variants A and B. Source: [10-eudamed.drawio](diagrams/10-eudamed.drawio), [SVG](diagrams/10-eudamed.svg).*

The Submission Port is the only way out ([rule 2](requirements-and-assumptions.md); [ADR-006](../decisions/ADR-006-eudamed-integration.md), decision 1). It serves three routes: the competent authority (NCA), EUDAMED and the notified body. The requirements apply to both variants; only the SoR differs (A: Azure SQL Database, B: SQL database in Fabric). Diagram 10 shows the target route via EUDAMED with an own access point (options 1 and 2 below); with option 3, a service provider operates it.

**Status of the vigilance module.** Sources retrieved from 2026-11-22 to 2026-11-24; references in [section 11.2](sources-and-icons.md).

| Topic | Status | Source |
|---|---|---|
| Mandatory modules | Since 2026-05-28, four modules have been mandatory: actor registration, UDI and device registration, notified bodies and certificates, market surveillance | Decision (EU) 2025/2371 of 2025-11-26, OJ L of 2025-11-27; Commission notice of 2025-11-27 |
| Vigilance module (VGL) | "in development"; no voluntary use before it becomes mandatory; no notice found in the Official Journal | The Commission's EUDAMED overview; the Commission's Q&A on the gradual roll-out (2025-12-05), questions 12 and 13 |
| Start of application | six months after the notice under MDR Art. 34(3) | MDR Art. 123(3)(d) as amended by Regulation (EU) 2024/1860 |
| Timeline | Commission (November 2025): notice Q4 2026, mandatory use Q2 2027, depending on the outcome of the audit. A secondary source of 2026-10-27 reports "not before 2028"; not checked against any primary source | Commission timeline (11/2025); secondary source |
| Interim route | national procedures under MDCG 2021-1 Rev.1. MIR form 7.3.1 mandatory since 2026-05-01; versions before December 2025 (SB 10781) invalid. After the start, only actions from the mandatory date onwards go into EUDAMED | MDCG 2021-1 Rev.1; the Commission's page "PMSV reporting forms" (as of 2026-05-07); Q&A, question 13 |
| M2M documentation | vigilance services only in the Playground: version 3.36.2 (2026-11-12), XSD 3.0.36.1, "DTX for Vigilance – services definition" (2026-11-12). The Production help (2.27.0 of 2026-07-24, XSD 3.0.30) contains no vigilance content | EUDAMED Information Centre (Production and Playground) |
| Device data under MDR Art. 29 | by 2026-11-28 at the latest (counting as in the Q&A, question 7) | MDR Art. 123(3)(e) |

**Conclusion.** The switchover date is configuration, not a release. Until then, Cohors reports via the NCA route. Both routes run in parallel; the switchover is made per report type, with four-eyes approval. The Playground is used for the contract tests.

**Routes.** The assignment is versioned configuration and is approved under the four-eyes principle.

| Report | Today (MDCG 2021-1 Rev.1) | After the vigilance module becomes mandatory |
|---|---|---|
| Serious incident (MIR) including final report | NCA of the Member State in which the incident occurred | EUDAMED; forwarded to this NCA on receipt (MDR Art. 92(5)) |
| FSCA and FSN | NCAs of the Member States in which the FSCA is carried out, and of the manufacturer's Member State | EUDAMED (MDR Art. 92(7)); FSN publicly accessible (MDR Art. 89(8)) |
| Trend report | responsible NCA | EUDAMED (MDR Art. 92(6)) |
| Periodic summary report (MDR Art. 87(9)) | as agreed with the coordinating NCA | EUDAMED |
| PSUR | notified body "by appropriate means" | EUDAMED to the notified body (MDR Art. 86(2)) |

The pilot also contains national rule packs, including for countries outside the EU [pilot state, ADR-006]. RA determines which routes production needs [open].

**NCA adapter.**

- It generates the MIR 7.3.1 as XML according to the official XSD/XSL package (SB 11252) and as PDF, plus the forms for FSCA, FSN and trend report.
- RA/PRRC sends via the channel that the respective NCA specifies [open per NCA]. Sending is automatic only where an NCA offers a machine channel.
- The proof of sending and the NCA's confirmation of receipt go into WORM storage with a hash. The proof of sending, recorded under the four-eyes principle, closes the deadline clock ([ADR-007](../decisions/ADR-007-deadline-clock.md)) [assumption].

**Outbox and inbox.**

1. Cohors generates the XML and validates it against the official XSD **before** RA/PRRC approves. The approval applies to the SHA-256 of this XML.
2. Report version, approval and outbox entry are created in one transaction in the SoR (A: Azure SQL Database; B: SQL database in Fabric).
3. A relay transfers the entry to Service Bus Premium. SessionId is the dossier, so that a PUT runs only after the POST that returns the DossierCode. MessageId is the submission ID.
4. The gateway checks the hash against the approval and inserts the module's EUDAMED security key. It base64-encodes the entire XML message, wraps it in SOAP, adds attachments as a base64-encoded ZIP attachment and hands it over to the access point.
5. The inbox is idempotent: each incoming message receives a unique ID in the SoR; only then does the status change.

Durable idempotency lies in the SoR (unique keys). Service Bus duplicate detection (GA†) only catches short-term duplicates: the window ranges from 20 seconds to 7 days, the default is 10 minutes; a larger window reduces throughput. Sessions (GA†) require Standard or Premium and cannot be toggled once a queue has been created.

**Identifiers.** Each message carries one dossier [assumption].

| Identifier | Assigned by | Purpose |
|---|---|---|
| Submission ID | Cohors, per send request | key of the outbox, MessageId in Service Bus, correlationID in the EUDAMED header |
| messageID | Cohors, per send request | unchanged on retry, with identical bytes |
| DossierExtId | Cohors, per dossier | own dossier identifier; reconciliation via GET before a repeated POST |
| DossierCode | EUDAMED, on POST | mandatory for every PUT |
| AS4 MessageId, ConversationId | access point | matching of the AS4 receipts |

Header data of each message: serviceID VIG_DOSSIER, serviceOperation (POST, PUT or GET), serviceAccessToken (the module's EUDAMED security key), serviceVersion, nodeCode (SRN) and nodeID (party ID of the access point). GET returns at most 300 entries per response. The mapping of follow-up and final reports to dossier actions, the transition of a dossier to "Submitted" and the search criteria of GET are not yet described [open].

**Acknowledgements.** EUDAMED has two levels:

- **AS4 receipt** between the access points. The access point keeps the status SENDING, DELIVERED or DELETED for each message. If the receipt is missing, the eDelivery AS4 profile reports the error EBMS:0301 (MissingReceipt).
- **Business acknowledgement**, generated asynchronously by EUDAMED: correlationID, ackCode and, per object, a responseCode such as SUCCESS or ERROR. One response can concern several objects; partial success is possible.

**States of a report.** The deadline clock closes only with the business acknowledgement (ADR-007); an AS4 receipt alone is not enough.

| State | Trigger | Deadline and consequence |
|---|---|---|
| APPROVED | four-eyes approval, hash fixed | running |
| IN_OUTBOX | outbox entry in the SoR | running; the age of the oldest entry is monitored |
| SENT | handover to the access point | running |
| DELIVERED | AS4 receipt present, no business acceptance yet | running |
| ACKNOWLEDGED | SUCCESS for all objects | closed, met or missed (ADR-007) |
| PARTIAL | SUCCESS and ERROR mixed | running for the failed objects; only these are resent |
| REJECTED | ERROR for all objects | running; Sev 1 alert, new report version with new approval |
| UNKNOWN | no receipt within 15 minutes, or EBMS:0301 | running; reconciliation via GET before every retry |
| ACK_REVIEW | acknowledgement violates a plausibility rule | running; RA/PRRC decides under the four-eyes principle |
| FALLBACK_ROUTE | RA/PRRC chooses a fallback route | running until proof via the fallback route |

**Retries.**

| Level | Rule |
|---|---|
| Relay → Service Bus | at least once; the gateway detects duplicates by the submission ID in the SoR |
| Gateway → access point | backoff with jitter, only on transport errors, timeouts and 5xx without an acknowledgement code; same messageID, same bytes; number of attempts configurable [pilot state ADR-006: three] |
| Access point → EUDAMED | according to the PMode; the eDelivery AS4 1.15 profile calls the parameters for retry and duplicate detection "implementation-dependent" [open, query to DIGIT] |
| After ERROR | no automatic retry; new report version with new approval |
| In state UNKNOWN | first reconciliation via GET, only then a retry |

EUDAMED publishes no rules on duplicate messageIDs, retries, timeouts and message sizes [open]. The service definition describes PUT as idempotent.

**Plausibility of the acknowledgement time** (ADR-007, amendment of 2026-11-24) [assumption]:

| Check | Rule |
|---|---|
| Matching | correlationID belongs to an open submission |
| Lower limit | acknowledgement time ≥ own sending time − tolerance |
| Upper limit | acknowledgement time ≤ arrival in the inbox + tolerance |
| Uniqueness | each acknowledgement is processed only once |
| Sender | valid signature of the expected partner |

If an acknowledgement violates a rule, the report moves to ACK_REVIEW: the deadline stays open, RA/PRRC is alerted and decides under the four-eyes principle. The clocks of all systems involved are synchronised, and their drift is monitored [assumption]. Three points in time are stored: sending, AS4 receipt and business acknowledgement. RA/PRRC decides per channel which of them counts legally [open].

**Replay protection and authentication.**

- Gateway, access point and inbox authenticate each other via mTLS or managed identity; there are no static shared keys. Secrets come only from Key Vault.
- Gateway and inbox have no public endpoints.
- Production mode has only production targets. A change of target is a configuration change with approval. The production build contains no simulator or test functions.
- Message and acknowledgement IDs that have already been processed are discarded and reported to Microsoft Sentinel as a security event.
- The access point checks the WS-Security signature of incoming messages according to the PMode [assumption].

**Pre-check before sending** (MDR Art. 123(3)(ec)).

- The checks cover: device registered (except devices placed on the market under Directives 90/385/EEC or 93/42/EEC), manufacturer active, certificate valid; in addition, the transitional rule under MDR Art. 120 [pilot state, ADR-006].
- The data source is the registration data from EUDAMED, reconciled with the data product from the PLM [assumption]. An uncertain answer counts as failed. The result goes into the audit chain.
- A failure does not stop any deadline: Cohors escalates immediately to RA/PRRC. The procedure for this case is [open].

**Access point.** EUDAMED requires an own CEF eDelivery access point with AS4. Any conformant product is permitted; EUDAMED itself uses Domibus. According to the Commission, the access point is to be installed "on specific hardware on premises". Whether operation in Azure or by a service provider is sufficient must be clarified with DIGIT and SANTE [open].

| Option | Set-up | Assessment |
|---|---|---|
| 1 Own access point in Azure | two VMs in two zones, own subnet, managed database, certificate and key in Key Vault Premium (integration below); inbound traffic via Azure Firewall (DNAT) without TLS inspection [assumption] | full control, same operating processes as Cohors; wording "on premises" [open] |
| 2 Own access point in the data centre | connection via ExpressRoute | matches the wording; additional operating site |
| 3 Service provider | 3rd Party Agreement per environment; supplier control under ISO 13485 clause 7.4 | least in-house operation; the service provider processes the reports |

- An economic operator may have up to two access points. Whether the second may serve as a backup is [open].
- The PMode determines push or pull [open]. Push needs an inbound path, an allowlist if DIGIT names addresses, and mTLS if the PMode requires it.
- VMs and software of the access point are not priced in [table T6](sizing-and-costs.md) ([section 5.7](sizing-and-costs.md)).

**Certificates and keys.**

- EUDAMED does not publish the certificate type and issuer [open]. The contact for PKI and PMode is the DIGIT team for eDelivery (EC-EDELIVERY-SUPPORT@ec.europa.eu). Its PKI service (CommisSign-2) is aimed at projects of public administrations; whether economic operators use it is not stated.
- The certificate and private key of the access point are in the vault "EUDAMED" of Key Vault Premium ([section 4](shared-building-blocks.md), key management) [assumption]. The key signs outgoing messages and decrypts incoming ones, insofar as the PMode provides for encryption. How the access point uses it depends on the AS4 product [open]:

| Integration | Properties |
|---|---|
| (a) Key operations in Key Vault | The key is HSM-protected, not exportable and never leaves Key Vault. The access point signs and decrypts via the REST operations (Sign, Decrypt, Unwrap) or an SDK. Java-based products can use the JCA provider of Key Vault; according to Learn, it needs the "sign" permission for certificates with a non-exportable key and supports RSA only with RSASSA-PSS. Prerequisite: the AS4 product can hand off key operations to an external provider |
| (b) Local keystore | Certificate with an exportable, software-protected key, retrievable only by the identity of the access point. The key then resides in the keystore of the access point and is not HSM-protected; according to Learn, HSM keys are not exportable. Rotation and expiry monitoring remain in Key Vault |

- **Algorithms.** According to Learn, Key Vault signs with RSA (RS256 to RS512, PS256 to PS512) and EC (ES256 to ES512); EdDSA is not listed. Only RSA keys can decrypt (recommended: RSA-OAEP-256), EC keys cannot. According to Learn, Key Vault does not offer a complete native PKCS#11 interface; an AS4 product that addresses HSM keys only via PKCS#11 needs integration (b). Which algorithms the PMode requires is [open]. If it requires an algorithm that Key Vault does not offer, only integration (b) remains, provided it is an RSA or EC key; for other key types, where the key is stored must be decided anew. The integration is decided together with the AS4 product.
- **EUDAMED security key** (per module):
  - The LAA generates it; it is displayed only once. A newly generated key invalidates messages with the old key.
  - It is stored immediately in the vault "EUDAMED" under the four-eyes principle and rotated only when no report is open.
  - The gateway inserts it only when sending. It never appears in WORM storage, logs or traces.
- **Expiry.** Via Event Grid (GA†), Key Vault reports `CertificateNearExpiry` and `SecretNearExpiry` 30 days before expiry and `KeyNearExpiry` according to the rotation policy. Events are raised only for new versions and only if the event subscription already exists. A daily job therefore also checks 60, 30 and 7 days before expiry [assumption].

**Commissioning.**

1. Actor with SRN and an active Local Actor Administrator (LAA).
2. Devices registered (see pre-check).
3. Access point with party ID and certificates.
4. Playground: request access with a business justification, test against VIG_DOSSIER and keep the evidence (XML requests and responses, SRN, party ID in the Playground).
5. Production: submit "Request a new M2M access" in EUDAMED with the proof of testing and send "Technical onboarding – template.docx" to SANTE-EUDAMED-SUPPORT@ec.europa.eu. After the access point has been activated, the LAA generates the EUDAMED security key.
6. Set the switchover date as configuration, with four-eyes approval.

**Versions.** Once EUDAMED is fully functional, the Commission usually announces changes six months in advance; old and new XSD then apply in parallel. During development, it is four to six weeks. The gateway therefore supports two XSD versions at the same time and tests each of them in the pipeline against the Playground ([section 4.6](operations-and-validation.md)). RA and IT follow the EUDAMED Information Centre [assumption].

**Evidence.**

- Stored are the payload XML with SHA-256, the original AS4 receipt, the business acknowledgement, the response files of the bulk upload and the proofs of sending of the NCA route.
- The storage is Blob Storage with a locked time-based retention policy at container level (WORM, GA†), at least 15 years [assumption]. A locked policy cannot be deleted or shortened; it can be extended at most five times.
- The hashes are in the SoR (A: ledger tables with digests; B: hash chain with chain heads, anchored in Azure Confidential Ledger, [section 7.3](variant-b-fabric-only.md)).

**Monitoring.** SLOs and alerts are set out in [section 4.3](monitoring.md). Also monitored are the age of the oldest outbox entry, the dead-letter queue, the number of reports in state UNKNOWN, the status of the access point per message and the expiry of certificates and keys.

**Fallback routes.**

- **Today.** If automatic sending to the NCA fails, RA/PRRC sends via the NCA's channel.
- **After mandatory use begins.**
  1. M2M disrupted: after a hash check, RA/PRRC uploads the approved XML from WORM storage by bulk upload in the EUDAMED user interface [assumption: same format]. The response file goes into WORM storage; only objects with ERROR are resent.
  2. EUDAMED unavailable: report to the NCA under the emergency procedure that the Commission and the NCAs provide for this case [open].
- If nothing has been delivered at 90 % of the deadline, RA/PRRC decides on the fallback route [assumption]; the deadline alarms follow ADR-007.
- The fallback routes work from WORM storage and do not need the SoR (important for variant B, [section 7.3](variant-b-fabric-only.md)).

**Access.** Agents have no access to EUDAMED, the NCA routes or the outbox ([section 4.4](llm-security.md), layer 6). Sending requires the RA/PRRC role, four-eyes approval and the status "report approved" (ADR-006, decision 1).

**Open in this section** (collected in [section 10](open-points.md)):

- Mandatory date of the vigilance module; emergency procedure if EUDAMED fails.
- Operating site of the access point, certificate type and issuer, PMode (push or pull, retry, duplicate detection), second access point as a backup.
- EUDAMED rules on duplicates, retries, timeouts and message sizes; threshold for the business acknowledgement ([section 4.3](monitoring.md)).
- Mapping of follow-up and final reports, transition to "Submitted", search criteria of GET.
- Legally relevant point in time per channel; NCA channels; required national routes.
- Integration of the access point's key (key operations in Key Vault or local keystore, depending on the AS4 product), fit of the algorithms in the PMode and region of the access point (A3).
- Procedure for a failed pre-check.

## Related

- [System context](system-context.md)
- [Shared building blocks of both variants](shared-building-blocks.md)
- [Monitoring](monitoring.md)
- [Open points](open-points.md)
- [ADR-006: EUDAMED integration through a separate gateway, simulator first](../decisions/ADR-006-eudamed-integration.md)
- [Regulatory requirements](../regulatory-requirements.md)
