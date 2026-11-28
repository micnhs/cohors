# Agent 365 and agent identities

> Part of the [production architecture concept](README.md) (section 4.2). Status: concept, not implemented. As of 2026-11-27.

## What this page answers

- What role does Microsoft Agent 365 play, and what does it not decide?
- How does each agent get its own identity and permissions?
- Which nine agents exist, with which model profiles, tools and data?
- How are telemetry, prompt content, Defender and Purview handled?
- How do the agents access data, and where do the controls sit?

![Agent 365 – identity, governance and observability: the Cohors portal and the nine agents in the Foundry Agent Service, each with its own Agent ID from Microsoft Entra; the Data MCP, which the agents reach in stage 1 through the case worker and in stage 2 with their Agent ID (not released, O88); Agent 365 registry, observability and access policies; Conditional Access and ID Governance with sponsors; Defender, Sentinel and Purview; business units review and approve only in the portal](diagrams/07-agent-365.png)

*Diagram 07 – Agent 365 and agent identities, applies to variants A and B. Source: [07-agent-365.drawio](diagrams/07-agent-365.drawio), [SVG](diagrams/07-agent-365.svg).*

**Role of Agent 365.** Microsoft Agent 365 is the management layer for the Cohors agents: registry (inventory), access control via Microsoft Entra Agent ID, observability and connection to Defender and Purview. Agent 365 is generally available per user for the commercial segment, as a separate subscription on top of eligible Microsoft 365 subscriptions or included in Microsoft 365 E7 (GA since 2026-05-01 according to the Microsoft Security Blog; Learn gives no date). Licensing is per user, not per agent; licence requirements and licence costs are not part of this concept [open]. Agent 365 decides nothing in case processing: agents prepare, justify and cite sources; they approve nothing, report nothing and do not write to EUDAMED ([ADR-003](../decisions/ADR-003-human-in-the-loop.md)).

**Own identity for each agent.**

- Each agent is created in the current Foundry agent model and thus receives its own agent identity blueprint and its own Entra Agent ID from creation onwards. Agents in the older model share the identity of the project; they are not permitted in production.
- Permissions are not transferred automatically to the new identity on publishing. The roles for each Agent ID are assigned as code and checked in the review.
- The Agent ID identifies the agent to the resources it calls itself (in stage 2, the Data MCP; agents get no rights on AI Search indexes) and makes its activity individually visible in the registry, logs and Defender.
- Each agent has a sponsor, who is responsible for the business side, and a technical owner. Access packages and sponsor tasks in lifecycle workflows run via Microsoft Entra ID Governance; the lifecycle policies for Agent IDs are Preview and are not used.
- Conditional Access also applies to agents, initially without risk-based conditions, because agent risk is Preview. The prerequisite is Microsoft 365 E7, or Agent 365 with Entra ID P1 or Microsoft 365 E3.
- Not in the production path: the detection of over-privileged agent identities and the inactivity policy (both Preview), and ID Protection for agents (detections currently offline). The substitute is a quarterly permission review per agent in the change process [assumption]. The licensing overview of Entra ID Governance does not list access reviews as an agent feature ([section 9](ga-preview-status.md)); whether they can be mapped through the access packages is [open].
- Agents receive no permissions on the SoR, OneLake, AI Search or the reporting route. They use only the function tools of the case worker, among them `search_knowledge_base` and `find_similar_signals`, which the worker runs with "Search Index Data Reader", and, on the investigation track, the Data MCP tools released for their app role ([section 12.7](data-and-identity-change-concept.md)). Only the indexing pipeline approved by QA writes to the indexes, under a write identity of its own with "Search Index Data Contributor", separate from the app identity [assumption]; in the pilot, the app identity of the backend holds this role [pilot state].

**Agents.** The nine agents correspond to the pilot state. For production, the model profile approved by the eval gate applies.

| Agent | Task | Model profile in the pilot | Tools and data (read-only) | Result to |
|---|---|---|---|---|
| `signal_intake` | Extract fields from the raw signal, duplicate hint | gpt-6.1-terra · low | Master data | Case worker (create case or duplicate) |
| `medical_assessment` (medical stage 1) | Outcomes, severity, causality, IMDRF codes, missing information | gpt-6.2-astra · high | extract from risk management precomputed by the worker, product knowledge | Medical stage 2 and verifier |
| `medical_reconciliation` (medical stage 2) | Reconciliation with at most three QA-approved precedents | gpt-6.2-astra · high | Precedents, QA-approved only | final medical assessment |
| `medical_verifier` | blinded second assessment ([ADR-008](../decisions/ADR-008-blinded-verifier.md)) | gpt-6.1-sol · high | Product knowledge, regulatory corpus, risk management and master data; no similar signals, no OneLake context | Consensus check; in case of dissent, a person decides |
| `correlation` | Patterns across lot, component, time series and technology | gpt-6.1-sol · medium | historical signals, statistics snapshot, context snapshot from Gold (lots, changes, sales); investigation track: all four Data MCP tools (`Data.Correlation`) | `risk_criticality` |
| `risk_criticality` | Reporting category with rationale; can only make the deterministic result stricter | gpt-6.1-sol · high | Regulatory corpus, result of the rule packs, time series, context snapshot from Gold; investigation track: `describe_model`, `query_metric`, `follow_relationships` (`Data.Risk`) | medical review, RA |
| `regulatory_reporting` | Free-text sections for MIR, FSCA, trend and final reports | gpt-6.1-terra · medium | Regulatory corpus, case file | Approval by the PRRC |
| `regulatory_reporting_psur` | Free-text sections of the PSUR | gpt-6.1-sol · high | Regulatory corpus, metric tables from Gold as a snapshot; investigation track: `describe_model`, `query_metric` (`Data.Metrics`) | Approval by the PRRC, notified body |
| `literature_screening` | Classify literature hits | gpt-6.1-terra · low in the code, medium in the pilot deployment | Literature hits, retrieved by the worker and marked as untrusted | new signal or manual screening |

Source of the profiles: `backend/app/agents/profiles.py` and `infra/main.bicep` in the integration state of the pilot (read on 2026-11-25), and the agent overview of the pilot. In production, deadline watch is not an agent but a deterministic job.

**Requirement:** All nine agents run via the Foundry Agent Service so that each has its own Agent ID and appears in the registry, tracing and Defender. They have one call path, the Responses API with `agent_reference`, a strict JSON schema per agent and a fixed agent version that CI creates per release ([section 12.10](data-and-identity-change-concept.md)). Exception ([ADR-010](../decisions/ADR-010-model-selection-and-eval-gate.md)): `medical_assessment` and `medical_reconciliation` run on gpt-6.2-astra through Chat Completions without tools until a model for these stages passes the evaluation gate on the Responses API (O121); these calls run under the identity of the worker, carry no Agent ID and are covered only by the guardrail of the model deployment. Before go-live, the eval gate ([ADR-010](../decisions/ADR-010-model-selection-and-eval-gate.md)) checks for each model profile that the model is available in the Agent Service with the required reasoning effort [open].

**Collaboration with RA and PRRC.**

- Microsoft Teams is used only for notifications: deadline alarms, new tasks and escalations with a deep link into the portal. Teams contains no approvals, no assessments and no case data apart from the case number and the deadline.
- Approvals take place only in the portal. For each agent result, RA and PRRC see the sources, the confidence and the missing information, make corrections with a justification and approve under the four-eyes principle, with step-up via phishing-resistant MFA (Conditional Access, authentication strength) [assumption].
- Every rejection or correction is stored with its reason. The rejection rate per agent is a quality metric ([section 4.3](monitoring.md)) and feeds into the eval gate (ADR-010).

**Observability and content capture.**

- Telemetry runs through the Microsoft OpenTelemetry Distro, which exports to Agent 365, Foundry, Azure Monitor or an OTLP destination. The former Agent 365 Observability SDK is deprecated in favour of the Distro. There is no explicit GA statement for the Distro; the fallback is the Azure Monitor OpenTelemetry Distro [open].
- Foundry tracing to Application Insights is GA and follows the OpenTelemetry conventions for generative AI. The spans carry the signal ID, case ID and Agent ID ([section 4.3](monitoring.md)). The Chat Completions calls of the medical stages are traced by the worker and carry no Agent ID ([section 12.10](data-and-identity-change-concept.md)).
- Agent 365 stores prompts and responses in the tenant's default geography. The service complies with the EU Data Boundary but does not support Advanced Data Residency, retains data for 30 days and is not yet a Core Online Service under the Product Terms. The setting `a365LoggingEnabled` per Foundry resource controls the transmission; it is on by default as soon as Agent 365 is active and can be enforced via Azure Policy.
- Decision for production [assumption, data protection impact assessment open]: registry, identity and metadata in Agent 365 stay on. Prompts and responses initially do not go to Agent 365 (`a365LoggingEnabled=false`, enforced via Azure Policy), but only pseudonymised to Application Insights in the EU workspace, with its own retention. The setting currently uses a Preview API version and is checked after every release. For hosted agents, according to Learn, an explicit configuration of the Agent 365 SDK overrides the switch-off at Foundry resource level; Cohors does not configure the SDK, and the review of the agent definitions checks this [assumption].

**Defender and Purview.**

- Defender for Cloud, threat protection for AI services (GA): evaluates text tokens, works together with Prompt Shields and reports to Defender XDR and Sentinel.
- AI security posture management (Defender CSPM): for Foundry agents, an Agent 365 licence has been required since 2026-07-01; the part for agents is Preview.
- Defender for AI agents (Preview) covers only published Foundry agents. It complements the GA measures but is not part of the production path.
- Purview: audit and classification of sensitive data are automatically active for Agent 365. DLP for Foundry blocks prompts only on the basis of sensitive information types. New content from Agent 365 does not inherit sensitivity labels from the source.

**Data access of the agents.** Agents never access databases directly. Data access runs on two tracks with one data contract ([section 12.2](data-and-identity-change-concept.md)):

- **Decision track.** The case worker provides read-only function tools (master data, time series, context snapshot from Gold) and executes them itself, with its own managed identity and only within the scope of the current case. It reads Gold through the SQL analytics endpoint in user identity mode and stores a snapshot with hash and data state ([section 4.1](onelake-integration.md)).
- **Investigation track.** `correlation`, `risk_criticality` and `regulatory_reporting_psur` may also ask their own questions through the internal Data MCP: four typed read tools, no SQL text, records only in the case scope and a budget per agent step ([section 12.3](data-and-identity-change-concept.md)). The Data MCP runs on Azure Container Apps with internal ingress in its own subnet and reads only Gold; `allowed_tools` limits the tools per agent.
- **Stage 1 (from go-live).** The agents reach the Data MCP only through the case worker. The agent calls a function tool; the worker calls the Data MCP with its managed identity and passes agent and case as checked parameters. The attribution of a read to an agent is then only a statement of the worker, because only the managed identity of the worker calls the Data MCP ([section 12.7](data-and-identity-change-concept.md)).
- **Stage 2 (target path, not released).** Foundry Agent Service calls the Data MCP directly with the Agent ID of the agent. The Data MCP checks issuer, audience, Agent ID and app role (`Data.Correlation`, `Data.Risk`, `Data.Metrics`), takes the case scope from a case ticket that the worker issues for each agent step [assumption] and reads Gold with one managed identity per agent role under OneLake security. Every read can then be attributed to an Agent ID through its token. Prerequisites are O33 (met for REST API v1), the network connection (O83), an acceptance test, a demonstrated benefit (O82) and the decision O88.
- Whether agents use MCP servers directly or only through the case worker — this also covers live access to satellite systems and write access — is decided after the change concept is completed and on its basis (O88). Even when O33, O83, the acceptance test and O82 are met, stage 2 starts only with that decision.
- **Where the controls sit.** In both stages, the Data MCP enforces the policy per app role, the case scope and the budget, writes the audit per query with query ID and SHA-256, stores the result (O87), checks T1 and T2 fields and holds the emergency stop. On adoption, the case worker verifies hash and data state and stores the snapshot (D3); results enter the case file only this way. The emergency stop acts first in the Data MCP, which rejects blocked Agent IDs immediately; after that, the app role assignment and the connection are removed ([section 12.7](data-and-identity-change-concept.md)).
- **Not used.** Cohors does not use direct access from Foundry to Fabric, neither the Fabric IQ tool (Preview) nor the earlier Fabric data agent tool, which according to Learn has not been supported since 2026-11-06. According to Learn, data may be processed outside the compliance boundary, access works only on behalf of a person, and private networking is only partly supported ([section 12.9](data-and-identity-change-concept.md), [section 9](ga-preview-status.md)).

## Related

- [Shared building blocks of both variants](shared-building-blocks.md)
- [Change concept: data and identity architecture](data-and-identity-change-concept.md)
- [Monitoring](monitoring.md)
- [Security against prompt injection and other LLM risks](llm-security.md)
- [GA and preview status](ga-preview-status.md)
- [AI agents: tasks, methods and data basis](../ai-agents-tasks-methods-data-basis.md)
- [Foundry](../../foundry/README.md)
