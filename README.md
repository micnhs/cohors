# Cohors – AI-assisted post-market surveillance and vigilance for Class III implants

Cohors is a **prototype** for post-market surveillance (PMS) and vigilance of class III implants in the markets of the **EU, Ireland (IE), Great Britain (GB) and Northern Ireland (NI)**. It runs on Azure and covers the path from field signal to vigilance report under the EU MDR. AI agents in Microsoft Foundry prepare signals, assess them medically, correlate them and draft reports. **People make every regulatory decision.** Deadlines, workflow, rules and statistics are deterministic. Every decision is recorded in an audit trail based on Azure SQL ledger tables.

A medical device is not finished once it is on the market. Under the EU Medical Device Regulation (EU) 2017/745 (MDR), its manufacturer must run a PMS system for each device: a systematic procedure, kept up to date in cooperation with importers, distributors and other economic operators, that proactively collects and reviews experience with the device on the market and identifies any need for immediate corrective or preventive action (MDR Art. 2(60), 83). PMS is part of the manufacturer's quality management system (QMS), and what it finds flows back into risk management, the clinical evaluation, the instructions for use and the design (Art. 83(3)). The most time-critical part is vigilance: serious incidents must reach the authorities within days of the manufacturer becoming aware of them (Art. 87). Cohors is for the PMS, vigilance, regulatory affairs (RA) and quality assurance (QA) teams who carry this duty, and for the Azure architects who build their systems.

> [!NOTE]
> Cohors is not a medical device, uses fictional case data and is not legal advice. Cohors is not an official Microsoft product and is not supported by Microsoft. Read [Known limitations and disclaimer](#known-limitations-and-disclaimer) before you reuse it.

## The PMS problem

Signals about a device reach the manufacturer from many directions: hospitals and surgeons, patients, distributors, the manufacturer's own field staff, the scientific literature, registries and the authorities. Each signal raises two questions. Is it an *incident*, that is, a malfunction or deterioration of the device, a use error due to its ergonomic features, inadequate information from the manufacturer or an undesirable side-effect (Art. 2(64))? And is it a *serious incident*, one that directly or indirectly led, might have led or might lead to a death, a serious deterioration in someone's state of health or a serious public health threat (SPHT) (Art. 2(65))? Serious incidents are reported to the authorities and investigated (Art. 87, 89). Other incidents and expected side-effects are recorded and analysed in the PMS system (Art. 83(2)), and a statistically significant increase in their frequency or severity is reported as a trend (Art. 88). Five things make this hard:

- **Growing signal volumes.** Complaints, field feedback, literature and registries all feed the PMS system, in every format from hospital letters to phone notes. Each signal has to be read, coded and assessed.
- **Short, hard deadlines.** A serious incident must be reported immediately once the manufacturer has established a causal relationship with its device, or finds one reasonably possible, and at the latest 15 days after becoming aware of it. The limit is 10 days for a death or an unanticipated serious deterioration in health, and 2 days for an SPHT (MDR Art. 87(3)–(5)).
- **Personal responsibility.** A named person responsible for regulatory compliance (PRRC) must ensure that the PMS and vigilance duties are met (Art. 15(3)(c) and (d)).
- **Incomplete information is normal.** The clock runs from awareness, not from a complete file. An incomplete initial report comes first where needed (Art. 87(6)), and doubt about reportability is no reason to wait (Art. 87(7)).
- **Proof.** Every decision must be traceable in the manufacturer's QMS (MDR Art. 10(9); EN ISO 13485:2016 §4.2.5).

Language models read and draft faster than people. Cohors shows how to use that speed without handing a model a decision with legal effect.

### Why signals get lost

Signals rarely arrive as one clear report. They come as complaints, letters, literature, registry data, social media and authority notices. Germany's Federal Institute for Drugs and Medical Devices (BfArM) received 63,603 risk reports on medical devices in 2025, about 37 % more than the 46,326 of 2024; 8,606 of the 2025 reports concerned implants (public statistics · source: BfArM, see [References](docs/references.md#public-statistics-and-cases) · status 2026-03-13). Two public cases follow, summarised here from authority sources only:

- **An implanted heart pump: evidence from different data types.** In June 2021 the manufacturer stopped selling and distributing the pump. The US Food and Drug Administration (FDA) cites an increased risk of neurological adverse events and death, and pumps that may stop and then restart late or not at all; it monitors the device through literature, clinical trials, post-approval studies and device reports. *In Cohors:* reports from hospitals and patients, literature case reports on the manufacturer's own devices and authority notices on its own products all enter as signals of one data model ([`schemas.py`](backend/app/schemas.py) l. 58; [`literature_service.py`](backend/app/connectors/literature_service.py) l. 408; [`fsn_service.py`](backend/app/connectors/fsn_service.py) l. 200). Several signals can belong to one case ([`models.py`](backend/app/models.py) l. 290), and reviewers link a case, with a justification, to duplicates, related cases, same-lot trends and literature or safety notices (l. 295–311; [`links.py`](backend/app/services/links.py) l. 58–91). A shared ontology over these channels exists only in the optional Fabric add-on.
- **Macro-textured breast implants: traceability decides speed.** Ireland's Health Products Regulatory Authority (HPRA) associates breast implant-associated anaplastic large cell lymphoma (BIA-ALCL) mainly with macro-textured implants. According to Ireland's National Office of Clinical Audit (NOCA), everyone in Ireland who had received breast implants since 1990 was informed in 2019 of the signs and of a potential, very low risk. With no national registry, healthcare providers had to review theatre diaries and patient charts to find them. A serious incident management team recommended an implant registry, and NOCA began developing one in 2023. *In Cohors:* signals and cases carry the device and the lot ([`models.py`](backend/app/models.py) l. 234–235, 256–257), and lot exposure records the units sold and implanted per market (l. 172–180). Finding the patients needs a registry or hospital records outside Cohors.

These cases are not claims about prevention. They show what a PMS system has to connect: different data types across channels, and each device to its lot and its patients.

## PMS process and use case

### The PMS process under the MDR

Each manufacturer plans, runs and keeps up to date a PMS system for each device, as part of its QMS and proportionate to the risk class and the type of device (Art. 83(1)). The system actively and systematically gathers, records and analyses data on quality, performance and safety over the device's whole lifetime, draws conclusions and drives preventive and corrective action (Art. 83(2)). A PMS plan sets out how: sources, methods to assess the data and investigate complaints, indicators and thresholds, the trend method with its observation period, and a plan for post-market clinical follow-up (PMCF) or the reason why none is needed (Art. 84, Annex III). The results update the benefit-risk determination and risk management, the design and manufacturing information, the instructions for use and labelling, the clinical evaluation and the summary of safety and clinical performance (SSCP), and show where preventive, corrective or field safety corrective action is needed (Art. 83(3)). The process has these parts:

- **Sources.** Complaints, field feedback, literature, registries and public information about similar devices (Annex III).
- **Signal detection.** Is it an incident, is it serious, does it add to a trend? In Cohors, agents extract and code the facts; rule packs and statistics evaluate them.
- **Vigilance (Art. 87, 89).** Serious incidents and field safety corrective actions (FSCA) are reported within the deadlines. The manufacturer investigates each serious incident without delay, including a risk assessment, and must not alter the device or a sample of the batch concerned in a way that could affect the later evaluation of the causes before it has informed the authorities (Art. 89(1)). Follow-up reports continue until the final report with the findings of the investigation (Art. 89(5)). Covered by Cohors: reporting, deadlines and the follow-up chain up to the final report; the investigation itself is a QMS activity.
- **Trend reporting (Art. 88).** A statistically significant increase in the frequency or severity of non-serious incidents or of expected undesirable side-effects that could significantly affect the benefit-risk analysis is reported. The PMS plan specifies how such an increase is established and over which observation period (Art. 88(1)). Covered.
- **FSCA and field safety notice (FSN) (Art. 87(8), 89(8)).** Partial: Cohors drafts; deciding on and carrying out the action stay in the QMS.
- **Periodic safety update report (PSUR) (Art. 86).** For classes IIa, IIb and III: the conclusions of the benefit-risk determination, the main PMCF findings, and the sales volume with an estimate of the size and characteristics of the population using the device. Updated at least every two years for class IIa and at least annually for classes IIb and III; for class III and implantable devices it goes through EUDAMED to the notified body, which adds its evaluation (Art. 86(1), (2)). Partial: a draft with data sections.
- **Post-market clinical follow-up (Annex XIV Part B).** A continuous process that updates the clinical evaluation: the manufacturer proactively collects and evaluates clinical data from the use of the CE-marked device within its intended purpose, to confirm safety and performance over the expected lifetime and to detect emerging risks. Not implemented; an extension.

What Cohors covers, partly covers or leaves to the QMS: [Scope](docs/post-market-surveillance.md#scope-covered-partial-and-extensions); sources in detail: [Signal sources](docs/post-market-surveillance.md#signal-sources).

### Case study: a letter, an inlay and a running deadline

**Scenario (fictional).** A manufacturer of hip implants receives a letter from an orthopaedic surgeon: a ceramic inlay fractured three years after implantation, and the patient had to undergo revision surgery. Two days earlier, a member of the field staff had already noted the same complaint during a phone call. Under MDCG 2023-3 Rev. 2, the reporting period runs from the day on which **the first employee or representative** of the manufacturer becomes aware of the possibly serious incident. So the period is already running before the letter arrives. Further clues may lie in complaints, lot data, the literature, field safety notices from other authorities and older cases.

**The problem.** Signals arrive in fragments and through many channels: hospital letters, emails, PDF uploads, patient messages and phone notes, often vague and incomplete, such as an unfinished phone note or a social-media rumour without any device data. For class III implants the reporting periods are short (2, 10 or 15 days, see [The PMS problem](#the-pms-problem)), traceability through the Unique Device Identifier (UDI) and the lot is decisive, and every decision needs a justification that can be checked later. Manual research across several systems takes up the time that is then missing for the expert assessment.

**Use case.** The examples come from a fictional manufacturer of cardiovascular and orthopaedic implants, all class III. The fictional sample signals are in [`samples/`](samples/); three scenarios (death after stent thrombosis, a cluster of early battery depletion, a loosening hip implant) are described in [the use case](docs/post-market-surveillance.md#use-case-a-fictional-implant-manufacturer).

**Roles and audiences.** The medical reviewer, the RA reviewer, the PRRC and QA share the vigilance work; auditor and admin complete the six application roles ([Roles and responsibilities](docs/post-market-surveillance.md#roles-and-responsibilities)). What each audience gains: [Who benefits, and when reuse pays off](#who-benefits-and-when-reuse-pays-off).

| Role | Task in Cohors |
|---|---|
| Medical reviewer | Checks the AI assessment medically, requests information (`REQUEST_INFO`), defers the case (`DEFER`) or passes it on to RA |
| RA reviewer | Decides on reportability, edits reports and submits them |
| PRRC (MDR Art. 15) | Approves reports (four-eyes principle) and receives deadline escalations from 75 % |
| QA | Steers the learning loop: precedents, gold set and change proposals |
| Auditor | Has read access to the audit trail and the ledger verification |
| Admin | Manages settings and the master data synchronisation, and starts jobs manually |
| Architects and operations | Run the Azure platform, Foundry, AI Search and, optionally, Fabric |

**Goals of the prototype.**

- Capture signals from heterogeneous sources in a structured way and assign them to device and lot.
- Provide a traceable medical assessment with an independent second opinion, as a **proposal**.
- Calculate deadlines deterministically from the awareness date and escalate them.
- Draft reports (manufacturer incident report MIR 7.3.1, FSCA, trend, periodic summary report (PSR), PSUR), approve them, submit them through a gateway simulator and record the process, including the acknowledgement, in the audit trail.
- Learn from corrections in a controlled way, through precedents and approved changes, **without fine-tuning**.

**Limits.** Cohors provides no figures on effectiveness or return on investment (ROI). There is no production connection to EUDAMED or the authorities and no completed validation under EN ISO 13485:2016 §4.1.6. The data are synthetic. Whether the system falls under the AI Act must be assessed with your own legal department ([AI Act and data protection](docs/regulatory-requirements.md#ai-act-and-data-protection)).

### Who does what: AI, rules, jobs and people

| Category | Building blocks | Decides? |
|---|---|---|
| **AI agents** (Microsoft Foundry, prompt agents) | Signal intake, medical assessment, medical reconciliation (comparison with precedents), medical verifier (independent second opinion), correlation, risk and criticality, regulatory reporting (plus its PSUR profile), literature screening | No, only proposals, drafts and rationales |
| **Deterministic services in the backend** | Workflow and state machine, rule packs EU/IE/GB/NI, deadline calculation, IMDRF code binding, statistics and trend, four-eyes check, pseudonymisation of personally identifiable information (PII), report mapping, audit and ledger | Implement rules and deadlines in code |
| **Background jobs** (Container Apps jobs) | Deadline Watch (every 15 minutes), FSN retrieval, EUDAMED master data synchronisation, literature monitoring, optional sync of the search index `historical-signals`, SQL setup | No, they create alerts, signals and data |
| **People** | Medical reviewer, RA reviewer, PRRC, QA | **Yes**, through authenticated approvals with role and justification |

The backend orchestrates the agents one after the other. Agents have no write or approval rights: the backend executes their tool calls (function calling), and their results are validated and stored with an audit record. For each agent run, the backend writes the model, model version, reasoning effort and prompt hash to the audit trail (`AGENT_RUN`).

### One case end to end

```mermaid
flowchart TD
  SRC[/"Field signals<br/>email, PDF, upload, connectors"/]
  INT(["Intake agent<br/>extracts fields, flags duplicates"])
  CASE["Case<br/>awareness date, status"]
  MED(["Medical agents<br/>assessment + blinded verifier"])
  RISK(["Correlation and risk agents<br/>statistics, SPHT indicators"])
  CLK["Deadline clock<br/>2 / 10 / 15 days"]
  MR{{"Medical review"}}
  RA{{"RA review<br/>reportable?"}}
  CL["Closed<br/>not reportable"]
  REP(["Reporting agent<br/>drafts narrative"])
  PRRC{{"PRRC approval<br/>four eyes"}}
  GW["EUDAMED gateway<br/>pre-check"]
  CA[/"Authority<br/>simulator in the pilot"/]
  TR["Trend statistics<br/>PMS plan indicators"]
  LED[("Hash-chained ledger")]

  SRC --> INT --> CASE --> MED --> RISK --> MR --> RA
  RISK --> CLK
  MR -. "request information,<br/>clock keeps running" .-> SRC
  RA -- "no" --> CL
  RA -- "yes" --> REP --> PRRC --> GW --> CA
  CA -- "acknowledgement:<br/>follow-up or close" --> CASE
  CLK -. "escalates from 75 %" .-> PRRC
  CASE --> TR
  TR -- "breach: trend case" --> CASE
  CASE & MR & RA & PRRC & GW -.-> LED

  classDef agent fill:#dbeafe,stroke:#1d4ed8,color:#0b1f4d
  classDef core fill:#e5e7eb,stroke:#374151,color:#111827
  classDef human fill:#fde68a,stroke:#b45309,color:#422006
  classDef ext fill:#ffffff,stroke:#6b7280,color:#111827,stroke-dasharray:4 3
  classDef ledger fill:#dcfce7,stroke:#15803d,color:#052e16
  class INT,MED,RISK,REP agent
  class CASE,CLK,CL,GW,TR core
  class MR,RA,PRRC human
  class SRC,CA ext
  class LED ledger
```

Source: [`process-pms-end-to-end.mmd`](docs/diagrams/process-pms-end-to-end.mmd)

| Shape | Meaning |
|---|---|
| Stadium, blue | An agent proposes, with a rationale. |
| Rectangle, grey | The deterministic core decides: state machine, rule packs, deadline clock, statistics, gateway checks. |
| Hexagon, yellow | A person decides, under the four-eyes principle where required. |
| Parallelogram, dashed | Outside Cohors: reporters, connectors, authorities. |
| Cylinder, green | Hash-chained ledger; dotted lines show the decisions it records. |

| Step | Agents propose | The core or a person decides |
|---|---|---|
| 1. Intake | The intake agent extracts device, lot, event, outcomes and reporter, and flags a possible duplicate. | The core stores the awareness date (receipt time if none is given) and checks the UDI-DI against the lot. A duplicate is linked to the existing case: no second deadline. |
| 2. Triage | The intake agent proposes a priority. | The core opens the [case](docs/glossary.md#case) and moves it from `RECEIVED` to `TRIAGED`. |
| 3. Medical assessment with blinded verification | A medical agent proposes category, IMDRF codes and rationale; the [blinded verifier](docs/glossary.md#blinded-verifier) assesses the same input without seeing that proposal. Correlation and risk agents add rates and SPHT indicators. | If the verifier disagrees, its shorter deadline applies as a protective deadline and the medical reviewer resolves the dissent. The reviewer accepts, corrects with a reason, defers or requests information. If a core agent fails, the [fail-safe](docs/glossary.md#fail-safe) sends the case to manual assessment. |
| 4. Reportability | Category and deadline proposals; the risk agent can only tighten them. | The rule pack derives category and deadline from the medical facts; the stricter result wins. RA decides with a justification, and the ledger records any override of the AI proposal. "Not reportable" needs a second person and is blocked while an awareness question is open. |
| 5. Deadline clock (running since step 3) | – | The [deadline clock](docs/glossary.md#deadline-clock) counts 2, 10 or 15 days from awareness (Art. 87(3)–(5)). A [protective deadline](docs/glossary.md#protective-deadline) set at the first assessment holds until a person resolves it; relaxing a deadline needs a second person. Checks run every 15 minutes on Azure (every 60 seconds locally) and escalate at 50, 75, 90 and 100 %, to the PRRC from 75 %. |
| 6. Four-eyes approval | The reporting agent drafts the narrative of the manufacturer incident report (MIR); all numbers come from deterministic code. | Only the PRRC approves, never as author or last editor ([four-eyes principle](docs/glossary.md#four-eyes-principle)). An incomplete initial report needs an explicit acknowledgement and justification (Art. 87(6)). |
| 7. Submission via the gateway | – | The [EUDAMED gateway](docs/glossary.md#eudamed-gateway-and-simulator) runs a pre-check and sends the report through the rule pack's channel; in the pilot a simulator answers. An acknowledgement meets the deadline; a failure returns the report to draft, and the clock keeps running. |
| 8. Follow-up report | The reporting agent drafts the narrative. | The acknowledgement opens a follow-up deadline of 30 days (a pilot value, not a legal period). RA or the PRRC opens each follow-up with a justification, linked to the acknowledged report, until the final report (Art. 89(5)). |
| 9. Trend and learning | The reporting agent drafts the trend narrative. | Statistical tests decide on a breach and open a trend case (Art. 88). QA approves precedents with four eyes; a change goes live only after a passed [eval gate](docs/glossary.md#eval-gate), and learned rules may only tighten. |

Ledger events and tests per step: [One case from signal to report](docs/post-market-surveillance.md#one-case-from-signal-to-report); reporting routes until the EUDAMED vigilance module is mandatory: [Where reports go today](docs/post-market-surveillance.md#where-reports-go-today).

## Who benefits, and when reuse pays off

**Who benefits**

- **PMS and vigilance teams of manufacturers:** a worked design in which agents take over reading, coding and drafting, while deadlines, approvals and evidence stay deterministic and auditable.
- **Azure architects with MedTech customers:** five design principles traced to code (see [Five design principles](#five-design-principles)), Bicep for the Azure core, a local profile for workshops, and a traceability matrix from MDR, MDCG and EN ISO 13485 obligations to mechanisms, code and tests ([Regulatory requirements](docs/regulatory-requirements.md)).
- **QA and RA:** a tamper-evident ledger for audits, four-eyes checks, and a learning loop in which nothing changes without QA.

**Similar requirements outside PMS**

PMS teams remain the primary audience. Several other reporting duties share the shape of vigilance: a period that starts at awareness, or at classification, and does not wait for a complete file; in most of them a first report that may be incomplete or staged and is completed later; a decision on reportability that a person takes and must be able to justify; and a record that shows afterwards, tamper-evident, who decided what, when and on which basis. Cohors implements none of these duties. Its building blocks carry over: a rule core with versioned deadlines, four-eyes approval, a hash-chained ledger and agents that only propose. What changes is mostly timing, as [Outlook: other reporting duties](docs/adapting-cohors.md#outlook-other-reporting-duties) explains.

| Use case | Duty and periods | Legal basis |
|---|---|---|
| Pharmacovigilance for medicinal products | The marketing authorisation holder reports serious suspected adverse reactions, in the EU and in third countries, within 15 days, and non-serious ones occurring in the EU within 90 days, both following the day it gained knowledge | Directive 2001/83/EC Art. 107(3) |
| Safety reporting in clinical trials | The sponsor reports a suspected unexpected serious adverse reaction (SUSAR) that is fatal or life-threatening as soon as possible and at the latest 7 days after becoming aware of it, any other SUSAR at the latest after 15 days; an incomplete first report of a fatal or life-threatening SUSAR is completed within a further 8 days | Regulation (EU) No 536/2014 Art. 42(2), Annex III Section 2.4 |
| Serious incidents with high-risk AI systems | The provider reports a serious incident at the latest 15 days after awareness, 2 days for a widespread infringement or a serious and irreversible disruption of critical infrastructure, and 10 days in the event of a death; an incomplete first report is allowed. For AI systems that are medical devices or their safety components, only infringements of obligations protecting fundamental rights are notified under the AI Act; other serious incidents remain MDR vigilance. The rules on high-risk classification, requirements and obligations (Chapter III, Sections 1 to 3) apply from 2 December 2027 (Annex III) or 2 August 2028 (Annex I) | Regulation (EU) 2024/1689 (AI Act) Art. 73(2)–(5), (10); Art. 113 as amended by Regulation (EU) 2026/1744 |
| Cybersecurity incidents and exploited vulnerabilities | NIS2: early warning within 24 hours and incident notification within 72 hours of awareness, final report within one month. DORA, for financial entities: initial notification within 4 hours of classifying an incident as major and at the latest 24 hours after awareness. CRA, for manufacturers of products with digital elements: early warning within 24 hours and notification within 72 hours for actively exploited vulnerabilities and severe incidents, from 11 September 2026 | Directive (EU) 2022/2555 Art. 23(4); Regulation (EU) 2022/2554 Art. 19(4) with Delegated Regulation (EU) 2025/301 Art. 5(1); Regulation (EU) 2024/2847 Art. 14(2), (4) and Art. 71(2) |
| Personal data breaches | The controller notifies the supervisory authority without undue delay and, where feasible, within 72 hours after becoming aware, unless the breach is unlikely to result in a risk to people's rights and freedoms; information may follow in phases, and every breach is documented | Regulation (EU) 2016/679 (GDPR) Art. 33(1), (4), (5) |

**Reuse pays off when**

- you have to shorten the path from field signal to report without giving a model a decision with legal effect;
- you have to show auditors who decided what, when and on which basis;
- you adapt Cohors to another manufacturer, device class or market: the deadline clock, the ledger, the human gates and the evaluation harness stay, while rule packs, catalogues, gateway and master data change ([Adapting Cohors](docs/adapting-cohors.md)).

**It does not pay off (yet) when**

- you need a validated system in production now: Cohors is not validated and does not replace a QMS ([Known gaps](docs/regulatory-requirements.md#known-gaps));
- you must file real reports today: every channel ends in the simulator, the EUDAMED vigilance module is not yet mandatory, and until it is, production needs the national reporting route ([Where reports go today](docs/post-market-surveillance.md#where-reports-go-today));
- you want to process real health data without hardening first: demo sign-in, the shared secrets between backend and gateway, acknowledgement callbacks without replay protection, the simulator and the regex-based redaction must be dealt with ([Before production](docs/architecture/security-and-compliance.md#before-production));
- your main need is PSUR, PMCF, complaint handling or CAPA: these are partial, extensions or outside Cohors;
- you expect high volumes from day one: the work queue lives in memory in each backend replica, and moving it to a durable broker, the first step of the [Scaling path](docs/architecture/system-overview.md#scaling-path), is not implemented yet.

## Architecture

```mermaid
flowchart TB
  USR{{"PMS team, six roles<br/>sign-in with Entra ID"}}
  SRC[/"Signal sources<br/>reporters, literature, FSN publishers"/]
  AGW["Application Gateway with WAF<br/>only public entry point"]

  subgraph ACA["Azure Container Apps environment, internal"]
    FE["Frontend<br/>React single-page app"]
    API["Backend API with deterministic core<br/>state machine, deadline clock,<br/>rule packs, ledger writer"]
    GW["EUDAMED gateway<br/>pre-check, XML, AS4, simulator"]
    JOB["Scheduled jobs<br/>deadline watch, connectors, SQL setup"]
  end

  AG(["Agents in Microsoft Foundry<br/>propose, JSON output"])

  subgraph DATA["Azure data and platform services"]
    SQL[("Azure SQL Database<br/>ledger tables, hash chain")]
    BLOB[("Blob Storage<br/>documents, ledger digests")]
    AIS[("AI Search<br/>knowledge bases, similar cases")]
    KV["Key Vault<br/>secrets, certificates"]
    MON["Azure Monitor<br/>traces, logs, alerts"]
  end

  AUTH[/"EUDAMED or national authority<br/>simulated in the pilot"/]

  subgraph OPT["Optional add-on, profile F"]
    FAB[("Microsoft Fabric<br/>mirror, semantic model, data agent")]
  end

  USR -- "HTTPS" --> AGW
  SRC -- "upload or API" --> AGW
  AGW -- "/" --> FE
  AGW -- "/api" --> API
  AGW -- "/gateway, /sim" --> GW
  SRC -. "FSN, literature, master data,<br/>pulled on a schedule" .-> JOB
  API -- "agent runs" --> AG
  API <-- "report out,<br/>acknowledgement back" --> GW
  GW -- "AS4 message" --> AUTH
  API --> SQL
  API --> BLOB
  API -- "retrieval" --> AIS
  API -. "secrets" .-> KV
  API -. "telemetry" .-> MON
  JOB -- "deadline checks" --> SQL
  SQL -. "mirroring, read-only" .-> FAB
  API -. "analytics,<br/>SQL fallback" .-> FAB

  classDef agent fill:#dbeafe,stroke:#1d4ed8,color:#0b1f4d
  classDef core fill:#e5e7eb,stroke:#374151,color:#111827
  classDef human fill:#fde68a,stroke:#b45309,color:#422006
  classDef ext fill:#ffffff,stroke:#6b7280,color:#111827,stroke-dasharray:4 3
  classDef ledger fill:#dcfce7,stroke:#15803d,color:#052e16
  class AG agent
  class AGW,FE,API,GW,JOB,AIS,KV,MON,FAB core
  class USR human
  class SRC,AUTH ext
  class SQL,BLOB ledger
```

Source: [`architecture-system-overview.mmd`](docs/diagrams/architecture-system-overview.mmd)

| Shape | Meaning |
|---|---|
| Hexagon | People who decide |
| Parallelogram, dashed | Outside Cohors |
| Stadium | Agents (propose only) |
| Rectangle | Cohors component or Azure service |
| Cylinder | Data store; green for ledger data and documents |

Users and signal senders reach Cohors only through the Application Gateway. The application runs in an internal Container Apps environment, and the agents in Microsoft Foundry only propose. Components, scheduled jobs, failure domains and the scaling path: [System overview](docs/architecture/system-overview.md).

### From MDR duty to architecture duty

The table pairs each MDR duty with a duty for the architecture. The third column shows what Cohors implements; the legal sources are in [Regulatory requirements](docs/regulatory-requirements.md).

| MDR duty | Architecture duty | In Cohors |
|---|---|---|
| Report a serious incident no later than 15 days after awareness; 10 days after a death or an unanticipated serious deterioration in health; 2 days for a serious public health threat (Art. 87(3)–(5)) | Record the awareness date at intake; compute due dates from versioned rules, outside the AI path | Yes, see [principle 3](#five-design-principles) |
| Report even when unsure; an incomplete initial report is allowed (Art. 87(6), (7)) | Alert RA well before the due date, whether or not the analysis is finished | Yes: Deadline Watch escalates every open deadline at 50, 75, 90 and 100 %, whatever the state of the case, to the owner of the current step and from 75 % to the PRRC ([`deadline_watch.py`](backend/app/jobs/deadline_watch.py) l. 24–42) |
| Report statistically significant increases in the frequency or severity of non-serious incidents or expected side effects (Art. 88) | Compute trends with the method and observation period from the PMS plan; agents explain, people decide | Yes, see [principle 4](#five-design-principles) |
| Update the PSUR at least once a year for class IIb and III devices; for class III and implantable devices it goes through EUDAMED to the notified body (Art. 86(1), (2)) | Freeze a data snapshot, compute figures with versioned queries and require two human sign-offs | Partly: the figures come from code that records its statistics version, the agent drafts only the benefit-risk conclusion, and the PRRC approves once, never as author or last editor; no frozen snapshot |
| Keep the technical documentation of implantable devices available for at least 15 years (Art. 10(8)) | Store originals and approved packages in write-once storage in two regions | Partly: one zone-redundant storage account; only gateway evidence and ledger digests are write-once, under a 365-day policy that is not locked; incoming originals are not. See [Before production](docs/architecture/security-and-compliance.md#before-production) |
| Name a person responsible for regulatory compliance (PRRC) who ensures that PMS and vigilance duties are met (Art. 15(3)(c), (d)) | Give that person oversight of the approval path and its records | Yes: only the PRRC approves a report, never as its author or last editor, and receives every escalation from 75 %; see [principle 5](#five-design-principles) |

Until the EUDAMED vigilance module is mandatory, a manufacturer incident report goes to the national competent authority: [Where reports go today](docs/post-market-surveillance.md#where-reports-go-today).

### Five design principles

Cohors follows the design rule "agents propose, people decide" and starts from the point that not everything should be an agent. Microsoft Agent Framework guidance puts it this way: "If you can write a function to handle the task, do that instead of using an AI agent." ([Agent Framework overview](https://learn.microsoft.com/en-us/agent-framework/overview/), retrieved 2026-11-24). In Cohors, the case workflow, deadline calculation, rule packs, statistics and dispatch are code. Intake is code as well; only the extraction of fields from a signal is an agent proposal, which reviewers can correct. Agents do the language work: extracting, assessing, screening literature and drafting. Task by task: [What is an agent and what is not](docs/architecture/agent-orchestration.md#what-is-an-agent-and-what-is-not); principle by principle, with what is not built: [Design principles](docs/architecture/system-overview.md#design-principles). The production target is a separate concept that is not implemented: [Production architecture](docs/production-architecture/README.md).

Each principle states the design rule first. *In Cohors* describes how the prototype implements it, *Differs* where the prototype departs from it and *Not built in the pilot* what is still missing.

1. **One write path.** Only a single case application programming interface (API) changes business state. Agents submit bounded drafts through it and nothing else. *In Cohors:* only the backend changes case state. A state change checks its human gate, sets the new state and writes the ledger event in one database session ([`workflow.py`](backend/app/services/workflow.py) l. 82–100). Agents may call only read-only functions from an allow-list ([`function_schemas.py`](backend/app/agents/function_schemas.py) l. 160–177), and the backend stores their output as a proposal. *Differs:* the case API is not the only way into this write path. The agent pipeline runs as background processing in the backend process, and so does the stale recovery, which marks stuck cases `AI_FAILED` ([`api.py`](backend/app/api.py) l. 191–199, 213–227). The scheduled jobs run the backend's code, on Azure as Container Apps jobs ([Scheduled jobs](docs/architecture/system-overview.md#scheduled-jobs)). All of them write to the database through the backend's service code, not through the case API: the jobs import field safety notices and literature case reports about the manufacturer's own devices as signals ([`fsn_service.py`](backend/app/connectors/fsn_service.py) l. 166–167; [`literature_service.py`](backend/app/connectors/literature_service.py) l. 372–373), record master data changes for a person to accept ([`eudamed.py`](backend/app/connectors/eudamed.py) l. 212–259) and write deadline alerts ([`deadline_watch.py`](backend/app/jobs/deadline_watch.py) l. 56–63). *Not built in the pilot:* a separate read gateway for the agents and an outbox for dispatch.
2. **Proof by default.** Ledger tables in the system of record (SoR) record every change, and their digests go to immutable storage. Originals, context snapshots and approved packages are hashed into a signed chain in write once, read many (WORM) storage. *In Cohors:* Azure SQL is the system of record. Every state change and decision is chained with SHA-256 and can be verified at any time ([`audit.py`](backend/app/audit.py) l. 76–123, 129–156). The chain is backed by SQL ledger tables whose digests Azure SQL uploads to a write-once container ([`sql-ledger-digest.bicep`](infra/modules/sql-ledger-digest.bicep) l. 16–22). The chain also records the SHA-256 hash of each original on arrival ([`pipeline.py`](backend/app/services/pipeline.py) l. 239–253) and of each report payload when it is drafted and when it is submitted ([`submissions.py`](backend/app/services/submissions.py) l. 133–136, 509–517). The gateway stores its submission evidence with a SHA-256 hash in a write-once container ([`service.py`](eudamed-gateway/app/service.py) l. 60–66). See [Ledger](docs/architecture/data-architecture.md#ledger). *Differs:* four working tables (agent assessments, trend signals, the IMDRF codes of a case and the links between cases and signals) are ordinary tables, protected only indirectly through audit events, so a direct change to them in the database goes unnoticed ([Limits](docs/architecture/data-architecture.md#limits)). *Not built in the pilot:* a signed chain, a hash of the context given to an agent, and write-once storage for originals and approved packages. The chain is hashed, not signed; the blinded verifier of principle 5 is a second medical assessment, not a signature. An agent run records the hash of its prompt and of its output and its knowledge-base queries with their hits, but not its complete input ([`pipeline.py`](backend/app/services/pipeline.py) l. 155–176). Cohors keeps its documents in one zone-redundant storage account; only ledger digests and gateway evidence are write-once, under a 365-day policy that is not locked ([`storage.bicep`](infra/modules/storage.bicep) l. 11–18, 30, 75–95). See [Before production](docs/architecture/security-and-compliance.md#before-production).
3. **Rules before models.** Versioned rule packs set a floor for reportability, report category and deadlines. An agent can only make that result stricter, and people make the final call. *In Cohors:* the versioned rule pack of the jurisdiction sets reportability, report category and reporting deadline. The medical agent, the risk agent and released learned rules only add candidates; the conservative resolution keeps the strictest category, can only add reportability and accepts only a shorter deadline ([`consensus.py`](backend/app/agents/consensus.py) l. 234–289; [`overlay.py`](backend/app/learning/overlay.py) l. 3–5). Deadlines count in calendar days from the awareness date, which is fixed at intake and recorded in the ledger ([`pipeline.py`](backend/app/services/pipeline.py) l. 218–222, 245–253; [`deadlines.py`](backend/app/services/deadlines.py) l. 1, 118–130). They do not wait for complete information (Art. 87(6), (7)): requests for information run in parallel, and a protective deadline covers doubt. See [Deadline clock](docs/architecture/agent-orchestration.md#deadline-clock). The automatic path never relaxes or cancels an open reporting deadline ([`pipeline.py`](backend/app/services/pipeline.py) l. 675–686); if a core agent fails, the fail-safe keeps a provisional deadline of 10 days or a stricter one (l. 714–738), and Deadline Watch escalates without a model ([`deadline_watch.py`](backend/app/jobs/deadline_watch.py) l. 23–33). RA decides on reportability with a justification ([`reviews.py`](backend/app/services/reviews.py) l. 341–342), and a person resolves any dissent of the blinded verifier on reportability, category or deadline ([`consensus.py`](backend/app/agents/consensus.py) l. 35–36). *Differs:* the rule pack classifies the facts that the medical agent extracts, so its floor is only as sound as that extraction, which the medical reviewer checks ([`mock.py`](backend/app/agents/mock.py) l. 550–565; with deployed models [`foundry.py`](backend/app/agents/foundry.py) l. 416–428). An SPHT that only an agent proposes does not set the category; a 2-day protective deadline holds until the medical review decides ([`consensus.py`](backend/app/agents/consensus.py) l. 236–239, 262–271). The first reporting deadline is set at the first assessment or by the fail-safe, counted from awareness, not at intake.
4. **Statistics are not left to a language model.** Versioned queries compute PSUR figures and trends with the method from your PMS plan. A language model only drafts text from approved numbers. *In Cohors:* a trend test takes its method, threshold, significance level and baseline from the indicator in the PMS plan ([`trend.py`](backend/app/services/trend.py) l. 18–23) and runs in deterministic code that records its statistics version ([`stats.py`](backend/app/stats.py) l. 1–13). A breach opens a trend case without a model ([`pipeline.py`](backend/app/services/pipeline.py) l. 1044–1077). PSUR figures come from code; the agent drafts only the benefit-risk conclusion ([`periodic.py`](backend/app/services/periodic.py) l. 97–120). Microsoft Fabric is an optional add-on: the core runs without it, and each figure states where it was computed ([`calc_source`](docs/glossary.md#calc_source)). See [Failure domains](docs/architecture/system-overview.md#failure-domains). *Differs:* no one approves the figures before the agent drafts from them: code computes them when the report is generated, and the PRRC approves figures and text together, once, never as author or last editor ([`submissions.py`](backend/app/services/submissions.py) l. 197–208). *Not built in the pilot:* a frozen data snapshot for the PSUR.
5. **Approval isn't a chat prompt.** Approval is a separate, authenticated command in the case API. Named Medical and RA reviewers give it on separate accounts, under PRRC oversight. *In Cohors:* every state change that needs a person is a human gate open only to named roles, checked in the backend against the roles of the signed-in user ([`workflow.py`](backend/app/services/workflow.py) l. 57–72, 88–92; [`auth.py`](backend/app/auth.py) l. 74–109). Only the PRRC approves a report, never as its author or last editor ([`submissions.py`](backend/app/services/submissions.py) l. 197–208), and receives every deadline escalation from 75 % ([`deadline_watch.py`](backend/app/jobs/deadline_watch.py) l. 24–33). A second medical agent assesses the case without seeing the first assessment; a person resolves dissent and approves. See [Isolation and the blinded verifier](docs/architecture/agent-orchestration.md#isolation-and-the-blinded-verifier). Cohors learns from reviewers' corrections only through controlled steps: QA approves precedents with four eyes, learned rules may only tighten, and a change goes live only after a passed eval gate. See [Learning loop](docs/architecture/data-architecture.md#learning-loop). *Differs:* the medical and the RA decision must come from different accounts only when the RA decision is "not reportable" or relaxes a deadline (steps 4 and 5 in [One case end to end](#one-case-end-to-end); [`reviews.py`](backend/app/services/reviews.py) l. 374–375, 396–398). For a reportable case without a relaxation, the code does not stop an account that holds both roles from taking both reviews.

### Implementation notes

Three practices from building Cohors are not design principles, but help when you adapt it:

- **Simulator-first gateway.** The authority interface exists first as a simulator with the same contract; `EUDAMED_MODE` switches the gateway between simulator, playground and production. See [Where reports go today](docs/post-market-surveillance.md#where-reports-go-today).
- **Activation only after proof.** A switch is turned on only after its precondition has been proven: the Fabric add-on is activated in three blocks, each after its own check. See [Analytics layer](docs/architecture/data-architecture.md#analytics-layer-fabric-and-onelake).
- **Policy-aware infrastructure as code.** Bicep declares what Azure Policy attaches, such as network security groups, instead of removing it on every deployment. See [Policy-attached NSGs](docs/architecture/security-and-compliance.md#policy-attached-nsgs).

## Quickstart (profile L)

Profile L runs on your machine with Docker and needs no Azure: SQL Server 2022, backend, gateway with simulator and frontend, with mock agents and demo sign-in. You need an x86-64 machine with Docker, Git and Python 3.10 or later.

The five commands, from `git clone` and creating `.env` to the injected demo signals, are in the [Quickstart of the Deployment guide](docs/implementation/deployment-guide.md#quickstart). Then open http://localhost:5173 and pick a demo user.

- **Secrets.** Compose stops unless `.env` sets `MSSQL_SA_PASSWORD`, `GATEWAY_API_KEY` and `GATEWAY_ACK_SECRET`; the Quickstart generates all three. The ports are bound to `127.0.0.1`.
- **EUDAMED mailbox page.** It calls the simulator's admin API, which has no authentication and is therefore off by default; the page then only shows a hint. For a demo, switch the API on as described in [EUDAMED mailbox page for demos](docs/implementation/deployment-guide.md#eudamed-mailbox-page-for-demos).
- **Mock agents.** The agents run as mocks, deterministic stand-ins for the models (`AGENT_PROVIDER` defaults to `mock` in [`docker-compose.yml`](docker-compose.yml)). Profile L shows the process, not the quality of a model.
- **Readiness.** The guide starts the stack with `--wait`, which returns only when all four services report healthy, so the injector does not meet a backend that is still starting. SQL Server uses the health check in [`docker-compose.yml`](docker-compose.yml); the backend, gateway and frontend use the `HEALTHCHECK` in their Dockerfiles.
- **More.** API documentation on port 8000 at `/api/docs`; gateway and simulator on port 8100. `docker compose down -v` removes the stack and its data volumes.

| Profile | What runs |
|---|---|
| L, local | Docker Compose with mock agents and demo sign-in; no Azure |
| C, Azure core | All components on Azure, agents in Microsoft Foundry. Run [`scripts/preflight.py`](scripts/preflight.py), then `azd up` |
| F, Fabric add-on | Profile C plus Microsoft Fabric: mirroring, semantic model, data agent. Optional; uses preview features |

Prerequisites and steps: [Deployment profiles](docs/architecture/system-overview.md#deployment-profiles) and the [Deployment guide](docs/implementation/deployment-guide.md).

## Next steps

The following steps are planned; none of them is built yet.

1. **Pilot target architecture.** The next planned step is the [pilot target architecture](docs/pilot-target-architecture.md), a concept for the pilot after all steps of the [pilot change plan](docs/pilot-change-plan-data-and-identity.md); it is not implemented, and the start date is *open*. Today the pilot computes the Art. 88 indicators three times and keeps them equal only with tests and a consistency check, reaches Fabric with workspace rights, checks no untrusted text for prompt attacks, runs hosted search tools whose calls don't appear in the ledger and gives agents only precomputed cuts, so links across lots, components and changes stay hidden. The target closes these gaps with one computation in Gold, item Read plus exactly one OneLake security role per identity, a Prompt Shields check by trust tier, a fixed structural check per case, typed Data MCP tools that the worker runs and a case-independent weekly search. What it changes in the demo scenarios: [Demo script](docs/demo-script.md#next-planned-step-pilot-target-architecture).
2. **Fabric as the data platform, with PLM and ERP in the case analysis.** Today Azure SQL holds the case record and the ledger, and Microsoft Fabric is an optional add-on that mirrors the database read-only (profile F). A complete switch to Fabric only, option 2 of [ADR-005](docs/decisions/ADR-005-fabric-onelake-extension.md#planned-fabric-only), is planned as future development and has not been implemented yet for reasons of time. Before the switch, three points are decided anew: where the system of record and its tamper evidence live, and how the ledger protection of [ADR-004](docs/decisions/ADR-004-ledger-architecture.md) carries over; where the deadline clock and the deadline watch of [ADR-007](docs/decisions/ADR-007-deadline-clock.md) run; and how deadlines and their alerts stay on time while the Fabric capacity is throttled. The Fabric integration is also to grow and bring satellite systems into the case analysis, product lifecycle management (PLM) first and enterprise resource planning (ERP) later, because they hold what changed in design, process and supply chain. Today Cohors detects clusters of signals from the same lot ([`tools.py`](backend/app/agents/tools.py) l. 228–239, 257, 266–267) and sees the deviation and change references in the lot release record ([`models.py`](backend/app/technical/models.py) l. 86–97), but not what changed and from which lot onwards. Change effectivity exists only in the PLM simulation with synthetic data ([`extensions/plm/`](extensions/plm/)), and ERP is only sketched. Every PLM or ERP record that enters a case decision needs a reproducible snapshot and a freshness contract. A PLM match remains a hint, not proof; assessment and decision stay with the medical reviewer, the RA reviewer and the PRRC.
3. **Microsoft Agent 365.** Cohors is to register and govern its agents in Microsoft Agent 365, Microsoft's control plane for AI agents. Foundry prompt agents, the type Cohors uses, support registry sync and activity data collection. Agent 365 adds an inventory of all agents with their owners, agent identities in Microsoft Entra Agent ID with access control through Microsoft Entra, and protection with Microsoft Defender and Microsoft Purview. Data residency needs a check first: Agent 365 keeps agent inventory, analytics and governance data in the geography of the Microsoft Entra tenant, not in the Azure region of the Foundry resource, and individual Foundry resources can be opted out of the data collection ([Agent 365 integration with Foundry](https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/agent-365-integration), [Agent 365 overview](https://learn.microsoft.com/en-us/microsoft-agent-365/overview), both retrieved 2026-11-24). Agent 365 governs the agents; it does not replace the human gates in the case API (principle 5).
4. **Agent quality, including a fine-tuning trial.** Agent quality is to improve further, and every change passes the existing evaluation gate; this includes a trial of fine-tuning. Reviewers' corrections already form a feedback dataset that is suitable for fine-tuning, but no training takes place ([`feedback.py`](backend/app/learning/feedback.py) l. 1–3). [ADR-010](docs/decisions/ADR-010-model-selection-and-eval-gate.md) has excluded fine-tuning so far, because a fine-tuned model needs its own validation and change control. In a trial, it would be a candidate like any other change: compared with production on the versioned gold set in a dry run behind the pipeline's isolation boundary, with four-eyes approval and optional shadow mode before release. The blinded verifier stays its own agent with its own model profile ([ADR-008](docs/decisions/ADR-008-blinded-verifier.md)).
5. **Open items before production.** In short, from [Before production](docs/architecture/security-and-compliance.md#before-production):
   - *Identity and secrets:* Entra sign-in with an audience check, roles per person, Entra tokens or mutual TLS instead of the shared secrets between backend and gateway, replay protection for acknowledgements and a plausibility check of their time, and your own TLS certificate.
   - *Network*, deferred for time reasons: private endpoints for Foundry, AI Search, the registry and monitoring, AI Search without keys, NSG IDs set and outbound traffic restricted, one managed identity per app.
   - *Records:* retention per record type that meets MDR Art. 10(8), which no template does; SQL auto-pause off; locked write-once policies; an export before a deployment is removed; a restore procedure and its rehearsal.
   - *Operations:* alerts for failed or missing deadline and connector jobs, with `ALERT_EMAIL` set; scheduled hash-chain verification; `SEED_ON_STARTUP` set to `false`; the simulator removed, and until then its admin API switched on only for demos.
   - *Data protection and supply chain:* an allowlist and malware scanning for uploads, delimited prompts and prompt-attack detection, redaction and ML-based PII detection, telemetry without personal data, pinned and scanned packages and images, a non-root frontend, a DPIA, validation within the QMS, and no real data on the local stack.

## Known limitations and disclaimer

> [!IMPORTANT]
> Cohors is a prototype. Cohors is not an official Microsoft product and is not supported by Microsoft. It is not a medical device and has not been validated under ISO 13485 or IEC 62304. This page is not legal advice. Cases, people, clinics, the manufacturer and its products in the examples are fictional. IMDRF codes and terms, references to the MDR and MDCG guidance (paraphrased) and the MHRA and ANSM excerpts in the connector test fixtures are real public content; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

- **Not validated for an intended use.** No installation, operational or performance qualification has been performed, and there is no validation plan or report for an intended use ([Known gaps](docs/regulatory-requirements.md#known-gaps)).
- **Agents propose; people decide.** Cohors runs its agents as prompt agents in Microsoft Foundry (ten definitions in [`foundry/agents`](foundry/agents)). An agent's output is a proposal for a qualified person to check, and it can be incomplete or wrong. How the agents are evaluated, and the limits of that evaluation: [Methodology](docs/evaluation/methodology.md), [Test results](docs/evaluation/test-results.md), [Limitations](docs/evaluation/limitations.md).
- **Example content.** Master data, knowledge and the gold set describe the fictional manufacturer, and the PMS plan indicators are illustrative; the PMS plan itself is the manufacturer's ([Known gaps](docs/regulatory-requirements.md#known-gaps)). A manufacturer replaces this content with its own and adapts the rule packs and prompts to its devices and markets ([Swap points](docs/adapting-cohors.md#swap-points)).
- **No real submissions.** Reports end in the simulator on every channel. An AS4 client exists ([`client.py`](eudamed-gateway/app/as4/client.py) l. 1), but no Domibus access point is deployed. There is no manual filing route outside Cohors: if the gateway fails, the report goes back to draft and the deadline keeps running ([Failure domains](docs/architecture/system-overview.md#failure-domains)). The payload follows the pilot schema `pms-pilot-v0`, modelled on MIR 7.3.1; real submissions need the official EUDAMED schemas and an access point that is not part of Cohors ([Production reporting channel](docs/adapting-cohors.md#production-reporting-channel)).
- **Deadlines in calendar days.** Cohors counts reporting periods in calendar days from awareness, in UTC, and does not shift a due date for weekends or public holidays ([How Cohors counts deadlines](docs/regulatory-requirements.md#how-cohors-counts-deadlines)).
- **Hardening before production.** Backend and EUDAMED gateway authenticate each other with two shared secrets, not with Entra ID or mutual TLS; acknowledgement callbacks have no replay protection, and the backend does not check whether the acknowledgement time is plausible; the simulator's admin API, off by default, needs no authentication when it is switched on for a demo; Foundry, AI Search, the container registry and Log Analytics keep public endpoints; and the immutability of the ledger digests lasts 365 days, while MDR Art. 10(8) requires the technical documentation, which includes the PMS documentation, to remain available for at least 10 years after the last device has been placed on the market, 15 years for implantable devices. See [Next steps](#next-steps) and [Before production](docs/architecture/security-and-compliance.md#before-production).

## Repository map

No folders are moved; `src`, `deployment` and `examples` are a logical grouping.

| Group | Path | What it contains |
|---|---|---|
| src | [`backend/`](backend/) | API, deterministic core, agent clients, connectors, jobs, learning loop, tests |
| src | [`frontend/`](frontend/) | React app for the six roles |
| src | [`eudamed-gateway/`](eudamed-gateway/) | Gateway and EUDAMED simulator |
| src | [`foundry/`](foundry/) | Agent definitions, prompts, evaluations, scripts |
| deployment | [`infra/`](infra/) | Bicep modules, app roles, deploy hooks |
| deployment | [`fabric/`](fabric/) | Fabric add-on: mirroring, SQL views, semantic model, ontology, data agent, setup script |
| deployment | [`azure.yaml`](azure.yaml), [`docker-compose.yml`](docker-compose.yml) | azd project and hooks (profile C); local stack (profile L) |
| deployment | `scripts/` | Preflight check before a deployment ([`preflight.py`](scripts/preflight.py)) |
| examples | [`samples/`](samples/) | Demo signals, documents and scenarios with fictional cases, seed and knowledge data, and the injector |
| examples | [`extensions/plm/`](extensions/plm/) | Planned PLM extension with synthetic data; not used by the running pilot |
| docs | [`docs/`](docs/) | English documentation, deep-dive documents and the German project description |
| docs | [`docs/production-architecture/`](docs/production-architecture/README.md) | Production architecture as a concept, not implemented: variant A (Azure SQL and Fabric) and variant B (Fabric only), comparison and recommendation, and the [change concept for data and identity](docs/production-architecture/data-and-identity-change-concept.md) (section 12) |
| docs | [`contracts/`](contracts/README.md) | Data contract, draft 1.0.1: entities, keys, relationships, metrics, trust tiers and agent roles, checked by a test; no effect at runtime |
| docs | [`docs/pilot-change-plan-data-and-identity.md`](docs/pilot-change-plan-data-and-identity.md) | Pilot change plan for the data and identity architecture: steps 1 to 8 (with steps 5a and 5b) with acceptance criteria and open items, not implemented |
| docs | [`docs/lessons-learned.md`](docs/lessons-learned.md) | Lessons learned from the review of the data and identity architecture: observation, consequence and measure per finding |
| docs | [`docs/pilot-target-architecture.md`](docs/pilot-target-architecture.md) | Pilot target architecture as a concept, the next planned step: the pilot after all steps of the change plan; not implemented |

Details: [Documentation](docs/README.md) and [Repository map](docs/architecture/system-overview.md#repository-map).

## Citation and licence

Cohors is released under the MIT licence; see [`LICENSE`](LICENSE). The licence covers the project's own code and documentation, not the IMDRF terminology or the other third-party content listed in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md). To cite Cohors, use [`CITATION.cff`](CITATION.cff). Report security issues as described in [`SECURITY.md`](SECURITY.md). Changes are listed in [`CHANGELOG.md`](CHANGELOG.md). Author: Michael Niehues.
