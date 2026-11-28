# Sizing, scaling and costs

> Part of the [production architecture concept](README.md) (section 5). Status: concept, not implemented. As of 2026-11-27.

## What this page answers

- Which load assumptions drive the sizing, and how many worker replicas does the peak hour need?
- Which model quotas do the agents need, and what do tokens and models cost per year?
- How does storage grow over the retention period, and where are the limits of the system of record and of Azure AI Search?
- What do variants A and B cost per month at list prices, and what is not priced in?

The sizing implements assumptions A1, A2 and A6 to A10 from [section 1.3](requirements-and-assumptions.md). Every signal counts as a case that the agents assess in full [assumption, upper bound]; duplicates and non-cases that are sorted out beforehand reduce load and costs. Operation runs around the clock ([section 2.2](requirements-and-assumptions.md)); a month has 730 hours. Values from the pilot are labelled [pilot measurement] (evaluation round 2, runs r7 and r8 of 2026-11-21, 86 cases). The load test is described in [section 4.6](operations-and-validation.md).

Totals are calculated from unrounded values; differences in the last digit are due to rounding.

## 5.1 Load assumptions

**Table T1 – Load assumptions**

| Quantity | Value | Derivation |
|---|---:|---|
| Signals per year (year 1) | 250,000 | Assumption of the example scenario |
| Average per calendar day | 684.93 | 250,000 / 365 |
| Average per hour | 28.54 | 250,000 / 8,760 |
| Average per working day | 900 | 90 % of the signals on 250 working days (assumption) |
| Peak day | 2,700 | Factor 3 applied to the working day (assumption) |
| Peak hour | 405 | 15 % of the peak day (assumption) |
| Signals per year from year 6 | 502,839 | 15 % growth per year up to year 6, constant thereafter (assumption), factor 2.0114 |
| Peak hour from year 6 | 815 | Peak hour × 2.0114 |
| Cumulative cases after 5 / 15 years | 1,685,595 / 6,713,988 | With growth; without growth 1,250,000 / 3,750,000 |

The peak hour determines the workers and the model quota; the annual value determines tokens and storage. The peak day of year 6, with about 5,431 cases (2,700 × 2.0114), is the profile of the 24-hour load test ([section 4.6](operations-and-validation.md)).

## 5.2 Throughput and worker scaling

**Table T2 – Throughput and parallelism (Little: L = λ · W, W = 209 s)**

| Load case | Cases/h | Concurrent cases | Worker replicas (calculated) | Worker replicas at ≤ 75 % utilisation | Model calls/h | Model calls/s |
|---|---:|---:|---:|---:|---:|---:|
| Average year 1 | 28.5 | 1.7 | 3 | 3 | 147 | 0.04 |
| Peak year 1 | 405.0 | 23.5 | 6 | 8 | 2,086 | 0.58 |
| Peak from year 6 | 814.6 | 47.3 | 12 | 16 | 4,195 | 1.17 |

- **Little's law.** L = λ × W. W = 209 s is the p95 processing time per case without waiting time in the queue [pilot measurement]; the medians of the two runs were 176 and 179 s. The law holds for the mean, so calculating with the p95 value makes T2 conservative. The 726 s from [section 2.4](requirements-and-assumptions.md) include the waiting time under serial processing and are not used here.
- **Replicas.** Each replica runs four cases concurrently (A7). Arithmetically, ⌈L / 4⌉ replicas suffice; for at most 75 % utilisation, T2 plans ⌈L / 3⌉. At least three replicas always run (one per availability zone), at most 16 [assumption].
- **Capacity.** One replica handles 68.90 cases per hour (4 × 3,600 s / 209 s).
  - Eight replicas handle 551.2 cases per hour and are 73.5 % utilised in the peak hour of year 1 (405 cases).
  - 16 replicas handle 1,102.4 cases per hour: 73.9 % utilisation at 814.6 cases from year 6 and 92.4 % with the load profile of the load test at 1,019 cases per hour.
  - For this load profile, 20 replicas would be needed for at most 75 % utilisation (L ≈ 59.2; 1,378.0 cases per hour, 73.9 %). The load test sets the replica limit [open].
  - The peak day of year 6 brings an average of 226.3 cases per hour (L = 13.1; five replicas).
- **Scale rule** (according to Learn). A KEDA rule `azure-servicebus` with `queueName`, `namespace` and `messageCount` 4 [assumption] scales the workers; it authenticates with the managed identity (property `identity`, GA†). Container Apps polls the queue every 30 s and scales out without a stabilisation window in steps of 1, 4, 8, 16, 32 … replicas up to the limit. Replicas are removed only after a stabilisation window of 300 s. `minReplicas` is set to 3 and `maxReplicas` to 16 (default 10).
- **Messages and restart.**
  - The worker reads in peek-lock mode (lock 1 min by default, at most 5 min) and renews the lock during the assessment.
  - When scaling in, a replica receives SIGTERM and after 30 s SIGKILL. The worker releases its message (abandon), and another replica takes it over. Results are idempotent per case and run.
  - Scheduled deadline messages run in a separate queue, apart from the case jobs. Bulk imports run via a bulk queue with its own scaling target, optionally with a priority lane [assumption]. The priority lane only changes when a case is ready, never its deadline.
  - Queue length and the age of the oldest message trigger alerts [assumption].
  - If a case gets stuck, the resumption under [ADR-002](../decisions/ADR-002-orchestration.md) applies [pilot state]: re-queue after 15 min, AI_FAILED after 30 min (rule 6 in [section 2.3](requirements-and-assumptions.md)).

**Burst of 405 signals at once** (processing time 209 s per case)

| Slots (replicas × 4) | Continuous | In waves |
|---|---:|---:|
| 64 (16 replicas) | 22.0 min | 7 waves = 24.4 min |
| 48 (12 replicas) | 29.4 min | 9 waves = 31.4 min |
| 32 (8 replicas) | 44.1 min | 13 waves = 45.3 min |

The time for scaling out comes on top of this [open]. A6 applies to a peak spread over the hour. If all signals of the peak hour arrive at once, even 16 replicas miss the 15 minutes; bulk imports therefore run via the bulk queue. A backlog does not shift any deadline: the server sets the receipt time, a person documents the awareness date, and the deadlines come from rules and code ([section 4.4](llm-security.md); rule 3 in [section 2.3](requirements-and-assumptions.md)). A backlog does, however, shorten the time for the assessment; this is why the age of the oldest message triggers an alert.

**Nodes.** The apps run in the Dedicated D4 workload profile (4 vCPU, 16 GiB; €0.2768 per hour or €202.06 per month based on the meters of table T6); T6 assumes three nodes.

- A worker replica needs 1 vCPU and 2 GiB [pilot state]; the other apps together need about 3 vCPU and 6 GiB [assumption].
- Eight replicas (11 vCPU and 22 GiB in total) fit on three nodes.
- 16 replicas (19 vCPU, 38 GiB) need at least five nodes plus headroom. The additional nodes are not priced in (section 5.7).
- The load test sets the lower and upper limits for the nodes [open].

## 5.3 Model quotas

**Table T3 – Tokens per minute in the peak hour**

Peak hour 405 cases = 6.75 cases/min. p95 factor 1.2478 (72,602 / 58,182 tokens per case).

| Model (pilot deployment) | Input/case | Output/case | Calls/case | TPM (average profile) | TPM (p95 profile) | TPM from year 6 (p95) | RPM | RPM from year 6 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gpt-6.1-terra | 4,314 | 605 | 1.00 | 33,203 | 41,432 | 83,335 | 6.8 | 13.6 |
| gpt-6.2-astra | 3,806 | 4,876 | 1.16 | 58,604 | 73,128 | 147,086 | 7.8 | 15.7 |
| gpt-6.1-sol | 39,580 | 5,001 | 2.99 | 300,922 | 375,503 | 755,271 | 20.2 | 40.6 |
| **Total** | 47,700 | 10,482 | 5.15 | 392,728 | 490,064 | 985,693 | 34.8 | 69.9 |

- **Profile.** A case consumes 58,182 tokens on average and 72,602 tokens at p95 [pilot measurement]. gpt-6.1-sol accounts for 76.6 % of the tokens. The models are the deployments of the pilot; production adopts them only via the eval gate ([ADR-010](../decisions/ADR-010-model-selection-and-eval-gate.md)).
- **Quota planning.** Planning uses the p95 demand of year 6 plus 25 % headroom [assumption], rounded up to full 1,000 TPM. Each 1,000 TPM come with 1 RPM.

**Quota demand per model (Data Zone Standard)**

| Model | Demand year 1 (TPM, p95 × 1.25) | Demand from year 6 (TPM) | Planned quota (TPM) | RPM from quota | RPM demand from year 6 | Sufficient tier |
|---|---:|---:|---:|---:|---:|---|
| gpt-6.1-terra | 51,791 | 104,169 | 105,000 | 105 | 13.6 | Year 1 tier 1, from year 6 tier 2 |
| gpt-6.2-astra | 91,410 | 183,858 | 184,000 | 184 | 15.7 | Year 1 tier 1, from year 6 tier 2 |
| gpt-6.1-sol | 469,379 | 944,089 | 945,000 | 945 | 40.6 | Tier 3 already in year 1 |
| **Total** | 612,579 | 1,232,116 | 1,234,000 | 1,234 | 69.9 | |

**Data Zone Standard quota tiers according to Learn (RPM / TPM per model)**

| Tier | gpt-6.x | text-embedding-3-large |
|---|---|---|
| 1 | 100 / 100,000 | 1,000 / 1,000,000 |
| 2 | 333 / 333,000 | 2,000 / 2,000,000 |
| 3 | 1,100 / 1,100,000 | 4,000 / 4,000,000 |
| 4 | 2,333 / 2,333,000 | 7,000 / 7,000,000 |
| 5 | 3,333 / 3,333,000 | 10,000 / 10,000,000 |
| 6 | 5,000 / 5,000,000 | 15,000 / 15,000,000 |

- **Tiers** (according to Learn).
  - There are seven tiers: the Free Tier (tier 0) and tiers 1 to 6. The initial tier depends on usage and the contractual relationship (EA or MCA-E). Azure checks eligibility per subscription (usage, payment history, Azure offer).
  - Azure grants higher tiers automatically. Opting out via `tierUpgradePolicy` `NoAutoUpgrade` (API 2025-10-01-preview) is in preview and is not used. It is not the same setting as the version policy `NoAutoUpgrade` of the deployments ([section 4.6](operations-and-validation.md)).
  - An approved increase gives additional quota but does not change the tier; the Free Tier is excluded from this. A request does not guarantee approval. Requesting in the Foundry portal is in public preview; the fallback route is the request form.
  - Because the tier applies per subscription, gpt-6.1-sol is decisive: the subscription needs tier 3 or an approved increase as early as year 1 [open].
- **RPM.** Azure evaluates RPM in windows of 1 or 10 s; short bursts can therefore trigger HTTP 429 even though the per-minute quota is sufficient. TPM is the binding constraint: from year 6, 69.9 RPM are needed, and the quota gives 1,234 RPM.
- **Quota and subscriptions.** Quota applies per subscription and, for Data Zone Standard, per model, version and data zone. After 2026-05-07, Foundry started to manage quota per subscription instead of per resource or region, first for Realtime Translate and Realtime Whisper, "soon for all models". Whether gpt-6.x is already managed this way must be clarified before the request [open]. All deployments of a model in a subscription share the quota; pre-production therefore runs in a separate subscription ([section 4.6](operations-and-validation.md)).
- **Usage tiers.** In addition to the quota, Learn names monthly usage tiers per model; above them, latency can be more than twice as high.
  - Usage is counted per model across all deployments, subscriptions and regions of the tenant, i.e. including other applications.
  - For gpt-6.x, Learn gives no value [open]; for comparison, Learn gives 25 billion tokens per month for gpt-5.6-sol. gpt-6.1-sol needs about 0.93 billion tokens per month in year 1 and 1.87 billion from year 6.
  - Usage tiers do not apply to Batch and provisioned throughput; for latency-critical load, Learn recommends provisioned throughput.
- **Operating rules** (according to Learn). Retry with backoff while respecting `retry-after-ms`, increase load gradually and test load patterns. The headers `x-ratelimit-remaining-requests` and `x-ratelimit-remaining-tokens` are monitored. Requests with HTTP 400 also count against the limit; TPM is allocated in increments of 1,000. `llm-token-limit` caps each agent below the quota ([section 4.4](llm-security.md)).
- **Check with 16 replicas.** 64 concurrent cases give 18.373 cases per minute.
  - On average, that is 1,068,990 TPM, 86.6 % of the planned quota of 1,234,000 TPM.
  - In the p95 profile, it is 1,333,931 TPM, 108.1 % (107.4 to 108.2 % per model). The excess requests receive HTTP 429 and are retried.
  - This is acceptable because 16 replicas exceed the demand of the peak hour of year 6.
- **Provisioned throughput option.** For gpt-6.1-sol, Data Zone Provisioned with spillover to a Data Zone Standard deployment is an option (GA†).
  - Response headers (`x-ms-spillover-from-deployment`, `x-ms-spillover-error`) and the `IsSpillover` split of the metric "Azure OpenAI Requests" show which requests spilled over.
  - Spillover takes effect on HTTP 429, on HTTP 400 due to long context and on HTTP 500 or 503. Spilled-over requests are charged at the standard prices per token.
  - It requires a standard deployment with the same model and the same version in the same resource and works with the Foundry Agent Service.
  - Quota for provisioned throughput is also a limit and, according to Learn, does not guarantee capacity.
  - Provisioned throughput is not priced in; the load test will show whether it pays off [open]. Throughput only affects when a case is ready, never a deadline.
- **Embedding.** text-embedding-3-large with 3,072 dimensions; 1,500 tokens and one vector per case [assumption].
  - Demand in the peak hour: 10,125 TPM in year 1 (planned 13,000) and 20,365 TPM from year 6 (planned 26,000), far below tier 1.
  - Meter Azure OpenAI Embedding / text embedding 3 large DZ / text embedding 3 large DZ Tokens: €0.0001 per 1,000 tokens (Sweden Central, EUR, valid since 2026-02-01, retrieved 2026-11-24).
  - This gives €37.50 in year 1 and €75.43 per year from year 6. A full re-embedding of 6,713,988 cases costs €1,007.10.
  - These amounts are not included in T4 and T6.

## 5.4 Tokens and model costs

**Table T4 – Annual tokens and model costs (list price, without cache discount)**

| Model | Input tokens/year | Output tokens/year | € per 1 million Input | € per 1 million Cached Input | € per 1 million Output | €/case | €/year (year 1) | €/year (from year 6) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gpt-6.1-terra | 1.079 billion | 0.151 billion | 1.0772 | 0.0539 | 5.3862 | 0.0079 | 1,976.42 | 3,975.29 |
| gpt-6.2-astra | 0.952 billion | 1.219 billion | 8.6180 | 0.4309 | 43.0899 | 0.2429 | 60,726.62 | 122,142.91 |
| gpt-6.1-sol | 9.895 billion | 1.250 billion | 2.1545 | 0.1077 | 10.7725 | 0.1391 | 34,787.10 | 69,969.27 |
| **Total** | 11.925 billion | 2.620 billion | | | | 0.3900 | 97,490.13 | 196,087.48 |

**Meters (Sweden Central, EUR, Data Zone Standard, retrieved 2026-11-24), per model Input | Output:**

- gpt-6.1-terra: Azure OpenAI GPT6 / 61 terra ShortCo Inp Std DZ / 61 terra ShortCo Inp Std DZ 1M Tokens | Azure OpenAI GPT6 / 61 terra ShortCo Opt Std DZ / 61 terra ShortCo Opt Std DZ 1M Tokens
- gpt-6.2-astra: Azure OpenAI GPT6 / 6.2-astra ShCo Inp Std DZ / 6.2-astra ShCo Inp Std DZ 1M Tokens | Azure OpenAI GPT6 / 6.2-astra ShCo Opt Std DZ / 6.2-astra ShCo Opt Std DZ 1M Tokens
- gpt-6.1-sol: Azure OpenAI GPT6 / 6.1-sol ShortCo Inp Std DZ / 6.1-sol ShortCo Inp Std DZ 1M Tokens | Azure OpenAI GPT6 / 6.1-sol ShortCo Opt Std DZ / 6.1-sol ShortCo Opt Std DZ 1M Tokens

- **Cache.** Cached input costs 5 % of the input price (column "Cached Input"). The cache share in production is [open]; T4 calculates without the discount.
- **Distribution.** gpt-6.2-astra causes 62.3 % of the costs, 86.5 % of which come from output. gpt-6.1-sol accounts for 76.6 % of the tokens but only 35.7 % of the costs; gpt-6.1-terra for 2.0 %.
- **Month and case.** On average €8,124.18 per month in year 1 and €16,340.62 from year 6; about €0.39 per case.
- **Levers** (without amounts; each goes through the eval gate under ADR-010). Prompt caching; shorter or structured outputs from gpt-6.2-astra; a pre-filter for duplicates and non-cases based on versioned rules (rule 3 in [section 2.3](requirements-and-assumptions.md)). Every signal that is sorted out remains in the SoR with its rationale.

## 5.5 Storage and retention

**Table T5 – Storage growth (GB, decimal; retention ≥ 15 years under MDR Art. 10(8))**

| Data type | Per signal | Year 1 | 5 years constant | 5 years with growth | 15 years constant | 15 years with growth |
|---|---:|---:|---:|---:|---:|---:|
| SoR net (case file + context snapshot) | 250 KB | 62.5 | 312.5 | 421.4 | 937.5 | 1,678.5 |
| SoR gross (× 1.5 for indexes, history, audit) | 375 KB | 93.8 | 468.8 | 632.1 | 1,406.2 | 2,517.7 |
| Attachments (Blob) | 0.6 MB | 150.0 | 750.0 | 1,011.4 | 2,250.0 | 4,028.4 |
| Report evidence (WORM) | 10 KB | 2.5 | 12.5 | 16.9 | 37.5 | 67.1 |

- **Retention.** At least 15 years after the last implantable device has been placed on the market ([section 2.1](requirements-and-assumptions.md)). Because the period only starts with the last device, 15 years is a lower bound.
- **Limits of the SoR.**
  - Variant A: Hyperscale grows up to 128 TB.
  - Variant B: SQL database in Fabric holds up to 4 TB. After 15 years with growth, 2,517.7 GB are occupied, about 63 % (calculated in decimal units).
  - From year 6, the SoR grows by 188.56 GB per year. 80 % of the 4 TB is reached in year 19, the limit in year 23.
  - Variant B therefore needs an archive concept ([section 7.5](variant-b-fabric-only.md)) [open].
- **Query results of the Data MCP.** Where the stored query results are kept as evidence (SoR or WORM storage), how long and in what volume is [open] (O87, [section 12.3](data-and-identity-change-concept.md)); T5 does not include them.
- **Azure AI Search.** Learn now lists the service as "Foundry IQ (Azure AI Search)" ([section 9](ga-preview-status.md)); the limits apply unchanged.

**Vector storage per horizon (GB, without overhead)**

| Horizon | Cases | float32 3,072 dim. | int8 | float32 1,024 dim. | binary |
|---|---:|---:|---:|---:|---:|
| Year 1 | 250,000 | 3.07 | 0.77 | 1.02 | 0.10 |
| 5 years with growth | 1,685,595 | 20.71 | 5.18 | 6.90 | 0.65 |
| 15 years constant | 3,750,000 | 46.08 | 11.52 | 15.36 | 1.44 |
| 15 years with growth | 6,713,988 | 82.50 | 20.63 | 27.50 | 2.58 |

- **Limits of S1** (according to Learn). 35 GB vector quota per partition (for services created after 2024-04-03) and 160 GB storage per partition. The requirement is raw size × (1 + overhead) × (1 + share of deleted documents); the HNSW index needs 1 to 20 % overhead.
- **Threshold of 70 %** (24.5 GB). Without overhead, 1,993,815 vectors fit (float32, 3,072 dimensions); the stock exceeds this number in year 6. With 20 % overhead, it is 1,661,513 vectors, exceeded in year 5.
- **15 years with growth.** float32 with 20 % overhead needs 99.0 GB, i.e. three partitions when completely full. At a fill level of at most 70 %, 4.04 partitions would be needed, i.e. six, because only 1, 2, 3, 4, 6 or 12 partitions are possible. int8 with overhead needs 24.75 GB and is just above the threshold.
- **Measures** [open]. Each goes through the eval gate with a renewed check of SIMILAR_CASE from 0.80:
  - a second partition (six search units: €1,321.01 instead of €660.50 per month);
  - quantisation (in the stable REST API, e.g. 2026-10-01) or fewer dimensions;
  - optionally a time window for the similarity index (decision by QA).
- **Serverless.** With its limit of 3 GB of vectors, the serverless tier is not suitable.
- **SLA** (according to Learn). The SLA applies to queries from two replicas and to queries and indexing from three. T6 plans three replicas with one partition.

## 5.6 Capacity of the platform services

**Design of the platform services**

| Building block | Design and behaviour |
|---|---|
| Azure SQL Database Hyperscale (A) | premium-series with 24 vCores: 8 in the primary replica, 8 in the high-availability replica, 8 in the geo-secondary replica [assumption]. Online scaling drops the connections at the final switchover; the application then retries. Up to 128 TB. Zone redundancy can only be selected at creation. |
| SQL database in Fabric (B, capacity F32) | 1 CU corresponds to 0.383 vCores, so F32 to about 12.26 vCores; the database scales automatically up to 32 vCores, and load above the capacity goes into smoothing. SQL load counts as interactive with 5 minutes of smoothing. Overload of up to 10 minutes is not throttled; from 10 to 60 minutes, interactive requests are delayed by 20 s, and from 60 minutes they are rejected; from 24 hours, the capacity also rejects background jobs (`CapacityLimitExceeded`). Up to 4 TB. The database pauses after 15 minutes without activity; the probe (every minute) and the backstop of the deadline watch (every 5 minutes) keep it active. Scaling up F32 → F64 follows runbook 2 ([section 4.6](operations-and-validation.md)). |
| Fabric capacity F64 (analysis) | Utilisation permanently below 80 % [assumption]; with permanently higher load, F128. Throttling only affects analysis, never the deadline path. The load of the materialization of Gold and of the queries of the Data MCP is [open] (O78, [section 12.6](data-and-identity-change-concept.md)). |
| Azure Cosmos DB | 3,000 RU/s for the threads of the Agent Service (Standard Agent Setup). |
| Service Bus Premium | 1 messaging unit per region; steps of 1, 2, 4, 8 and 16; autoscaling based on CPU load; number after the load test [open]. |
| API Management Premium v2 | 2 units for distribution across zones; Learn does not commit to any throughput per unit; number after the load test [open]. |
| Content Safety S0 | 11.3 requests/s (815 cases per hour × at most 50 checks per case [assumption]) against a limit of 1,000 requests per 10 s. |
| Azure AI Search | S1 with 3 replicas and 1 partition (section 5.5). |
| Application Gateway WAF v2 | 20 capacity units [assumption]. |
| Container Apps | 3 D4 nodes (section 5.2). The Data MCP runs in its own environment with three further D4 nodes [assumption], priced outside table T6 (section 5.7). |

## 5.7 Costs

**Price basis.** List prices from the Azure Retail Prices API, retrieved 2026-11-24 and 2026-11-25; region Sweden Central; EUR; pay-as-you-go; 730 operating hours per month, Container Registry 30.42 days.

- Different meter regions: DNS Private Resolver "Zone 1", Private Link and Defender for AI Services "Global", Azure Language West Europe.
- Apart from the Fabric reservation, no discounts are applied. The figures are neither a quote nor a budget.
- In the secondary region, only the data replicas are priced in ([section 1.4](requirements-and-assumptions.md)): geo-secondary replica of Hyperscale, geo messaging unit of Service Bus, geo-replica of the Container Registry and Cold RA-GZRS (T7).

**Table T6 – Monthly list prices (pay-as-you-go, 730 h)**

| Group | Item | Product / SKU / meter | Quantity | Hours | List price | Unit | €/month |
|---|---|---|---:|---:|---:|---|---:|
| Shared | Fabric capacity for analysis F64 | Fabric Capacity / Compute Pool Capacity Usage / Compute Pool Capacity Usage CU | 64 | 730 | 0.1706 | 1 Hour | 7,970.43 |
| Shared | Service Bus Premium (primary + geo-secondary) | Service Bus / Premium / Premium Messaging Unit | 2 | 730 | 0.8326 | 1/Hour | 1,215.60 |
| Shared | API Management Premium v2 (AI gateway) | API Management / Premium v2 / Premium v2 Unit | 2 | 730 | 4.4762 | 1 Hour | 6,535.25 |
| Shared | Application Gateway WAF v2 – fixed | Application Gateway WAF v2 / Standard / Standard Fixed Cost | 1 | 730 | 0.4201 | 1/Hour | 306.67 |
| Shared | Application Gateway WAF v2 – capacity units | Application Gateway WAF v2 / Standard / Standard Capacity Units | 20 | 730 | 0.0129 | 1/Hour | 188.34 |
| Shared | Azure Firewall Premium – deployment | Azure Firewall / Premium / Premium Deployment | 1 | 730 | 1.5710 | 1 Hour | 1,146.83 |
| Shared | Azure Bastion Standard | Azure Bastion / Standard / Standard Gateway | 1 | 730 | 0.2603 | 1 Hour | 190.02 |
| Shared | Container Apps Dedicated – vCPU | Azure Container Apps / Dedicated / Dedicated vCPU Usage | 12 | 730 | 0.0512 | 1 Hour | 448.51 |
| Shared | Container Apps Dedicated – memory | Azure Container Apps / Dedicated / Dedicated Memory Usage | 48 | 730 | 0.0045 | 1 Hour | 157.68 |
| Shared | Container Apps Dedicated – plan | Azure Container Apps / Dedicated / Dedicated Plan Management | 1 | 730 | 0.0898 | 1 Hour | 65.55 |
| Shared | Azure AI Search S1 | Azure AI Search / Standard S1 / Standard S1 Unit | 3 | 730 | 0.3016 | 1 Hour | 660.50 |
| Shared | Azure Cosmos DB (Agent Service threads) | Azure Cosmos DB / RUs / 100 RU/s | 30 | 730 | 0.0072 | 1/Hour | 157.68 |
| Shared | Key Vault Premium – HSM keys RSA 2048 | Key Vault / Premium / Premium HSM-protected RSA 2048-bit key | 10 | – | 0.8977 | 1 | 8.98 |
| Shared | Key Vault Premium – HSM keys Advanced (EC P-384) | Key Vault / Premium / Premium HSM-protected Advanced Key | 3 | – | 4.4885 | 1 | 13.47 |
| Shared | Azure Managed Grafana Standard – instance | Azure Managed Grafana / Standard / Standard Node | 1 | 730 | 0.0384 | 1/Hour | 28.03 |
| Shared | Azure Managed Grafana Standard – zone redundancy | Azure Managed Grafana / Standard / Standard Zone Redundancy | 1 | 730 | 0.0461 | 1/Hour | 33.65 |
| Shared | Azure Managed Grafana Standard – users | Azure Managed Grafana / Standard / Standard User | 10 | – | 5.3862 | 1/Month | 53.86 |
| Shared | Defender for Storage | Microsoft Defender for Storage / Standard / Standard Node | 3 | 730 | 0.0120 | 1/Hour | 26.28 |
| Shared | Defender for Azure Cosmos DB | Microsoft Defender for Azure Cosmos DB / Standard / Standard 100 RU/s | 30 | 730 | 0.0011 | 1/Hour | 24.09 |
| Shared | DDoS Network Protection – plan | Azure DDOS Protection / Network Protection / Network Protection Plan | 1 | 730 | 3.6198 | 1 Hour | 2,642.45 |
| Shared | ExpressRoute gateway ErGw1AZ (hub) | ExpressRoute Gateway / ErGw1AZ / ErGw1AZ Gateway | 1 | 730 | 0.3241 | 1 Hour | 236.59 |
| Shared | VPN Gateway VpnGw1AZ (failover path) | VPN Gateway / VpnGw1AZ / VpnGw1AZ | 1 | 730 | 0.1885 | 1 Hour | 137.60 |
| Shared | DNS Private Resolver – inbound endpoint | Azure DNS / Private Resolver / Private Resolver Inbound Endpoint (meter region Zone 1) | 1 | – | 161.5871 | 1 | 161.59 |
| Shared | DNS Private Resolver – outbound endpoint | Azure DNS / Private Resolver / Private Resolver Outbound Endpoint (meter region Zone 1) | 1 | – | 161.5871 | 1 | 161.59 |
| Shared | DNS Private Resolver – forwarding ruleset | Azure DNS / Private Resolver / Private Resolver DNS Forwarding Ruleset (meter region Zone 1) | 1 | – | 2.2443 | 1 | 2.24 |
| Shared | Private Endpoints (primary region) | Virtual Network Private Link / Standard / Standard Private Endpoint (meter region Global) | 20 | 730 | 0.0090 | 1 Hour | 131.40 |
| Shared | Container Registry Premium – registry | Container Registry / Premium / Premium Registry Unit | 1 | 30.42 days | 1.4961 | 1/Day | 45.51 |
| Shared | Container Registry Premium – geo-replica | Container Registry / Premium / Premium Registry Replication Unit | 1 | 30.42 days | 1.4961 | 1/Day | 45.51 |
| Variant A | Azure SQL Hyperscale premium-series (primary, HA, geo) | SQL Database Single/Elastic Pool Hyperscale - Premium Series Compute / vCore / vCore | 24 | 730 | 0.1804 | 1 Hour | 3,160.61 |
| Variant A | Defender for SQL | Microsoft Defender for SQL / Standard / Standard Instance | 2 | 730 | 0.0181 | 1 Hour | 26.43 |
| Variant B | Fabric capacity for SoR F32 (dedicated) | Fabric Capacity / Compute Pool Capacity Usage / Compute Pool Capacity Usage CU | 32 | 730 | 0.1706 | 1 Hour | 3,985.22 |
| Variant B | Azure Confidential Ledger Standard (integrity anchor) | Azure confidential ledger / Standard / Standard Instance | 1 | 730 | 0.1447 | 1 Hour | 105.63 |
| Shared | Models (year 1, average month) | see T4 | | | | | 8,124.18 |

- Total shared (without models): €22,795.91
- Variant A total (PAYG, including models): €34,107.13
- Variant B total (PAYG, including models): €35,010.94
- Fabric reservation for 1 year: F64 at €4,739.89/month, F32 at €2,369.94/month (meter Fabric Capacity Reservation / Fabric Capacity / Fabric Capacity CU, €888.7293 per CU and year)
- Variant A with F64 reservation: €30,876.58; variant B with F64 and F32 reservation: €30,165.13

**Cost groups of the shared core** (without models; share of €22,795.91 per month)

| Group | Content (€/month) | €/month | Share |
|---|---|---:|---:|
| Fabric F64 | Integration and analysis | 7,970.43 | 35.0 % |
| Application and integration | Service Bus 1,215.60; API Management 6,535.25; Application Gateway 495.01; Container Apps 671.75 | 8,917.61 | 39.1 % |
| AI services | AI Search 660.50; Cosmos DB 157.68 | 818.18 | 3.6 % |
| Keys and Defender | Key Vault (HSM keys) 22.44; Defender for Storage 26.28; Defender for Azure Cosmos DB 24.09 | 72.81 | 0.3 % |
| Managed Grafana | Instance, zone redundancy, 10 users | 115.55 | 0.5 % |
| Network | Hub 4,678.92 (Firewall, Bastion, DDoS plan, ExpressRoute and VPN gateway, DNS Private Resolver); Private Endpoints 131.40 | 4,810.32 | 21.1 % |
| Container Registry | Registry and geo-replica | 91.01 | 0.4 % |
| **Total** | | 22,795.91 | 100 % |

- API Management alone accounts for 28.7 %, the hub for 20.5 % (of which the DDoS plan accounts for 11.6 %).
- Hub, Private Endpoints and Container Registry together cost €4,901.33 per month. If a landing zone provides the hub and the DDoS plan centrally, this share decreases.
- According to the Key Vault pricing page ([section 11.2](sources-and-icons.md)), HSM-protected keys are only billed if they were used in the preceding 30 days; each version counts as a separate key. The calculation assumes 10 RSA 2048 keys for CMK and 3 Advanced keys: one signing key for the chain heads (EC P-384) per region and the key of the access point, conservatively calculated as Advanced [assumption]. Older versions of the signing keys are no longer used, because signatures are verified locally with the archived public keys ([section 6.3](variant-a-azure-sql.md)).

**Data layer per variant (€/month).** A: 3,187.03 (Hyperscale 3,160.61, Defender for SQL 26.43). B: 4,090.85 (Fabric capacity F32 3,985.22, Azure Confidential Ledger 105.63).

**Totals per variant (€/month)**

| Variant | Pay-as-you-go | With Fabric reservation | Pay-as-you-go + T7 (example year 1) | With reservation + T7 (example year 1) |
|---|---:|---:|---:|---:|
| A | 34,107.13 | 30,876.58 | 36,626.48 | 33,395.94 |
| B | 35,010.94 | 30,165.13 | 37,505.37 | 32,659.56 |

**Caveat.** B has no SQL compute in the secondary region, whereas A has a geo-secondary replica with 8 vCores. The comparison is therefore not like for like, and the costs are not the deciding factor ([section 8](comparison-and-recommendation.md)).

**Data MCP ([section 12.15](data-and-identity-change-concept.md)).** The Data MCP runs in its own Container Apps environment with three nodes of the Dedicated D4 workload profile [assumption]. List prices from the Azure Retail Prices API, retrieved 2026-11-26 21:58; region Sweden Central; EUR; product Azure Container Apps, SKU Dedicated; 730 operating hours per month:

- Dedicated vCPU Usage at €0.0512 per vCPU hour: 12 vCPU, €448.51;
- Dedicated Memory Usage at €0.0045 per GiB hour: 48 GiB, €157.68;
- Dedicated Plan Management at €0.0898 per hour: one environment, €65.55.

Together €671.75 per month in both variants, 1.97 % of the pay-as-you-go total of variant A and 1.92 % of variant B. The amount is not included in T6 or in the totals above. No new licences are needed. The running costs beyond the nodes (logs, stored query results under O87) and the load of the materialization on the capacity are [open]; the levers are listed in section 12.15, without amounts.

**Table T7 – Consumption-based items (formula and example)**

| Item | Meter | List price | Formula | Example (assumption) | €/month or €/year |
|---|---|---:|---|---|---:|
| Log Analytics (Analytics Logs) | Log Analytics / Analytics Logs / Analytics Logs Data Ingestion | €2.6841/GB | (GB/month − 5 GB free) × price | 10 GB/day = 304.2 GB/month | €802.99/month |
| Microsoft Sentinel (simplified pricing tier) | Sentinel / Pay-as-you-go / Pay-as-you-go Analysis | €5.0182/GB | GB/month × price | 2 GB/day of security data = 60.8 GB/month | €305.27/month |
| Basic Logs (diagnostics) | Azure Monitor / Basic Logs / Basic Logs Data Ingestion | €0.5790/GB | GB/month × price | – | – |
| Content Safety (Prompt Shields, intake check) | Content Safety / Standard / Standard Text Records | €0.3366 per 1,000 | Records/year / 1,000 × price | 20 records per case | €1,683.00/year |
| Content Safety (every model call in full) | Content Safety / Standard / Standard Text Records | €0.3366 per 1,000 | As above | 47,700 input tokens × 4 characters / 1,000 characters ≈ 191 records per case | €16,072.65/year |
| Azure Language Text PII (meter region West Europe, retrieved 2026-11-25; first pricing tier as upper bound, cheaper from 500,000 records) | Azure Language / Standard / Standard Text Records | €0.8977 per 1,000 | Records/year / 1,000 × price | 20 records per case (same scope as the intake check) | €4,488.50/year (from year 6: 9,027.98) |
| Defender for AI Services (meter region Global) | Microsoft Defender for AI Services / Standard / Standard Tokens | €0.0007 per 1,000 tokens | Tokens/year / 1,000 × price | All input and output tokens counted (assumption): 14.546 billion tokens in year 1 | €10,181.85/year (from year 6: 20,479.34) |
| Malware Scanning (Defender for Storage) | Microsoft Defender for Storage / Malware Scanning / Malware Scanning Data Ingested (retrieved 2026-11-25) | €0.1347/GB | GB × price | 150 GB of attachments in year 1 | €20.21/year (from year 6: 40.64) |
| Hyperscale data storage (primary + geo) | SQL Database Hyperscale - Storage / Hyperscale / Hyperscale Data Stored | €0.2322/GB-month | GB × price × 2 | SoR gross year 1 / 15 years with growth | €43.54 / €1,169.24/month |
| SQL database in Fabric – storage | OneLake / SQL Storage / SQL Storage Data Stored | €0.1985/GB-month | GB × price | SoR gross year 1 / 15 years with growth | €18.61 / €499.77/month |
| SQL database in Fabric – backup | OneLake / SQL Backup Storage / SQL Backup Storage Data Stored | €0.0794/GB-month | GB × price | – | – |
| Attachments Blob Hot ZRS / Cold RA-GZRS | General Block Blob v2 / Hot ZRS / Hot ZRS Data Stored / General Block Blob v2 / Cold RA-GZRS / Cold RA-GZRS Data Stored | €0.0206 / €0.0097/GB-month | GB × price | 15 years with growth | €82.98 / €39.08/month |
| Firewall Premium – data processing | Azure Firewall / Premium / Premium Data Processed | €0.0144/GB | GB × price | – | – |
| Private Endpoints – data processed (meter region Global, first pricing tier) | Virtual Network Private Link / Standard / Standard Data Processed - Ingress and Egress | €0.0090/GB per direction | GB inbound and outbound × price | – | – |
| Fabric Overage (beyond the capacity) | Fabric Capacity / Capacity Overage Capacity Usage / Capacity Overage Capacity Usage CU | €0.5117/CU-h | CU-h × price | Only for usage beyond the capacity; Overage has been GA since September 2026 and is active when a capacity is created, configurable limit per rolling 24 hours (default 25 %), no hard limit | – |

Old Hyperscale storage meter for comparison: SQL Database SingleDB Hyperscale - Storage / Hyperscale / Hyperscale Data Stored at €0.1068/GB-month (valid since 2021-06-08); new meter valid since 2023-11-01.

**Example year 1 from table T7 (€/month)**

| Item | €/month |
|---|---:|
| Log Analytics (10 GB/day) | 802.99 |
| Microsoft Sentinel (2 GB/day) | 305.27 |
| Content Safety, intake check | 140.25 |
| Azure Language Text PII | 374.04 |
| Defender for AI Services | 848.49 |
| Malware Scanning | 1.68 |
| Attachments Blob Hot ZRS (150 GB) | 3.09 |
| **Shared** | 2,475.82 |
| Variant A: plus Hyperscale data storage 43.54 | 2,519.36 |
| Variant B: plus storage of the SQL database in Fabric 18.61 | 2,494.43 |

**Not priced in.**

- ExpressRoute circuit and provider; VPN traffic.
- Defender CSPM and Defender for Containers.
- Key Vault operations; storage transactions; DNS queries; data processed by Private Endpoints and Firewall.
- Backup of Hyperscale and of the SQL database in Fabric.
- Compute and hub in the secondary region, as well as the disaster recovery of variant B ([section 7.5](variant-b-fabric-only.md)).
- Licences and support.
- VMs and software of the AS4 access point.
- Non-production environments.
- Additional nodes for Container Apps (€202.06 per month each) and the second partition of AI Search.
- The Data MCP (€671.75 per month, see above); its running costs beyond the nodes and the load of the materialization on the capacity [open].
- Provisioned throughput; WORM storage of the report evidence; possible separate billing of the guardrails ([section 4.4](llm-security.md)).

**Open in this section** (collected in [section 10](open-points.md)):

- Tier 3 or a quota increase for gpt-6.1-sol; Data Zone quota per model and whether gpt-6.x is already managed per subscription.
- Data Zone Standard or provisioned throughput for gpt-6.1-sol and its price.
- Production-equivalent quota in the pre-production subscription.
- Missing usage tier for gpt-6.x; usage across the entire tenant.
- Measure for the vector storage at 70 % and new calibration in the eval gate.
- Token profile of production and cache share.
- Replica limit (planned 16; at a utilisation of at most 75 %, the load profile of the load test would need 20), lower and upper limits of the nodes; time for scaling out during bursts.
- Messaging units of Service Bus and units of API Management.
- Archive concept for the 4 TB limit in variant B.
- Load of the materialization of Gold and of the Data MCP queries on F64 (O78); storage of the query results (O87).
- Region (A3).

## Related

- [Requirements and assumptions](requirements-and-assumptions.md)
- [Operations, environments and validation](operations-and-validation.md)
- [Variant A: Azure SQL as system of record](variant-a-azure-sql.md)
- [Variant B: Fabric-only solution](variant-b-fabric-only.md)
- [Comparison and recommendation](comparison-and-recommendation.md)
- [Cost model of the pilot](../implementation/cost-model.md)
