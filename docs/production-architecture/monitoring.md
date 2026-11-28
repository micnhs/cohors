# Monitoring

> Part of the [production architecture concept](README.md) (section 4.3). Status: concept, not implemented. As of 2026-11-27.

## What this page answers

- Which layers does monitoring cover, and how is a signal correlated with its acknowledgement?
- Why do deadline alarms not depend on log alerts, and what is the second channel?
- Which severity levels, business SLOs and dashboards apply?
- Which functions are kept out of the critical path?

![Monitoring – end to end from the signal to the EUDAMED acknowledgement: sources (application, agents, system of record, probe, Fabric, security, costs) feed Application Insights, an Eventhouse, Microsoft Sentinel and Cost Management; Azure Monitor alerts and dashboards route alerts to the on-call team, RA/PRRC, SOC and FinOps; a correlation chain runs from the signal ID to the acknowledgements](diagrams/08-monitoring.png)

*Diagram 08 – Monitoring, applies to variants A and B. Source: [08-monitoring.drawio](diagrams/08-monitoring.drawio), [SVG](diagrams/08-monitoring.svg).*

Monitoring accompanies every signal from intake to the acknowledgement from EUDAMED or the NCA. It covers six layers: technology, agents and models, data, business, security and costs. Evaluation and alerting run around the clock without quiet periods, because the deadlines run in calendar days ([section 2.2](requirements-and-assumptions.md)). Logs are not records under the MDR: case file, deadlines, approvals and report evidence reside in the SoR and in WORM storage. Monitoring holds only identifiers, counters and measured values.

**Correlation from the signal to the acknowledgement.**

- The chain signal ID → case ID → trace ID → submission ID → AS4 MessageId and ConversationId → technical and business acknowledgements is stored in the SoR, not only in logs. Every acknowledgement can thus be traced back to the signal even after log retention has expired.
- The trace ID follows W3C Trace Context (`traceparent`) end to end: portal → Service Bus (as a message property) → case worker → API Management → Agent Service. API Management writes to Application Insights using the W3C correlation protocol.
- The LLM log of API Management (table `ApiManagementGatewayLlmLog`: prompt, completion and total tokens, model) can be joined with the gateway log (`ApiManagementGatewayLogs`) via the `CorrelationId`. The worker sets the agent name and case ID as headers that the gateway log records [assumption]; this yields tokens per agent and per case.
- The spans of the Agent Service carry the signal ID, case ID and Agent ID ([section 4.2](identity-and-agent-365.md)). The Chat Completions calls of the medical stages carry no Agent ID; the worker traces them itself on the client side with OpenTelemetry ([section 12.10](data-and-identity-change-concept.md)). The Data MCP records the case ID and trace ID with every query, and results adopted by the worker keep their query ID in the snapshot ([section 12.3](data-and-identity-change-concept.md)).

**Layers.**

| Layer | Metrics | Collection | Alert to |
|---|---|---|---|
| Technology | Availability, latency, error rate and utilisation per service; length of the Service Bus queues and dead-letter messages; replicas of the worker | Application Insights via OpenTelemetry; platform metrics; standard availability tests for public endpoints; probe in the VNet | On-call team |
| Agents and models | Duration, errors and tool rounds per agent step; tokens per agent and case; throttling (HTTP 429) and timeouts; rate of AI_FAILED and schema violations; dissent rate of the verifier; rejection and correction rate by RA/PRRC per agent; queries of the Data MCP per agent step, rejections because of budget or case scope, emergency stops | Foundry tracing to Application Insights (GA, OpenTelemetry conventions for generative AI); LLM log of API Management; audit of the Data MCP per query (storage open, O87); continuous evaluation in Foundry on a sample of the runs (GA only for rubric evaluators); quality metrics from the SoR; Agent 365 for inventory, identity and activity | On-call team; quality deviations to QA and model owners |
| Data | Freshness per data product against the contract; delay and errors of mirroring; utilisation, overload and throttling of the Fabric capacities; data-state stamp and materialization runs per Gold data product | Freshness check on every use and by a check job every 15 minutes [assumption]; capacity events into an Eventhouse in the "Operations" workspace on the analytics capacity; Capacity Metrics app (standard report GA, compute history 14 days); Chargeback app (updated daily) | Data owners; on-call team |
| Business | deadline thresholds reached; age of the oldest open case in the four-eyes queue; open AS4 and business acknowledgements; ERROR acknowledgements; AI_FAILED cases in manual assessment; cases whose rate criterion is not evaluated (O106) | OpenTelemetry metrics and events of the application; the values come from the SoR | RA/PRRC and vigilance; on-call team |
| Security | Hits from Prompt Shields at the worker and the Data MCP; WAF events; alerts from Defender for Cloud and Defender XDR; sign-ins of people and agents; PIM activations; changes to policies in API Management and Azure Policy | Microsoft Sentinel via data connectors | SOC |
| Costs | Consumption against budget, cost anomalies, tokens per agent, Fabric consumption per workspace | Cost Management, Chargeback app, LLM log | FinOps |

**Availability and probe.**

- Standard availability tests of Application Insights check the public endpoints (portal and intake API). At the default frequency of 5 minutes from 5 locations, an endpoint is checked about every minute. URL ping tests are deprecated (ending on 2028-09-30) and are not used.
- These tests do not reach internal endpoints. For these, Learn recommends custom code that periodically sends requests, emits an internal health signal and alerts on it. The **capacity and SoR probe**, a Container App in the VNet, performs this task. Every minute, it writes and reads its own probe table in the SoR (outside the ledger tables and the hash chain), queries a Gold view via the SQL analytics endpoint and reports latency and result to Application Insights. In variant B, it thereby also measures the SoR capacity ([section 7.3](variant-b-fabric-only.md)).
- Fabric sends capacity events (GA) about every 30 seconds, without a delivery guarantee; `Capacity.State` reports, among other things, an overload. A paused capacity sends no summary. No alert therefore relies on these events alone: the check job reads the latest capacity state from the Eventhouse and reports it to Application Insights, and the probe measures independently from outside.
- Eventstream and Eventhouse reside in a separate "Operations" workspace, which contains only operational data and no health data. It has neither Workspace Private Link nor Outbound Access Protection: according to Learn, under Workspace Private Link, Eventstream supports neither an Eventhouse with direct ingestion nor Activator as a destination (as of 2026-11-24), and the "Real-Time Events" connector under Outbound Access Protection is Preview. Access only with Entra ID and Conditional Access.

**Deadline alarms run directly.** Log alerts depend on the ingestion time: for resource logs, Learn usually gives 3 to 10 minutes until they can be queried, and for activity logs 3 to 20 minutes; Azure SQL Database delivers resource logs every five minutes. A deadline alarm, however, must arrive no later than one minute after the threshold is reached ([section 2.4](requirements-and-assumptions.md)). Deadline watch therefore sends the notifications itself: in the portal, in Teams and by e-mail; from 75 %, it additionally notifies the PRRC [pilot state [ADR-007](../decisions/ADR-007-deadline-clock.md)]. Azure Monitor is the second, independent channel:

- Deadline watch additionally reports every threshold reached as an event to Application Insights; a log alert notifies RA/PRRC via the action group, with the ingestion delay.
- Deadline watch and the probe send a heartbeat every minute. If it fails to arrive, a log alert evaluated every minute alerts the on-call team and RA/PRRC so that open deadlines are monitored manually until recovery.
- To guard against the outage of a region, deadline watch runs in both regions (sections [6.5](variant-a-azure-sql.md), [7.3](variant-b-fabric-only.md) and [7.5](variant-b-fabric-only.md)).

**Alerting.** Action groups (GA†) are created regionally, one per region: processing stays in the selected geography and is zone-redundant. Global action groups exist only for Service Health alerts, which require them. Severity levels [assumption]:

| Severity | Examples | Response |
|---|---|---|
| Sev 0 | Deadline at risk; failure of deadline watch, the reporting route or the SoR | immediately the on-call team and RA/PRRC, around the clock |
| Sev 1 | Failure of a building block in the case path, throttling of a Fabric capacity, ERROR acknowledgement | immediately the on-call team; RA/PRRC for acknowledgement errors |
| Sev 2 | SLO violation unrelated to a deadline, freshness violation, quality deviation of an agent | Ticket to the responsible team on the next working day |
| Sev 3 | Notices, cost anomalies | Ticket, monthly review |

**Logs and data protection.**

- One Log Analytics workspace per region in the EU; Application Insights is workspace-based. Sentinel uses the workspace of the primary region; Sentinel keeps customer data in the EU Data Boundary only if its workspace is in the EU.
- Diagnostic logs with high volume and infrequent queries go to Basic Logs ([table T7](sizing-and-costs.md)). Tables on which alerts run remain Analytics Logs.
- For model calls, API Management logs only tokens and model. The optional logging of prompts and responses (up to 32 KB per entry, larger messages in parts) stays off, as do request and response bodies in the gateway log.
- Content of prompts and responses appears only in the traces of Application Insights, already pseudonymised ([section 4.4](llm-security.md)) and with its own short retention [assumption]; not in Agent 365 ([section 4.2](identity-and-agent-365.md)).
- The Microsoft Sentinel data lake (GA) does not support customer-managed keys; no case content goes there.

**Dashboards.**

- Workbooks for operations and business units; Azure Managed Grafana Standard (GA†, zone-redundant) for the SLO overview. The Essential tier will be retired on 2027-03-31 and is not used.
- SLOs are implemented as KQL queries with alerts. The SLI feature of Azure Monitor is GA but requires Service Groups, whose monitoring features are Preview.
- Health models (GA†) show the overall health and reside outside the monitored region. Cohors does not use external health reports via the Health Report Ingestion API; the Azure CLI command group for health models is Preview.
- A Real-Time Dashboard in Fabric shows capacity and freshness.

**Business SLOs [assumption].** The values are proposals; the business unit and QA set them.

| SLO | Target | Alert |
|---|---|---|
| Deadlines | Deadline alarm at most 1 min after the threshold is reached; no report after the operational deadline | every violation immediately |
| Four-eyes queue | oldest open case at most 4 h, for 2-day deadlines at most 1 h | when exceeded |
| Signal to case ready | p95 ≤ 15 min | p95 above 15 min over one hour |
| EUDAMED acknowledgements | AS4 receipt at most 15 min after sending; threshold for the business acknowledgement [open], because EUDAMED publishes no commitment | missing receipt: status UNKNOWN and reconciliation via GET ([section 4.5](eudamed-integration.md)); every ERROR acknowledgement immediately, an open ERROR acknowledgement again after 1 h |
| Data as-of time | according to the freshness contract per data product | every violation |
| Agent quality | Evaluation scores at least at the threshold of the eval gate; rejection rate per agent not above the value at acceptance | Deviation over seven days [assumption] |
| System of record | Latency of the probe p99 ≤ 2 s | two consecutive failures |
| Fabric capacity | Utilisation below 80 % | every throttling event immediately |

**Not in the critical path.**

| Function | Reason |
|---|---|
| Workspace monitoring in Fabric | Preview; not with Workspace Private Link; not available in Germany West Central |
| E-mail notifications on capacity thresholds and throttling | GA†, but without timestamps and with a quiet period of 3 hours after each notification; supplementary only |
| E-mail notifications on capacity overage | Preview |
| Activator as an alerting route | up to 10 minutes latency, no alerts from the SQL analytics endpoint; at most supplementary for data teams |
| Evaluation alerts, scheduled red teaming and evaluation of provided conversations in Foundry | Preview |
| Azure CLI command group `az monitor health-models`, among others for external health reports | Preview |

**Response.**

- On-call team around the clock for operations and platform, with runbooks ([section 4.6](operations-and-validation.md)).
- RA/PRRC and vigilance for deadline alarms and acknowledgement errors, with a fallback route to the NCA ([section 4.5](eudamed-integration.md)).
- SOC with Sentinel: incidents and automation via playbooks (SOAR); significant security incidents go into the NIS2 reporting process ([section 4.6](operations-and-validation.md)).
- FinOps: monthly review of budget, tokens per agent and capacity utilisation.

## Related

- [Shared building blocks of both variants](shared-building-blocks.md)
- [Integration via OneLake](onelake-integration.md)
- [Agent 365 and agent identities](identity-and-agent-365.md)
- [EUDAMED integration](eudamed-integration.md)
- [Operations, environments and validation](operations-and-validation.md)
- [Architecture concept of the pilot](../architecture-concept-pms-pilot.md)
