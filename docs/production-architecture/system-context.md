# System context

> Part of the [production architecture concept](README.md) (section 3). Status: concept, not implemented. As of 2026-11-25.

## What this page answers

- Which actors, neighbouring systems and reporting routes surround Cohors in production?
- Which interfaces exist, in which direction and with which technology?
- How do reports reach the competent authority, EUDAMED and the notified body?

![System context of the production architecture: business units, reporters, Microsoft 365, enterprise systems via OneLake and the reporting routes around Cohors](diagrams/01-system-context.png)

*Diagram 01 – System context, applies to variants A and B. Source: [01-system-context.drawio](diagrams/01-system-context.drawio), [SVG](diagrams/01-system-context.svg). The diagram numbers correspond to the file names.*

Cohors runs as a production system in an EU region around the clock. Business units work in the portal, reporters deliver signals, Microsoft 365 carries notifications and agent management, enterprise systems provide context via OneLake, and the reporting route leads today to the competent authority (NCA) and in future to EUDAMED. The interfaces:

| No. | Interface | Direction | Technology | Content |
|---|---|---|---|---|
| S1 | Business units – portal | bidirectional | HTTPS via Application Gateway (WAF), Entra ID with Conditional Access | Case processing, assessment, approval |
| S2 | Reporters – portal and API | inbound | Web form with upload, API with OAuth 2.0, mailbox intake [assumption] | Signals, attachments; receipt time |
| S3 | Literature and registries | inbound | Scheduled retrievals (deterministic jobs) | Publications, registry extracts, safety information (FSN) |
| S4 | Microsoft Teams | outbound | Notifications with a deep link into the portal | Deadline alarms, tasks; no approval in Teams |
| S5 | Agent 365 and Entra | bidirectional | Registry, Entra Agent ID, telemetry | Agent inventory, access policies, observability |
| S6 | PLM | inbound | Mirroring, shortcut or Copy Job to OneLake | Product, UDI-DI, revisions and changes (metadata only) |
| S7 | ERP | inbound | Mirroring, Copy Job or pipeline to OneLake | Lots, sales, material, supply chain |
| S8 | Satellites (QMS/CAPA, CRM, LIMS, registries) | bidirectional | Open mirroring, shortcut, pipeline; serving via shortcut, SQL endpoint or OneLake API | Complaints, CAPA, test results; Gold data products back |
| S9 | SoR – OneLake | outbound | A: mirroring; B: automatic replication of the SQL database | Case and report data for analysis and serving |
| S10 | Submission Port – NCA | outbound | Today: MIR form 7.3.1 (PDF or XML) via the route specified by the NCA [open] | Initial, follow-up and final reports |
| S11 | Submission Port – EUDAMED | bidirectional | Target route: M2M via eDelivery AS4 (VIG_DOSSIER) | Reports; AS4 receipts and business acknowledgements |
| S12 | Submission Port – notified body | outbound | Until EUDAMED becomes mandatory "by appropriate means", then via EUDAMED | PSUR (MDR Art. 86) |

## Related

- [Shared building blocks of both variants](shared-building-blocks.md)
- [Integration via OneLake](onelake-integration.md)
- [Agent 365 and agent identities](identity-and-agent-365.md)
- [EUDAMED integration](eudamed-integration.md)
- [System overview of the pilot](../architecture/system-overview.md)
- [Architecture concept of the pilot](../architecture-concept-pms-pilot.md)
