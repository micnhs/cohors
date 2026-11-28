# Example queries for the PMS data agent

The data agent has three sources: the semantic model `PmsAnalytics` for all metrics, the mirrored database
(`mdb_pms_sql`, only the views `pms_ontology.*`) for records and the ontology `PmsOntology` as context
(terms, relationships, rules; preview).

## Metrics: semantic model `PmsAnalytics`

For semantic models the data agent does not support few-shots; it generates DAX only from the model's metadata and
the "Prep for AI" set-up. The following DAX examples therefore serve for testing (DAX query view) and as a reference
for prompts of the Foundry agents.

| Question (NL) | DAX (semantic model `PmsAnalytics`) |
|---|---|
| Rate per 1,000 implants per device family in the current quarter | `EVALUATE CALCULATETABLE(SUMMARIZECOLUMNS(family_rate[device_family], "Events", [Family Events], "Implants", [Family Implants], "Rate", [Family Rate per 1000]), family_rate[quarter_offset] = 0)` |
| Trend indicators with method, threshold and result (MDR Art. 88) | `EVALUATE SUMMARIZECOLUMNS(indicator[indicator], indicator[method], indicator[market], "Rate", [Rate per 1000], "Baseline", [Baseline Rate per 1000], "p", [Poisson p-Value], "CUSUM", [CUSUM S], "Threshold", [Plan Threshold], "Flag", [Trend Flag])` |
| Quarterly series for the trend report (MTR), family "Hip" | `EVALUATE CALCULATETABLE(SUMMARIZECOLUMNS(indicator_series[quarter_offset], indicator_series[period], "Events", SUM(indicator_series[events]), "Implants", SUM(indicator_series[exposure])), indicator[device_family] = "Hip") ORDER BY indicator_series[quarter_offset] DESC` |
| Reports per type (MIR, FSCA, MTR, PSR, PSUR) | `EVALUATE ROW("MIR", [MIR Reports], "FSCA", [FSCA Reports], "MTR", [Trend Reports (MTR)], "PSR", [PSR Reports], "PSUR", [PSUR Reports], "Approved", [Approved Reports])` |
| Process KPIs (reporting rate, overrides, gateway) | `EVALUATE ROW("Reportable %", [Reportable Share %], "AI Override %", [AI Override Rate %], "Open cases", [Open Cases], "Acknowledged", [Acknowledged Submissions], "Ack h", [Avg Ack Time (h)])` |
| Data freshness of the mirroring (current, delayed or unconfirmed) | `EVALUATE ROW("Freshness", [Data Freshness], "Data as of", [Data As Of], "Lag s", [Data Lag Seconds], "Last change", [Last Change Replicated])` |

The data agent does not answer questions about deadlines (at risk, overdue): deadline monitoring runs in real time on Azure SQL.

## Records: mirrored database, views `pms_ontology.*`

The example SQL queries are provided as few-shots in [`fewshots.ontology-views.json`](fewshots.ontology-views.json).
`setup_fabric.py` transfers them into the data agent's draft; the test
`backend/tests/test_fabric_setup.py` runs them against the views.

- "Which signals and lots belong to case `PMS-2026-00040`?"
- "Which reports of case `PMS-2026-00040` were submitted and were they acknowledged by EUDAMED?"
- "Which devices are covered by certificate `NB9901-TD-2024-0102` and how many open cases does each have?"
- "Which trend signals breached the PMS plan threshold and which case did they raise?"
- "Which IMDRF codes are coded most often per device family?"
- "Which signals were flagged as duplicates and of which original signal?"

## Context: ontology `PmsOntology`

The operator adds the ontology in the portal (Sources → Add sources → Add an ontology). Whether it takes effect as context
is shown by the file from "More options" → "Download ontology context" on the data agent's ontology entry.
`setup_fabric.py --verify-ontology-context <file>` checks whether all entities, relationships and bound views
appear in it. If names are missing, select "Refresh" in the data agent; otherwise the service refreshes the context every 10 minutes.
