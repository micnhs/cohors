# /foundry – Agentendefinitionen, Prompts und Evals (Azure AI Foundry)

| Ordner / Datei | Inhalt |
|---|---|
| `agents/*.yaml` | Definition je Agent: Name `pms-<agent>`, Version, Modell-Deployment, Temperatur, Tools |
| `prompts/*.md` | System-Prompts (**Single Source of Truth**). Kopie im Backend-Image: `backend/app/agents/prompts` |
| `evals/*.jsonl` | Golden-Datensätze je Agent (aus `/samples` abgeleitet) |
| `scripts/create_or_update_agents.py` | Legt die Agenten im Foundry-Projekt an bzw. aktualisiert sie (DefaultAzureCredential) |
| `scripts/evals.py` | `build` erzeugt die Eval-Datensätze, `run` bewertet ein laufendes Backend (mock oder foundry) |

## Agenten

| Agent | Foundry-Name | Modell (Env, Reasoning) | Tools |
|---|---|---|---|
| Signal Intake | `pms-signal-intake` | `gpt-6.1-terra` (`AGENT_MODEL_INTAKE`, low) | `lookup_device` (Function). Feldextraktion per LLM (Wert, Konfidenz, Zitat); Content Understanding nur für Scans/Bilder (`EXTRACTION_MODE`, `CU_ENABLED`, siehe [docs/README.de.md](../docs/README.de.md)) |
| Medical Assessment | `pms-medical-assessment` (v1.5.0) | `gpt-6.2-astra` (`AGENT_MODEL_MEDICAL`, high) | AI Search gehostet nur `product-knowledge` (ein Index pro Agent); `regulatory-corpus` nur über `search_knowledge_base` mit `FOUNDRY_IQ_TOOLS_ENABLED` (regulatory/product/Literatur, ersetzt dann die Index-Tools), `risk_management_hazard`, `find_similar_signals` (bereinigt: ohne Schwere, IMDRF-Codes und Präzedenz-Quellfälle). Kein Index `historical-signals` und keine `kb-pms-*`-MCP-Tools (siehe Agentenisolation) |
| Medical Verifier | `pms-medical-verifier` | `gpt-6.1-sol` (`AGENT_MODEL_MEDICAL_VERIFIER`, high) | AI Search gehostet nur `product-knowledge` (ein Index pro Agent); `regulatory-corpus` nur über `search_knowledge_base` mit `FOUNDRY_IQ_TOOLS_ENABLED` (regulatory/product, ersetzt dann die Index-Tools), `risk_management_hazard`, `lookup_device`. Keine historischen Signale, Präzedenzfälle oder Statistik (siehe Agentenisolation); unabhängige Zweitmeinung, Vergleich → `dissent` |
| Correlation | `pms-correlation` | `gpt-6.1-sol` (`AGENT_MODEL_CORRELATION`, medium) | AI Search `historical-signals`, Fabric Data Agent (optional), `find_similar_signals`, `event_series` |
| Risk & Criticality | `pms-risk-criticality` (v1.1.0) | `gpt-6.1-sol` (`AGENT_MODEL_RISK`, high) | Foundry IQ `kb-pms-regulatory`, `event_series`. Statistik und Regelwerk sind deterministisch; konservative Auflösung (strengere Kategorie, kürzere Frist) |
| Regulatory Reporting | `pms-regulatory-reporting` (v1.1.0) | `gpt-6.1-terra` (`AGENT_MODEL_REPORTING`, medium) | Foundry IQ `kb-pms-regulatory` und `kb-pms-product` |
| PSUR-Schlussfolgerung | `pms-regulatory-reporting-psur` | `gpt-6.1-sol` (`AGENT_MODEL_REPORTING_PSUR`, high) | wie Regulatory Reporting |
| Deadline Watch | `pms-deadline-watch` | – | keine. Fristlogik ist deterministisch (Container Apps Job) |
| Literatur-Screening | `pms-literature-screening` | `gpt-6.1-terra` (`AGENT_MODEL_LITERATURE`, medium) | Function Tools `search_pubmed`, `search_europepmc`, `search_crossref`, `search_clinicaltrials`, `search_openfda`, `fetch_fulltext`, `lookup_device` (Live-API-Aufrufe durch das Backend). Benötigt Tool Calling, daher nicht `gpt-6.2-astra`. Siehe `docs/Connectors_FSN_EUDAMED_Literatur.md` |

Der Index `historical-signals` enthält die Seed-Profile und, mit `HISTORICAL_INDEX_LIVE_ENABLED=true`, live aus Azure SQL gepushte Signale (pseudonymisiert, ohne Eval-Daten, Duplikate und Meldeentscheidung). Details: `docs/Fabric_FoundryIQ_Zielarchitektur.md`, Abschnitt 9.

Reasoning Effort je Agent über `AGENT_REASONING_<NAME>`; die Deployment-Namen entsprechen den Modellnamen.
`create_or_update_agents.py` liest dieselben Variablen und legt `reasoning_effort` in den Agent-Metadaten ab.

Der **Medical Assessment Agent** liefert neben den strukturierten Feldern eine ausführliche medizinisch-technische
Begründung (`rationale`, Markdown, 9 Pflichtabschnitte) und `rationale_sections[]` mit Zitaten. Ist die Begründung
der LLM-Antwort kürzer als 400 Zeichen, erzeugt das Backend deterministisch eine Begründung
(`rationale_origin=deterministic_fallback`).

**Grundprinzip:** Das LLM bewertet und begründet. Statistik, MDR-Kritikalität, Fristen und Meldekanal stammen
**deterministisch** aus dem Backend (Statistikmodul, YAML-Regelwerke). Alle Entscheidungen treffen Menschen.

## Function Tools
Function Tools sind in den YAML-Dateien nur dokumentiert. Das Backend bindet die Implementierungen bei jedem Run
(`ToolSet` + `enable_auto_function_calls` in `backend/app/agents/foundry.py`), damit Schema und Code immer übereinstimmen.

### Agentenisolation (Allowlist je Agent)
Welche Function Tools ein Agent sehen und aufrufen darf, legt allein `AGENT_FUNCTION_TOOLS` in
`backend/app/agents/function_schemas.py` fest (API-Vertrag Eval2 §2):
- `create_or_update_agents.py` bricht vor jedem Azure-Aufruf ab, wenn eine YAML-Datei ein Function Tool außerhalb der
  Allowlist deklariert oder der Medical Verifier ein anderes gehostetes Tool als die Indizes `product-knowledge` /
  `regulatory-corpus`. Veröffentlicht werden nur erlaubte Function Tools.
- Das Backend führt nur erlaubte Tool-Aufrufe aus (`run_agent`, Eval-Gate und Foundry-Provider). Fordert eine ältere,
  noch nicht neu provisionierte Agent-Version ein anderes Tool an, erhält das Modell eine Fehlermeldung statt eines
  Ergebnisses, und das Backend schreibt eine Warnung ins Log.
- Der Medical Verifier bekommt weder `find_similar_signals` noch `event_series` oder `query_pms_analytics`. Auch sein
  Input enthält keine Präzedenzfälle, ähnlichen Signale oder Statistiken. Statistik erhalten nur Correlation und
  Risk & Criticality: `shared_statistics` aus `stats_snapshot` des Backends (bei `FABRIC_ANALYTICS_ENABLED` aus den
  konsistenzgeprüften Fabric-Views, sonst Azure SQL), ersatzweise eine Quartalsserie (`event_series`) aus Azure SQL und,
  mit `FABRIC_DATA_AGENT_ENABLED`, `query_pms_analytics`. Medical Assessment erhält weder `event_series` noch Statistik
  im Grounding.

## Foundry IQ
Die Knowledge Bases `kb-pms-regulatory` und `kb-pms-product` legt Workstream D an (`infra/scripts/setup_search.py`).
Sie werden als MCP-Tool `knowledge_base_retrieve` angebunden, und zwar über eine RemoteTool-Projektverbindung
(`kb-pms-regulatory-mcp` / `kb-pms-product-mcp`, ProjectManagedIdentity) auf
`{AZURE_SEARCH_ENDPOINT}/knowledgebases/<kb>/mcp`, siehe
[Foundry IQ mit Agent Service verbinden](https://learn.microsoft.com/azure/foundry/agents/how-to/foundry-iq-connect).
Existiert diese Verbindung nicht, nutzt das Skript den zugrundeliegenden Index (`product-knowledge` /
`regulatory-corpus`) über die AI-Search-Verbindung `aisearch`. Pro Agent ist nur ein AI-Search-Index möglich,
weitere werden als Hinweis ausgegeben.

### Auditiertes Foundry-IQ-Retrieval (`FOUNDRY_IQ_TOOLS_ENABLED`, Default `false`)
Gehostete MCP- bzw. AI-Search-Aufrufe sieht das Backend nicht; sie landen deshalb nicht im Ledger. Ist das Flag
gesetzt, ersetzt das Function Tool `search_knowledge_base(kb, query, top)` diese gehosteten KB- und Index-Tools
(`create_or_update_agents.py` filtert sie). Das Backend führt jede Abfrage selbst aus
(`backend/app/agents/kb_retrieval.py`).
- **Hybrid:** Das bisherige Backend-Grounding bleibt Pflichtkontext, z. B. Produkt, Regeln, Serien und Ähnlichkeit
  (je Agent nur gemäß Allowlist, siehe Agentenisolation). Das KB-Retrieval kommt ergänzend und agentengesteuert dazu.
- **Engines:**
  - Bevorzugt `kb`, das Foundry-IQ-Retrieve-API (`/knowledgebases('<kb>')/retrieve`, Minimal Effort, je eine
    Knowledge Source).
  - Fallback 1: `index`, der AI-Search-Index direkt.
  - Fallback 2: `local`, das Seed-Korpus. Für Tests und Offline-Betrieb lässt sich das per
    `FOUNDRY_IQ_RETRIEVAL=local` erzwingen.
- **Audit:** Jeder `AGENT_RUN` enthält `kb_retrieval`:
  - Modus und erlaubte KBs;
  - je Abfrage Query, Engine, Fallbacks, Dauer und Treffer (Zitat-ID, Score, Quelle);
  - zitierte, aufgelöste und nicht aufgelöste Zitate sowie die Zitatpräzision.

  Span-Attribute: `pms.kb.queries` und `pms.kb.citations_unresolved`.
- **Zitate:** Die Agenten zitieren Treffer als `[KB:<id>]` in Begründung und Evidenz. Zitierte Treffer übernimmt das
  Backend als Evidenzeintrag mit Zitat-ID und Textauszug; nicht auflösbare IDs werden protokolliert.
- **Harte Regeln gehen vor:** KB-Texte sind nur informativ. Meldepflicht, MDR-Kategorie und Fristen bestimmt weiterhin
  das Regelwerk, die deterministische Risikobewertung ebenso. Das Risiko-LLM kann das Ergebnis nur verschärfen.
- **Scope je Agent** (`KB_TOOL_AGENTS`):

  | Agent | KBs |
  |---|---|
  | `medical_assessment` | regulatory, product, literature |
  | `medical_verifier` | regulatory, product |
  | `risk_criticality` | regulatory, product |
  | `regulatory_reporting(_psur)` | regulatory, product |

  Für jede KB wird nur die eigene Knowledge Source abgefragt. Treffer aus `ks-historical-signals` bzw.
  `pms-precedents` filtert das Backend immer heraus, denn `kb-pms-regulatory` und `kb-pms-product` umfassen auch
  `ks-historical-signals`.
- **Verifier bleibt blind:** Er bekommt Zugriff auf Regulatorik und Produktdokumentation, weil das normatives bzw.
  Herstellerwissen ist, vergleichbar dem Regelwerk. Keinen Zugriff bekommt er auf:
  - Präzedenzfälle;
  - historische Signale und frühere Meldeentscheidungen;
  - Literatur, weil Fallberichte wie Präzedenzfälle verankern können.

  Seine Unabhängigkeit bezieht sich auf die Erstbewertung und frühere Fallentscheidungen, nicht auf die Normtexte.
  Deshalb wurden auch die `kb-pms-*`-MCP-Tools, `historical-signals` und `find_similar_signals` aus
  `medical_verifier.yaml` entfernt.
- **Medical Assessment ab v1.5.0 (API-Vertrag Eval2 §6):** Ähnliche Fälle kommen nur über `find_similar_signals`.
  Für medizinische Agenten liefert das Backend dort nur Titel, Quelle, Ähnlichkeit und Gründe, also keine Schwere,
  keine IMDRF-Codes und keine Quellfälle von Präzedenzfällen (Status ≠ `RETIRED`). Präzedenzwissen kommt nur über den
  QA-freigegebenen Präzedenzpfad. Deshalb sind der gehostete Index `historical-signals` und die
  `kb-pms-*`-MCP-Tools aus `medical_assessment.yaml` entfernt. Gehostet ist wie beim Verifier nur `product-knowledge`
  (ein Index pro Agent); `regulatory-corpus` ist nur über `search_knowledge_base` bei `FOUNDRY_IQ_TOOLS_ENABLED`
  erreichbar, das dann die Index-Tools ersetzt. `create_or_update_agents.py` bricht ab, wenn ein medizinischer Agent
  den Index `historical-signals` oder eine Foundry-IQ-KB per MCP deklariert.
- **astra (Chat Completions, keine Tools):**
  - Standard: Das Backend führt deterministische Vorab-Abfragen aus (`build_queries`) und gibt die Treffer unter
    `kb_retrieval` als Grounding mit. Das Audit-Format bleibt gleich, der Modus heißt `backend_preretrieval`.
  - Dasselbe gilt für Agent-Versionen, die das Tool noch nicht deklarieren, also vor der Neu-Provisionierung.
  - Alternative: nur für diesen Agenten auf ein Tool-fähiges Modell über die Responses API wechseln, z. B.
    `AGENT_CHAT_COMPLETIONS_MODELS=""` und `AGENT_MODEL_MEDICAL=gpt-6.1-sol`. Ob sich das lohnt, zeigt der A/B-Lauf.
- **Empfehlung an Workstream D:** eigene normative KBs ohne `ks-historical-signals`. Dann lassen sich die
  MCP-Endpunkte auch ohne Backend-Filter blind-sicher nutzen.

Aktivierung: `FOUNDRY_IQ_TOOLS_ENABLED=true` im Backend und `create_or_update_agents.py` mit
gesetztem Flag ausführen. Das Backend-Identity braucht dafür *Search Index Data Reader* auf dem Search-Dienst.

## Verwendung
```powershell
pip install -r foundry/requirements.txt
azd env get-values > .env   # oder Umgebungsvariablen setzen (AZURE_AI_PROJECT_ENDPOINT, AZURE_SEARCH_ENDPOINT, ...)
az login

python foundry/scripts/create_or_update_agents.py --dry-run     # aufgelöste Definitionen anzeigen
python foundry/scripts/create_or_update_agents.py                # alle Agenten anlegen/aktualisieren
python foundry/scripts/create_or_update_agents.py --agent medical_assessment
python foundry/scripts/create_or_update_agents.py --sync-prompts # nur Prompts ins Backend kopieren
```
Wer einen Prompt ändert, muss anschließend `--sync-prompts` ausführen. Der Test `backend/tests/test_foundry_defs.py`
prüft, dass beide Kopien übereinstimmen. Den `promptHash` (SHA-256) speichert jeder Agent-Run im Ledger (`audit_event`).

## Evals
```powershell
python foundry/scripts/evals.py build                                         # Golden-Set aus /samples (Mock, SQLite, in-process)
python foundry/scripts/evals.py run --base-url http://localhost:8000/api      # gegen laufendes Backend
python foundry/scripts/evals.py run --agent medical_assessment --min-pass 0.9
```
Geprüft werden:
- Signal Intake: Duplikat, UDI-DI, Lot, PII
- Medical Assessment: Schaden, Einzelvorkommnis, Produktbezug, Kausalität, IMDRF-Annexe, Länge und Abschnitte der Begründung
- Risk & Criticality: Kategorie, Frist, Kanal
- Correlation: Korrelationen gefunden

Die erwarteten Werte aus Konzept Kap. 12 (`expected` in den Sample-Dateien) haben Vorrang vor den Mock-Ergebnissen.
Für die Bewertung in Foundry (Groundedness, Relevance) lassen sich die JSONL-Dateien auch direkt als Evaluation-Datensatz
hochladen.

### A/B-Lauf Foundry IQ (Flag aus vs. an)
```powershell
# A: Backend mit FOUNDRY_IQ_TOOLS_ENABLED=false, B: dasselbe Backend nach Umstellung auf true (+ Agenten neu provisioniert)
$env:PMS_API_TOKEN = az account get-access-token --scope api://<api-app-id>/access_as_user --query accessToken -o tsv
python foundry/scripts/evals.py run --base-url https://<host>/api --label iq-off --out ab_off.json --min-pass 0
python foundry/scripts/evals.py run --base-url https://<host>/api --label iq-on  --out ab_on.json  --min-pass 0
python foundry/scripts/evals.py compare ab_off.json ab_on.json --price-in 2 --price-out 8 --price-kb-query 0.001 --out ab.json
```
`run --out` liest pro Fall die `AGENT_RUN`-Einträge aus dem Ledger (`/cases/{id}/audit`). Gemessen werden:

| Kennzahl | Bedeutung |
|---|---|
| Entscheidungsgenauigkeit | Kategorie, Frist und Kanal gegen das Gold-Set |
| Medizinische Genauigkeit | Medizinische Bewertung gegen das Gold-Set |
| Beleg-Recall | Abdeckung der erwarteten Normen- und Produktdokumente (`expected_evidence`: MDR Art. 2/87, MDCG 2023-3, Jurisdiktion, Produktsteckbrief, ggf. Art. 120), getrennt nach abgerufen und zitiert |
| Zitatpräzision | Anteil der aufgelösten an allen zitierten Treffern |
| Latenz | p50/p95 je Agent-Run, Falldauer |
| Kosten | Tokens × Preis plus KB-Abfragen × Preis |

Eval-Fälle bitte wie üblich markieren, damit sie die Korrelation in der Produktion nicht beeinflussen.

### A/B-Lauf Fabric (`FABRIC_ANALYTICS_ENABLED` / `FABRIC_DATA_AGENT_ENABLED`)
Gleicher Ablauf mit den Labels `fabric-off` / `fabric-on`. `run --out` liest zusätzlich `fabric_retrieval` aus den
`AGENT_RUN`-Einträgen; `compare` weist Fabric-Abfragen, Engines, Fallbacks, Zitatpräzision und Tool-Latenz (p50) aus.
Vorher den Konsistenzcheck (`python -m app.jobs.fabric_consistency`) laufen lassen. Details und kombinierte Matrix:
[`docs/Fabric_FoundryIQ_Zielarchitektur.md`](../docs/Fabric_FoundryIQ_Zielarchitektur.md), Abschnitt 6.
