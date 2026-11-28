# Shared building blocks of both variants

> Part of the [production architecture concept](README.md) (section 4). Status: concept, not implemented. As of 2026-11-27.

## What this page answers

- Which building blocks and services are the same in variants A and B?
- Which task does each shared building block perform?
- How are keys, certificates and secrets managed, and why is there no separate HSM?

The building blocks in this section are the same in variants A and B. The variants differ only in the data layer: system of record, integrity anchor, connection of the SoR to OneLake, disaster recovery and network of the data layer (sections [6](variant-a-azure-sql.md) and [7](variant-b-fabric-only.md)). A later migration from A to B therefore affects only this layer ([section 8.3](comparison-and-recommendation.md)).

| Building block | Service and design | Task |
|---|---|---|
| Access | Azure Application Gateway WAF v2, zone-redundant | Entry point for portal and API from the internet and the corporate network; WAF rules, TLS, mTLS for API partners [assumption] |
| Portal and intake API | Azure Container Apps in an environment with workload profiles (Dedicated), internal ingress, zone-redundant | Case processing, assessment and four-eyes approval; intake from reporters with a server-side receipt time in UTC |
| Case worker | Container Apps, event-driven scaling based on the length of the Service Bus queue; Microsoft Agent Framework 1.x | Deterministic orchestration ([ADR-002](../decisions/ADR-002-orchestration.md)): calls the agents, checks every output against a JSON schema, runs the tools and stores every result in the SoR with Agent ID, model and prompt version and trace ID; computes the case rate context at assessment time with `stats.py`, with signals from the SoR and exposure from Gold (DI13, [section 4.1](onelake-integration.md)) |
| Data MCP | Container Apps in its own environment with internal ingress only, in its own subnet; four typed read tools on Gold, no SQL text | Investigation track of the correlation, risk and PSUR agents: answers their questions within case scope and budget and audits every query with query ID and SHA-256 hash. Stage 1 through the case worker from go-live; stage 2 with the Agent ID of each agent is the target path, not released (O88) ([section 12.3](data-and-identity-change-concept.md)) |
| Deadline watch | Container Apps job and scheduled messages in Service Bus | Alarms at 50, 75, 90 and 100 % of every deadline; backstop query every 5 minutes (sections [6.5](variant-a-azure-sql.md) and [7.3](variant-b-fabric-only.md)) |
| Submission Port with EUDAMED gateway | Container Apps; AS4 access point (hosting location [open]) | Reports to the NCA, EUDAMED and the notified body via an outbox, with acknowledgement checks and an evidence store ([section 4.5](eudamed-integration.md)) |
| Messaging | Azure Service Bus Premium, zone-redundant, geo-replication to the secondary region | Case work items, scheduled deadline messages, delivery from the outbox with sessions per dossier and duplicate detection |
| AI gateway | Azure API Management Premium v2 with VNet injection and availability zones | Calls from the worker to the agents, and from the worker and the Data MCP to Prompt Shields: token limits per agent (`llm-token-limit`), load balancing, token logging; `llm-content-safety` only as an additional layer after a load test ([section 4.4](llm-security.md)) |
| Agents | Microsoft Foundry Agent Service, Standard Agent Setup with its own VNet (BYO VNet) | Nine agents, each with its own Entra Agent ID and only read-only tools ([section 4.2](identity-and-agent-365.md)); the calls of `medical_assessment` and `medical_reconciliation` run through Chat Completions without tools and carry no Agent ID until a model for these stages passes the evaluation gate on the Responses API (exception under [ADR-010](../decisions/ADR-010-model-selection-and-eval-gate.md)) |
| Models | Foundry Models, deployment type Data Zone Standard (EU) | Model profile per agent according to [ADR-010](../decisions/ADR-010-model-selection-and-eval-gate.md); changes only via the eval gate |
| Content safety | Azure AI Content Safety | Prompt Shields: full check of all untrusted texts by the case worker; the Data MCP itself checks the free text it returns; guardrails of the model deployments with Prompt Shields and Protected Material ([section 4.4](llm-security.md)) |
| Knowledge and agent state | Azure AI Search (S1, three replicas), Azure Cosmos DB for NoSQL, Azure Storage | Curated, versioned indexes, read by the case worker with "Search Index Data Reader" and written only by the indexing pipeline approved by QA, under a write identity of its own [assumption]; threads and files of the Agent Service in the operator's own tenant |
| Attachments and evidence | Azure Blob Storage: attachments of open cases in a working account (Hot, ZRS), after case closure in an archive account (Cold, RA-GZRS), because lifecycle rules change only the access tier, not the redundancy; evidence in containers with a locked immutability policy (WORM, RA-GZRS) | Reports, acknowledgements, hashes, signed chain heads and the public signing keys; in A also the ledger digests, in B the receipts from Azure Confidential Ledger |
| Keys and certificates | Azure Key Vault Premium with HSM-protected keys (FIPS 140-3 Level 3 for new keys); separate vaults per security domain and region; no separate HSM (paragraph "Key management" below) | CMK, secrets, certificate and key of the access point, EUDAMED security key, signing keys of the chain heads; rotation with expiry alerts |
| Container images | Azure Container Registry Premium, only via Private Endpoint, geo-replica in the secondary region; images signed with Notary Project (Notation), signature verified in the pipeline before every deployment, deployment by digest instead of tag; vulnerability scanning via Defender for Cloud | Images for portal, worker, jobs and gateway. Docker Content Trust is not used: Microsoft will remove it from Azure Container Registry on 2028-03-31 |
| Integration and analysis | Microsoft Fabric with its own analytics capacity F64 and OneLake | PLM, ERP and satellites, materialized Gold with one metrics engine, trend and PSUR, serving ([section 4.1](onelake-integration.md)) |
| Identity and agent management | Microsoft Entra ID, Entra Agent ID, Agent 365, Privileged Identity Management | [Section 4.2](identity-and-agent-365.md) |
| Monitoring and security | Azure Monitor (Application Insights, Log Analytics), Azure Managed Grafana Standard, Defender for Cloud, Microsoft Sentinel, Microsoft Purview | Sections [4.3](monitoring.md) and [4.4](llm-security.md) |
| Network | Hub-and-spoke per region: Azure Firewall Premium, ExpressRoute and VPN gateways (VPN as backup path), DNS Private Resolver, Azure Bastion, DDoS Network Protection; Private Endpoints for all data and AI services, except Azure Confidential Ledger in variant B, which offers no Private Link ([section 7.4](variant-b-fabric-only.md)) | Private application traffic, controlled egress via the firewall; differences of the data layer in sections [6.4](variant-a-azure-sql.md) and [7.4](variant-b-fabric-only.md) |

**Key management.** Keys, certificates and secrets are held exclusively in Azure Key Vault Premium; there is no separate HSM (project decision of 2026-11-25).

- **Split [assumption].** Three vaults per region: "Platform" for CMK and secrets, "Signing" for the signing keys of the chain heads (sections [6.3](variant-a-azure-sql.md) and [7.3](variant-b-fabric-only.md)), "EUDAMED" for the certificate and key of the access point and the EUDAMED security key ([section 4.5](eudamed-integration.md)). Learn recommends a separate vault per security or availability domain. Each vault has a Private Endpoint, Azure RBAC, soft delete and purge protection; Learn explicitly recommends both for production environments. Only a few identities receive rights for backup and restore, via PIM.
- **Network access [assumption].** Public access is disabled for all vaults. Services from Key Vault's list of trusted services, such as Azure SQL Database, Azure Storage and Azure AI Search, retrieve their CMK from the "Platform" vault via the corresponding exception; according to Learn, the exception also applies when public access is disabled. No vault is in a Network Security Perimeter, because according to Learn the perimeter overrides the exception. Fabric is missing from the list; its access to the CMK must be tested before the migration [open] ([section 7.6](variant-b-fabric-only.md)).
- **Protection.** The keys are HSM-protected and non-exportable. According to Learn, new keys and versions are created on HSM Platform 2 (FIPS 140-3 Level 3); a daily job checks the `hsmPlatform` attribute [assumption]. The only exception is connection option (b) of the access point ([section 4.5](eudamed-integration.md)).
- **Rationale.**
  - One service with a single process for operations, permissions and rotation.
  - According to Learn, Key Vault Premium is the recommended minimum tier for customer-managed keys.
  - Zone-redundant without configuration where the region has availability zones; replication to the paired region if it is in the same geography. According to Learn, neither costs extra.
  - No hourly costs for an HSM pool; billing is per actively used key ([section 5.7](sizing-and-costs.md), [table T6](sizing-and-costs.md)).
  - Throughput: according to Learn, Key Vault allows 2,000 operations per 10 seconds, per vault and region, for HSM-protected EC keys; the limits are weighted, and their sum is enforced. Demand in the peak hour from year 6: 815 cases × at most 50 signatures per case [assumption] ≈ 113 signatures per 10 seconds. The separate "Signing" vault keeps the CMK traffic away from this limit.
- **Accepted drawback.** According to Learn, vaults are multi-tenant. For key sovereignty, Learn recommends Azure Key Vault Managed HSM, a single-tenant HSM. If customers, a notified body or an authority demand this later, the switch is a change with its own assessment.
- **Backup.** According to Learn, a backup can only be restored in the same subscription and Azure geography. This is how CMK, certificates and secrets reach the vaults of the secondary region. If the secondary region is in a different geography, this is not possible; key access and disaster recovery must then be clarified together with the choice of region (A3) [open]. Signing keys are not backed up; each region generates its own ([section 6.5](variant-a-azure-sql.md), [table T8](variant-a-azure-sql.md)). Every backup and every restore triggers an alert in Sentinel [assumption].
- **Compromise.** According to Learn, a new key is created, not a new version, in a separate vault with tightly restricted access; this way the replacement cannot be obtained from existing backups. First the dependent services are switched over, then the old key is disabled (runbook 5, [section 4.6](operations-and-validation.md)).

## Related

- [Integration via OneLake](onelake-integration.md)
- [Agent 365 and agent identities](identity-and-agent-365.md)
- [Monitoring](monitoring.md)
- [Security against prompt injection and other LLM risks](llm-security.md)
- [EUDAMED integration](eudamed-integration.md)
- [Operations, environments and validation](operations-and-validation.md)
