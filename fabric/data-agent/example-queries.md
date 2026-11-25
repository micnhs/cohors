# Beispielabfragen für den PMS Data Agent

Der Data Agent hat drei Quellen: das Semantic Model `PmsAnalytics` für alle Kennzahlen, die gespiegelte Datenbank
(`mdb_pms_sql`, nur die Views `pms_ontology.*`) für Datensätze und die Ontologie `PmsOntology` als Kontext
(Begriffe, Beziehungen, Regeln; Preview).

## Kennzahlen: Semantic Model `PmsAnalytics`

Für Semantic Models unterstützt der Data Agent keine Few-Shots; DAX erzeugt er nur aus den Metadaten des Modells und
dem „Prep for AI“-Setup. Die folgenden DAX-Beispiele dienen deshalb zum Testen (DAX-Abfrageansicht) und als Referenz
für Prompts der Foundry-Agenten.

| Frage (NL) | DAX (Semantic Model `PmsAnalytics`) |
|---|---|
| Rate je 1.000 Implantate je Produktfamilie im aktuellen Quartal | `EVALUATE CALCULATETABLE(SUMMARIZECOLUMNS(family_rate[device_family], "Events", [Family Events], "Implants", [Family Implants], "Rate", [Family Rate per 1000]), family_rate[quarter_offset] = 0)` |
| Trendindikatoren mit Methode, Schwelle und Ergebnis (Art. 88 MDR) | `EVALUATE SUMMARIZECOLUMNS(indicator[indicator], indicator[method], indicator[market], "Rate", [Rate per 1000], "Baseline", [Baseline Rate per 1000], "p", [Poisson p-Value], "CUSUM", [CUSUM S], "Threshold", [Plan Threshold], "Flag", [Trend Flag])` |
| Quartalsverlauf für den Trendbericht (MTR), Familie „Hip“ | `EVALUATE CALCULATETABLE(SUMMARIZECOLUMNS(indicator_series[quarter_offset], indicator_series[period], "Events", SUM(indicator_series[events]), "Implants", SUM(indicator_series[exposure])), indicator[device_family] = "Hip") ORDER BY indicator_series[quarter_offset] DESC` |
| Berichte je Typ (MIR, FSCA, MTR, PSR, PSUR) | `EVALUATE ROW("MIR", [MIR Reports], "FSCA", [FSCA Reports], "MTR", [Trend Reports (MTR)], "PSR", [PSR Reports], "PSUR", [PSUR Reports], "Approved", [Approved Reports])` |
| Prozess-KPIs (Meldequote, Overrides, Gateway) | `EVALUATE ROW("Reportable %", [Reportable Share %], "AI Override %", [AI Override Rate %], "Open cases", [Open Cases], "Acknowledged", [Acknowledged Submissions], "Ack h", [Avg Ack Time (h)])` |
| Datenstand der Spiegelung (aktuell, verzögert oder unbestätigt) | `EVALUATE ROW("Freshness", [Data Freshness], "Data as of", [Data As Of], "Lag s", [Data Lag Seconds], "Last change", [Last Change Replicated])` |

Fristen (gefährdet, überfällig) beantwortet der Data Agent nicht: Die Fristüberwachung läuft in Echtzeit auf Azure SQL.

## Datensätze: gespiegelte Datenbank, Views `pms_ontology.*`

Die Beispiel-SQL-Abfragen stehen als Few-Shots in [`fewshots.ontology-views.json`](fewshots.ontology-views.json).
`setup_fabric.py` überträgt sie in den Entwurf des Data Agents; der Test
`backend/tests/test_fabric_setup.py` führt sie auf den Views aus.

- „Welche Signale und Chargen gehören zu Fall `PMS-2026-00040`?“
- „Welche Berichte zu Fall `PMS-2026-00040` wurden übermittelt und von EUDAMED bestätigt?“
- „Welche Produkte deckt das Zertifikat `NB9901-TD-2024-0102` ab, und wie viele offene Fälle haben sie?“
- „Welche Trendsignale haben die Schwelle des PMS-Plans überschritten, und welchen Fall haben sie ausgelöst?“
- „Welche IMDRF-Codes werden je Produktfamilie am häufigsten kodiert?“
- „Welche Signale wurden als Duplikat markiert, und von welchem Original?“

## Kontext: Ontologie `PmsOntology`

Die Ontologie fügt der Operator im Portal hinzu (Quellen → Quelle hinzufügen → Ontologie). Ob sie als Kontext wirkt,
zeigt die Datei aus „Weitere Optionen“ → „Download ontology context“ am Ontologie-Eintrag des Data Agents.
`setup_fabric.py --verify-ontology-context <Datei>` prüft, ob alle Entitäten, Beziehungen und gebundenen Views darin
vorkommen. Fehlen Namen, im Data Agent „Refresh“ wählen; der Dienst aktualisiert den Kontext sonst alle 10 Minuten.
