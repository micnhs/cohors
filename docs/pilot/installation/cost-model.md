# Cost model: what AI-assisted PMS triage costs

> **Phase:** Pilot installation (as built) · **Status:** Implemented · **As of:** 2026-11-28

## What this page answers

- What does the model cost per PMS case, and which model drives that cost?
- What does a year at the planning volume of 250,000 signals cost, and how much do duplicates change that value?
- What do the pilot platform and the optional Fabric F2 capacity cost at list prices, around the clock and with the pause that the pilot uses to save cost?
- Which assumptions, levers and untraced planning figures sit behind these numbers?

## Why cost matters for PMS

The process step costed here is the assessment of every incoming signal, from intake to a proposal that people review. The obligations: MDR Art. 83(1) requires each manufacturer to run a post-market surveillance (PMS) system "in a manner that is proportionate to the risk class and appropriate for the type of device"; Art. 83(2) requires that system to gather and analyse data on a device "throughout its entire lifetime"; and the reporting deadlines of Art. 87 apply to every serious incident, however many signals arrive. The roles: the manufacturer funds and owns the PMS system; the operator of Cohors chooses the deployment type, the models and the capacity schedule, and these choices drive the numbers below. Source: [Regulation (EU) 2017/745 on EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32017R0745), retrieved 2026-11-23.

> **Disclaimer.** Cohors is a research prototype. It is not a medical device and not validated under ISO 13485 or IEC 62304, and nothing here is legal advice. All signals and cases are synthetic, and the manufacturer is fictional. The cost values describe this prototype with the token profiles of synthetic evaluation runs. They are not a quote and not a budget.

## How to read this page

Every value on this page is **estimated**: measured token counts, documented running hours and the quantities of the templates, multiplied by list prices. Nothing here was read from an invoice. The canonical values are in [test results, section 6](../../evaluation/test-results.md#6-cost-key-values-estimated); this page copies them verbatim and shows how they were derived.

| Term | Meaning |
|---|---|
| token | The unit in which the language models read and write text. Models are billed per million tokens, with separate prices for input and output. |
| reasoning tokens | Intermediate output that a reasoning model produces before its answer. They are billed as output tokens. |
| Global Standard, Data Zone Standard | Pay-per-token deployment types for models in Microsoft Foundry. They differ in where data may be processed ([section 2](#2-prices-and-assumptions)). |
| CU | Capacity unit, the compute unit of a Microsoft Fabric capacity. An F2 capacity has 2 CU. |
| pay-as-you-go, reservation | Billing per running hour, or a commitment to capacity for one or three years at a lower hourly price. |
| r4, r78 | The token profiles of the two evaluation rounds: run r4 (round 1, 15 cases) and runs r7 and r8 (round 2, 86 cases); see [test results](../../evaluation/test-results.md#how-to-read-this-page). |

## 1 Cost structure

| Block | Billed by | Depends on | Deployment profile |
|---|---|---|---|
| Model tokens | tokens per call and model | number of signals, and how far each signal gets in the pipeline | C and F. Profile L runs mock agents and calls no model. |
| Pilot platform | service tier and running time | mostly fixed per month | C and F |
| Fabric F2 capacity | running hours | fixed per running hour, independent of the number of signals | F only |

The profiles are described in the [deployment guide](README.md): L runs locally without Azure, C is the Azure core, F adds the Fabric add-on.

Not included anywhere on this page: the working time of the people who review and approve each case, the embedding model and AI Search queries, Content Understanding, network egress, storage growth, the evaluation runs themselves, taxes, negotiated discounts and currency conversion. Human review effort is reported as a quality metric instead: in round 2, 30 of 86 cases (34.9%) had dissent between the medical agent and the blinded verifier and needed an explicit human resolution ([test results 2.8](../../evaluation/test-results.md#28-dissent-and-human-review-effort)).

## 2 Prices and assumptions

### 2.1 List prices

Source P1: Azure Retail Prices API, region swedencentral, retrieved 2026-11-23, without taxes and discounts: the models in USD per 1 million tokens, the Fabric capacity of [section 8](#8-fabric-f2-capacity) in USD per CU hour.

| Model | Agents using it by default | Global Standard: input / cached input / output | Data Zone Standard: input / cached input / output | Price effective from |
|---|---|---|---|---|
| gpt-6.1-terra | signal intake, regulatory reporting, literature screening, wording of deadline escalation messages | $1 / $0.05 / $5 | $1.20 / $0.06 / $6 | 2026-10-01 |
| gpt-6.2-astra | medical assessment (stage 1) and medical reconciliation against precedents (stage 2) | $8 / $0.40 / $40 | $9.60 / $0.48 / $48 | 2026-11-01 |
| gpt-6.1-sol | medical verifier, correlation, risk and criticality, PSUR reporting | $2 / $0.10 / $10 | $2.40 / $0.12 / $12 | 2026-10-01 |

The default model of each agent is set in its definition in [`foundry/agents/`](../../../foundry/agents/) (`model: ${AGENT_MODEL_…:-…}`) and can be overridden with the `AGENT_MODEL_*` variables (see the [configuration reference](configuration-reference.md)). In this price list every Data Zone price is 1.2 times the Global price.

**Why Data Zone.** The pilot deploys all three chat models as `DataZoneStandard` ([`infra/modules/ai-foundry.bicep`](../../../infra/modules/ai-foundry.bicep)). Global deployment types can process data in any Azure region; Data Zone types keep processing within the Microsoft-defined data zone, US, EU or APAC ([deployment types on Microsoft Learn](https://learn.microsoft.com/azure/foundry/foundry-models/concepts/deployment-types), retrieved 2026-11-24). PMS signals can contain health data about patients. Whether processing outside the EU data zone is acceptable is a data-protection decision, not a cost decision; see [security and compliance](../architecture/security-and-compliance.md).

### 2.2 Assumptions

The IDs P-A1 to P-A10 belong to the pilot's assumption register ([The Cohors pilot, assumptions](../README.md#assumptions-p-a)); up to v1.0.2 they were A1 to A10.

| # | Assumption | Effect on the values |
|---|---|---|
| P-A1 | Data Zone Standard prices for the deployed configuration; Global prices for comparison. | Global values are lower by the factor 1/1.2. |
| P-A2 | Tokens per case are the measured means of round 2 (r78, 86 cases) or round 1 (r4, 15 cases) ([test results 2.13](../../evaluation/test-results.md#213-tokens-per-case)). | Real PMS signals can be longer or shorter than the synthetic ones. |
| P-A3 | All input tokens are priced as uncached, because cached input tokens were not captured. | An upper bound in this respect; cached input costs 5% of the input price. |
| P-A4 | Standard rates apply. The price list also contains long-context meters with higher rates, for example gpt-6.2-astra at $16 input and $60 output per 1M tokens (Global). The call size at which they apply was not checked. | If calls crossed that limit, the cost would be higher. |
| P-A5 | Only the agents of the triage pipeline are counted: intake, medical assessment (stages 1 and 2), verifier, correlation, risk. Report drafts, PSUR and literature screening were not part of the evaluation runs. | A case that leads to a report costs more, by an amount that was not measured. |
| P-A6 | Planning volume of 250,000 signals per year, an assumption of the project's example scenario of a manufacturer. It is neither measured nor a market figure. | Model cost per year scales linearly with it. |
| P-A7 | A month has 730 hours (8,760 / 12), and a month has 730 / 168 weeks. | Running hours of the F2 capacity and of the pilot platform per month. |
| P-A8 | Apart from the F2 capacity, the pilot platform runs 730 hours per month at the minimums of the templates: each of the three apps keeps at least one replica, the Application Gateway at least one instance, AI Search one replica and one partition ([section 9](#9-pilot-platform)). The replicas of the apps are billed at the active rate of Container Apps for all 730 hours, a cautious value, because the rate that applied in the pilot was not measured. | Usage above these minimums adds cost; hours in which a replica is billed at the idle rate and hours in which the gateway is stopped save cost. |
| P-A9 | The database never pauses itself: the deadline watch job queries it every 15 minutes ([`backend/app/jobs/deadline_watch.py`](../../../backend/app/jobs/deadline_watch.py)), and its auto-pause delay is 60 minutes ([`infra/modules/sql.bicep`](../../../infra/modules/sql.bicep)). Derived from the templates and the code, not measured. | The database is billed at least at its minimum compute around the clock. |
| P-A10 | A duplicate signal splits its tokens between input and output like the intake agent in the cases of r78: 4,314 input and 605 output tokens per case ([test results 2.13](../../evaluation/test-results.md#213-tokens-per-case)). The split for duplicate signals was not recorded. | A higher output share would make a duplicate more expensive and the saving from duplicate detection smaller. |

## 3 Model cost per case

The cost of one case is the sum over the three models of input tokens × input price plus output tokens × output price, divided by 1,000,000.

Tokens per case, input / output, from [test results 2.13](../../evaluation/test-results.md#213-tokens-per-case):

| Model | r78 | r4 |
|---|---|---|
| gpt-6.1-terra | 4,314 / 605 | 4,379 / 587 |
| gpt-6.2-astra | 3,806 / 4,876 | 2,448 / 6,830 |
| gpt-6.1-sol | 39,580 / 5,001 | 39,669 / 6,252 |

Worked example, r78 profile at the Data Zone price:

- gpt-6.1-terra: (4,314 × $1.20 + 605 × $6) / 1,000,000 = $0.0088068
- gpt-6.2-astra: (3,806 × $9.60 + 4,876 × $48) / 1,000,000 = $0.2705856
- gpt-6.1-sol: (39,580 × $2.40 + 5,001 × $12) / 1,000,000 = $0.155004
- Sum: $0.4343964 per case

| Token profile | Global Standard list price | Data Zone Standard list price (deployed configuration) |
|---|---|---|
| Round 2 (r78) | $0.361997 | $0.4343964 |
| Round 1 (r4) | $0.441956 | $0.5303472 |

| Model | r78, Global | r78, Data Zone | r4, Global | r4, Data Zone |
|---|---|---|---|---|
| gpt-6.1-terra | $0.007339 | $0.0088068 | $0.007314 | $0.0087768 |
| gpt-6.2-astra | $0.225488 | $0.2705856 | $0.292784 | $0.3513408 |
| gpt-6.1-sol | $0.12917 | $0.155004 | $0.141858 | $0.1702296 |

- gpt-6.2-astra causes 62.29% of the cost per case in r78 (r4: 66.25%) with 14.92% of the tokens (r4: 15.42%). Its output tokens alone cause 53.88% (r4: 61.82%).
- From r4 to r78 the cost per case fell by 18.09% at both prices. Most of the drop comes from the output of gpt-6.2-astra: 6,830 → 4,876 tokens per case, of which reasoning tokens 2,494 → 867 ([test results 2.13](../../evaluation/test-results.md#213-tokens-per-case)).
- In PMS terms, the most expensive step is the medical assessment, the step that proposes category and reportability. Whether a cheaper model would keep the quality of these proposals is a question for the evaluation, not for the price list ([ADR-010](../../decisions/ADR-010-model-selection-and-eval-gate.md)).

## 4 Signals that end at intake

If the intake agent recognizes a signal as a duplicate, the pipeline attaches it to the existing case and no other agent runs (`_handle_duplicate` in [`backend/app/services/pipeline.py`](../../../backend/app/services/pipeline.py)). In round 2 a duplicate signal used 4,534 tokens. The split between input and output was not recorded; this page assumes the split of the intake agent in the cases of r78 (P-A10). A duplicate signal then costs the intake part of a full case, scaled from 4,919 to 4,534 tokens:

| r78 | Global | Data Zone |
|---|---|---|
| Intake part of a full case, 4,919 tokens | $0.007339 | $0.0088068 |
| Duplicate signal, 4,534 tokens split as in P-A10 | $0.0067646 | $0.0081175 |

The values of the duplicate signal are rounded to seven decimal places.

How many real signals are duplicates is not known. The evaluation set is synthetic and contains duplicates by design (S11 and UT1-02, in both runs of round 2; [test results 2.9](../../evaluation/test-results.md#29-duplicates-spht-and-similar-cases)). This page therefore gives a sensitivity instead of an assumed share ([section 5](#5-model-cost-per-year)).

## 5 Model cost per year

| 250,000 signals per year, every signal processed as a full case | Value |
|---|---|
| Planning value, $0.44 per case | $110,000 |
| r78 profile, Data Zone price (deployed configuration) | $108,599.10 |
| r78 profile, Global price | $90,499.25 |
| r4 profile, Data Zone price | $132,586.80 |
| r4 profile, Global price | $110,489 |

- Each 10 percentage points of the 250,000 signals that end at intake as duplicates lower the r78 Data Zone value by $10,656.97: 25,000 × ($0.4343964 − $0.0081175), with the duplicate cost of [section 4](#4-signals-that-end-at-intake) (P-A10).
- For comparison, the fixed blocks: the pilot platform of profile C costs $11,951.01 per year with AI Search Basic ([section 9](#9-pilot-platform)); the F2 capacity costs $2,179.57 per year when paused at the weekend as in the pilot and $3,328.80 around the clock ([section 8](#8-fabric-f2-capacity)).

### 5.1 Planning figures that could not be traced

The project planning used "about $0.44 per case" and, for 250,000 signals per year, ranges for the yearly model cost without and with optimization.

- At 250,000 signals, $0.44 per case gives $110,000. The deployed configuration with the r78 profile gives $108,599.10 when every signal is processed as a full case.
- $0.44 is close to the r4 profile at the Global price ($0.441956), not to the deployed Data Zone configuration. How the planning value was derived is not documented.
- For the ranges, no derivation is documented: neither the share of signals that end early nor the levers and their assumed savings. This page therefore does not give them ([test results, section 8](../../evaluation/test-results.md#8-corrections-to-earlier-figures)).
- The optimized yearly cost is open. The levers for the model cost are listed in [section 6](#6-levers): Global Standard instead of Data Zone Standard, Flex processing, batch deployments, prompt caching, duplicate detection at intake and a cheaper model for the medical assessment. None of them was applied or measured in the evaluation, so this page gives no saving for them.

## 6 Levers

These are facts about prices and trade-offs. None of the levers was applied or measured in the evaluation, so this page assumes no saving.

| Lever | Price fact (source P1 unless stated) | Trade-off in PMS |
|---|---|---|
| Global Standard instead of Data Zone Standard | List price × 1/1.2. r78: $0.361997 instead of $0.4343964 per case. | Processing may happen in any Azure region ([section 2.1](#21-list-prices)). |
| Flex processing | Listed for Global only: gpt-6.1-sol $1 input / $5 output, gpt-6.2-astra $4 / $20 per 1M tokens, half the Global Standard price. No Flex meter for Data Zone. | Microsoft Learn: "Use Flex processing for lower-cost, delay-tolerant workloads". The delay terms were not checked. The assessment of a possible serious incident is time-bound, because the Art. 87 deadlines run from the day the manufacturer becomes aware of it. The Global trade-off applies as well. |
| Batch deployments | No Batch meters for these three models in the price list at retrieval. Microsoft Learn describes Global Batch and Data Zone Batch at 50% less cost "where supported". | Learn: "Batch requests don't have a real-time SLA — they target completion within 24 hours but might take longer." For a serious public health threat the reporting deadline is 2 days (Art. 87(4)). |
| Prompt caching | Cached input costs 5% of the input price, for example gpt-6.1-sol $0.12 instead of $2.40 per 1M tokens (Data Zone). | The cached share was not captured, so the saving is unknown. The largest token block is gpt-6.1-sol input: 39,580 tokens per case in r78. |
| Duplicate detection at intake (implemented) | A duplicate costs $0.0081175 instead of $0.4343964 per full case (Data Zone, assumption P-A10). | The saving depends on the share of duplicates. A signal wrongly attached to another case is not assessed on its own; duplicate detection reached 100% precision and recall on 4 true duplicates ([test results 2.9](../../evaluation/test-results.md#29-duplicates-spht-and-similar-cases)), a small sample. |
| A cheaper model for the medical assessment | gpt-6.2-astra causes 62.29% of the cost per case (r78). | Changes the step that proposes category and reportability; needs a new evaluation ([ADR-010](../../decisions/ADR-010-model-selection-and-eval-gate.md)). |
| F2 reservation or pause | See [section 8](#8-fabric-f2-capacity). | See section 8. |

Sources for the Learn quotes: [deployment types](https://learn.microsoft.com/azure/foundry/foundry-models/concepts/deployment-types), retrieved 2026-11-24.

## 7 Throughput

| Item | Value |
|---|---|
| Signals per day at 250,000 per year | 684.93 |
| Ceiling of the serial worker at processing p50 176 s (r7) | 20.45 cases per hour, 490.91 per day |
| Ceiling of the serial worker at processing p50 179 s (r8) | 20.11 cases per hour, 482.68 per day |

The backend processes cases one at a time ([test results 2.12](../../evaluation/test-results.md#212-latency)). The ceiling assumes a worker that never idles and ignores the queue, so it is an upper bound, not a forecast. Even this upper bound lies below 684.93 signals per day: at the planning volume, the serial worker could not process every signal as a full case. Either a share of the signals ends at intake, or cases have to be processed in parallel. Parallel processing was not built or measured; see [limitations](../../evaluation/limitations.md).

## 8 Fabric F2 capacity

The Fabric add-on (profile F) mirrors the operational Azure SQL data into OneLake for analytics and the Data Agent ([ADR-005](../../decisions/ADR-005-fabric-onelake-extension.md)). A Fabric capacity is billed per running hour, whatever the load. Case processing does not depend on it: while the capacity is paused, the backend computes analytics from Azure SQL and marks the result `calc_source = sql_fallback`, and deadlines and alerts never read Fabric ([`backend/app/fabric_analytics.py`](../../../backend/app/fabric_analytics.py)). The switch in both directions was observed on the deployed pilot on 2026-11-24 ([test results 5.2](../../evaluation/test-results.md#52-analytics-path-on-the-deployed-pilot)).

The pause is a cost measure of the pilot, not a property of the architecture. Two Logic Apps pause and resume the capacity on a schedule ([`infra/modules/fabric-schedule.bicep`](../../../infra/modules/fabric-schedule.bicep); time zone `W. Europe Standard Time`, Central European time with daylight saving; details in [`infra/README.md`](../../../infra/README.md)). The default `FABRIC_PAUSE_MODE=weekend`, used in the pilot, pauses on Friday at 20:00. The resume runs from Monday to Friday at 06:00 and acts only on a paused capacity, so in this mode the capacity runs again from Monday at 06:00; it then starts mirroring only if mirroring is not already running. Because the resume runs on every working day, it also restarts the capacity after a pause outside the schedule; in the pilot the capacity can also be paused outside this schedule to save cost. The mode `nightly` also pauses from Monday to Friday at 20:00. The running hours below count only the schedule of the templates.

| F2 per month (2 CU × $0.19 per CU hour = $0.38 per hour, source P1, unchanged in source P2; 730 h per month; running hours from source I1) | Running hours | Value |
|---|---|---|
| 24/7 | 730 h | $277.40 |
| Paused at the weekend, running Mon 06:00 to Fri 20:00 (default, `FABRIC_PAUSE_MODE=weekend`, as in the pilot) | 110 h/week, 477.98 h/month | $181.63 |
| Also paused at night, running Mon–Fri 06:00–20:00 (`FABRIC_PAUSE_MODE=nightly`) | 70 h/week, 304.17 h/month | $115.58 |
| One-year reservation, 2 CU × $990 per CU and year | – | $165.00 |

- The one-year reservation is 40.52% below 24/7 pay-as-you-go. Microsoft Learn: "The Fabric capacity reservation discount is applied to CUs on an hourly basis. If you don't have workloads consuming CUs for a full hour, you don't receive the full discount benefit of the reservation. It doesn't carry over." Paused hours are therefore lost, and the reservation breaks even at 434.21 running hours per month (99.93 h per week).
- So the reservation is cheaper than the default weekend pause ($181.63) but not cheaper than the nightly pause ($115.58). A reservation runs for one or three years and is paid up front or monthly.
- Per year: 24/7 $3,328.80; weekend pause $2,179.57; nightly pause $1,387.00; one-year reservation $1,980.00.
- Measured load (source F1): 3–12% billable CU in the daytime window on 2026-11-23, no throttling or overage. The load at night and at the weekend was not observed and is open ([test results 5.1](../../evaluation/test-results.md#51-fabric-f2-load)).

Not included in these values:

- **Smoothed load at a pause.** Microsoft Learn: "When you pause your capacity, the remaining cumulative overages and smoothed operations on your capacity are summed, and added to your Azure bill." The nightly mode pauses five times a week instead of once. The amount was not measured.
- **Storage.** Mirroring storage is free up to 1 TB per CU, 2 TB for an F2; while the capacity is paused, it is billed as OneLake storage. A reservation does not cover storage or networking.
- **VNet data gateway.** A virtual network data gateway consumes 4 CU per running member from the same capacity, while an F2 has 2 CU. Whether and how long the gateway runs in the mirroring path was not measured. This is a capacity risk (throttling), not a separate line item.
- **Overage.** The price list contains an overage meter for Fabric capacity at $0.57 per CU hour. No overage was observed.
- **Logic Apps.** The runs of the pause schedule, billed per action ([section 9.3](#93-usage-based-prices-not-in-the-sums)); [`infra/README.md`](../../../infra/README.md) puts them at cents.

Sources, all on Microsoft Learn: [Fabric reservations](https://learn.microsoft.com/azure/cost-management-billing/reservations/fabric-capacity) (retrieved 2026-11-24), [pause and resume](https://learn.microsoft.com/fabric/enterprise/pause-resume), [cost of mirroring](https://learn.microsoft.com/fabric/mirroring/overview#cost-of-mirroring), [VNet data gateway billing](https://learn.microsoft.com/data-integration/vnet/data-gateway-business-model) (each retrieved 2026-11-23).

## 9 Pilot platform

The platform of profile C without the models: the Application Gateway with web application firewall (WAF), the three container apps and their jobs, the database, AI Search, the container registry, Key Vault, blob storage, monitoring, the private endpoints and DNS zones of the network, and the load balancer that Container Apps creates for the environment. Profile F adds the F2 capacity of [section 8](#8-fabric-f2-capacity).

Source P2: Azure Retail Prices API, retrieved 2026-11-25, USD consumption list prices without taxes, discounts or reservations. Region: the F2 capacity in `swedencentral` ([section 8](#8-fabric-f2-capacity)); the other resources use the parameter `location` of the templates, default `swedencentral` ([`infra/main.parameters.json`](../../../infra/main.parameters.json)); in the price list, private endpoints and the load balancer are listed under the region `Global`, private DNS zones under billing zones with the same price in each. Quantities are those of the templates of this release ([`infra/main.bicep`](../../../infra/main.bicep) and [`infra/modules/`](../../../infra/modules/)), plus the load balancer that Container Apps creates for the environment ([9.1](#91-fixed-cost-per-month)).

Operating hours: the pilot is used on working days ([`infra/README.md`](../../../infra/README.md)). Of the platform, only the F2 capacity pauses on a schedule of the templates. Everything else runs around the clock, and the values below count 730 hours per month for it (P-A7, P-A8). The deadline watch job starts every 15 minutes on every day of the week, so the database never pauses itself (P-A9).

### 9.1 Fixed cost per month

| Component | Quantity in the templates | List price (P2) | Per month |
|---|---|---|---|
| Application Gateway WAF_v2 | 1 to 2 instances (autoscale). The minimum of 1 instance is billed as 10 capacity units (Microsoft Learn). | $0.468 per hour fixed; $0.0144 per capacity unit hour | $446.76 ($341.64 fixed, $105.12 for 10 capacity units) |
| Public IP address | 1, Standard, static | $0.005 per hour | $3.65 |
| Container Apps | Backend 1 vCPU and 2 GiB, EUDAMED gateway 0.5 vCPU and 1 GiB, frontend 0.25 vCPU and 0.5 GiB, each at least 1 replica: 1.75 vCPU and 3.5 GiB. Minus the free amounts per subscription and month (180,000 vCPU seconds, 360,000 GiB seconds): 4,419,000 vCPU seconds and 8,838,000 GiB seconds. | Active rate: vCPU $0.000024 per second, memory $0.000003 per GiB second | $132.57 at the active rate for all 730 hours (P-A8) |
| Azure SQL serverless GP_S_Gen5_2 | 0.5 to 2 vCores, 2.05 to 6 GB memory. Minimum billed compute: 0.6833 vCore, the larger of the minimum 0.5 vCore and the minimum memory of 2.05 GB at 3 GB per vCore. | $0.573934 per vCore hour | $286.30 |
| Azure SQL storage | Default maximum data size 32 GB, plus 30% for the log: 41.6 GB | $0.13685 per GB and month | $5.69 |
| AI Search Basic | 1 replica, 1 partition | $0.101 per unit hour | $73.73 |
| Container Registry Basic | 1 registry | $0.1666 per day | $5.07 |
| Private endpoints | 3: Key Vault, blob storage, database | $0.01 per hour | $21.90 |
| Private DNS zones | 4: Key Vault, blob storage, database, Container Apps environment | $0.50 per zone and month (first 25 zones) | $2.00 |
| Load balancer of the Container Apps environment | 1, Standard. Not declared in the templates: because the environment is internal in an own virtual network, Container Apps creates it in a managed resource group (Microsoft Learn). The load balancer of the pilot has 2 rules (read-only check, 2026-11-25). | $0.025 per hour for the first 5 rules | $18.25 |
| **Sum, profile C** | | | **$995.92** |

- **Idle rate.** A replica is billed at a lower idle rate when it handles no HTTP requests, uses less than 0.01 vCPU and receives less than 1,000 bytes per second (Microsoft Learn). Which rate applied in the pilot was not measured, so the sums count the active rate for all 730 hours (P-A8). Hours at the idle rate lower the cost; this page gives no amount for them.
- The Application Gateway is 44.86% of the sum, the database with its storage 29.32%.
- Plan management of Container Apps is not counted. Microsoft Learn bills it for Dedicated workload profiles and for features such as private endpoints and planned maintenance; the environment of the templates uses only the Consumption profile, without a private endpoint and without planned maintenance ([`infra/modules/aca-environment.bicep`](../../../infra/modules/aca-environment.bicep)).
- Microsoft Learn also lists a static public IP address for egress among the billed resources of an environment in an own virtual network, but states that the managed resource group of an internal environment contains only the load balancer. The managed resource group of the pilot contains no public IP address (read-only check, 2026-11-25), so none is counted.
- **Stopped gateway.** Microsoft Learn: "When you stop and start Application Gateway, billing also stops and starts." The templates never stop the gateway; on working days at 06:00 they start it if it is stopped (`ENABLE_APPGW_SCHEDULE`). In the pilot the gateway can also be stopped at night to save cost. Each stopped hour saves $0.612 and is not counted here; the public IP address is billed either way.

### 9.2 Sums

| Sum | Per month | Per year |
|---|---|---|
| Profile C, AI Search Basic | $995.92 | $11,951.01 |
| Profile F, F2 around the clock | $1,273.32 | $15,279.81 |
| Profile F, F2 paused at the weekend as in the pilot | $1,177.55 | $14,130.58 |

- Profile F adds the F2 capacity: $277.40 per month around the clock, $181.63 with the weekend pause ([section 8](#8-fabric-f2-capacity)).
- AI Search Standard S1 instead of Basic, for a larger corpus ($0.336 per unit hour, $245.28 per month), adds $171.55 per month or $2,058.60 per year: profile C $1,167.47 per month ($14,009.61 per year), profile F $1,444.87 around the clock and $1,349.10 with the weekend pause.
- Yearly values are computed from unrounded monthly values and can differ by a cent from 12 times the rounded monthly value.
- The sums are list prices at the minimums of the templates, with the active rate of Container Apps for all hours (P-A8), not a bill: usage above the minimums ([9.3](#93-usage-based-prices-not-in-the-sums)) comes on top; hours at the idle rate of Container Apps and stopped gateway hours come off.

### 9.3 Usage-based prices, not in the sums

| Item | List price (P2) | Quantity |
|---|---|---|
| Container Apps jobs, 0.5 vCPU and 1 GiB, billed at the active rate | $0.0009 per job minute; the free amounts are already used by the apps | About 3,685 runs per month: deadline watch every 15 minutes (2,920), literature watch hourly (730), field safety notices daily (30.42), master data weekly (4.35). Each minute of average run time adds $3.32 per month. Run times were not measured. The optional sync of the historical index, off by default, would add 2,920 runs. |
| HTTP requests from outside the Container Apps environment | $0.40 per million after 2 million free per month | not measured |
| Gateway capacity units above the 10 of the minimum | $0.0144 per capacity unit hour | not measured |
| Database compute above the minimum, up to 2 vCores | $0.573934 per vCore hour | not measured |
| Log Analytics, including the data of Application Insights | Ingestion: first 5 GB per month free, then $2.99 per GB. Retention beyond the included period: $0.13 per GB and month; the workspace keeps data 90 days ([`infra/modules/monitoring.bicep`](../../../infra/modules/monitoring.bicep)). | not measured |
| Blob storage, Hot ZRS | $0.023 per GB and month; $0.0625 per 10,000 write operations, $0.004 per 10,000 read operations | not measured |
| Key Vault | $0.03 per 10,000 operations | not measured |
| Private endpoints, data processed | $0.01 per GB, inbound and outbound | not measured |
| Load balancer of the Container Apps environment, data processed | $0.005 per GB | not measured |
| Private DNS queries | $0.40 per million | not measured |
| Logic Apps of the pause and start schedules | Built-in actions: first 4,000 free, then $0.000025 each; standard connector actions $0.000125 each | not counted |
| Container Registry | Builds: first 6,000 vCPU seconds free, then $0.0001 per vCPU second. Storage beyond the amount included in Basic: $0.10 per GB and month. | not measured |

Not included in this section: the models ([sections 3 to 5](#3-model-cost-per-case)), the F2 capacity ([section 8](#8-fabric-f2-capacity)), Content Understanding and agent tools in Foundry, the three log alert rules and their notifications ([`infra/modules/alerts.bicep`](../../../infra/modules/alerts.bicep)), backup storage of the database, one-off costs at deployment such as the script that creates the gateway certificate, network egress, taxes, discounts and reservations. The price list also contains a product "Application Gateway WAF v2 - Discounted" with lower prices; its conditions were not checked, and it is not used here.

This section replaces the euro guide values of the pilot templates as of 2026-11-23 (source I1). They had no price date and no derivation, used list prices for West and North Europe, counted the database with auto-pause after 60 minutes and did not include private endpoints, private DNS zones and the load balancer of the Container Apps environment; on the other hand, they included usage-based items such as Log Analytics, which this section leaves out of the sums. The comparison is in [test results, section 8](../../evaluation/test-results.md#8-corrections-to-earlier-figures).

Sources on Microsoft Learn, each retrieved 2026-11-25: [Application Gateway pricing](https://learn.microsoft.com/azure/application-gateway/understanding-pricing), [stopping Application Gateway](https://learn.microsoft.com/azure/application-gateway/application-gateway-faq#how-can-i-stop-and-start-application-gateway), [Container Apps billing](https://learn.microsoft.com/azure/container-apps/billing), [managed resources of a Container Apps environment in a virtual network](https://learn.microsoft.com/azure/container-apps/custom-virtual-networks#managed-resources), [serverless billing of Azure SQL Database](https://learn.microsoft.com/azure/azure-sql/database/serverless-tier-billing), [vCore resource limits](https://learn.microsoft.com/azure/azure-sql/database/resource-limits-vcore-single-databases) and [vCore purchasing model](https://learn.microsoft.com/azure/azure-sql/database/service-tiers-sql-database-vcore).

## Related

- [Test results, section 6](../../evaluation/test-results.md#6-cost-key-values-estimated): the canonical cost values
- [Evaluation methodology](../../evaluation/methodology.md): how tokens, latency and quality were measured
- [Limitations](../../evaluation/limitations.md): what the numbers do not show, including throughput and data residency
- [Deployment guide](README.md), [configuration reference](configuration-reference.md) and [operations](operations.md): profiles, `AGENT_MODEL_*`, `FABRIC_PAUSE_MODE` and pausing the capacity
- [ADR-005: Fabric and OneLake extension](../../decisions/ADR-005-fabric-onelake-extension.md)
- [ADR-010: model selection and eval gate](../../decisions/ADR-010-model-selection-and-eval-gate.md)
- [`infra/README.md`](../../../infra/README.md): cost drivers and pause schedule of the pilot
- [Glossary](../../glossary.md)
