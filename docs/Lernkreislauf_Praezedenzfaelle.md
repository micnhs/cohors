# Cohors – Lernkreislauf: Präzedenzfälle, Korrekturmuster und wachsendes Gold-Set

Stand: Pilot (Workstream A). Ergänzt das [Architekturkonzept](Architekturkonzept_PMS_Pilot.md) und die Evaluation der Agentenqualität ([Methodik](evaluation/methodology.md) und [Testergebnisse](evaluation/test-results.md), englisch).

## 1. Ziel und Leitprinzip

Cohors lernt aus geprüften menschlichen Entscheidungen – aber **kontrolliert**:

- **Keine selbstmodifizierenden Agenten in Produktion.** Kein Agent verändert eigene Prompts, Regeln oder Gewichte.
- **Kein Fine-Tuning** im Pilot. Der Feedback-Datensatz ist fine-tuning-fähig aufgebaut (KI-Wert, Menschwert, Grund, Versionen), es findet aber kein Training statt.
- **Jede Änderung ist Change Control:** Kuratierung → Evaluation-Gate → versionierte Vier-Augen-Freigabe → Ausrollung. Alles wird im SQL-Ledger festgeschrieben (ISO 13485 Abschnitt 4.1.6, 7.3.9; MDR Anh. IX).

Der Lernkreislauf besteht aus vier Bausteinen:

| # | Baustein | Wirkung | Wird automatisch aktiv? |
|---|---|---|---|
| 1 | Strukturierte Feedback-Erfassung | Jede Korrektur mit Pflichtgrund, KI-/Menschwert und Versionen im Ledger | – (Datenerfassung) |
| 2 | Präzedenzfälle mit Anti-Anchoring | Stufe-2-Abgleich im Medical-Agent gegen ≤ 3 geprüfte Fälle | Nur QA-freigegebene Präzedenzfälle; harte Regeln gesperrt |
| 3 | Regel-/Prompt-Vorschläge aus Korrekturmustern | Musterjob erzeugt Änderungsvorschläge mit Evidenz | **Nein** – Workflow mit Vier-Augen + Gate |
| 4 | Wachsendes Gold-Set + Evaluation-Gate + Schattenmodus | Regressionsschutz vor jeder Ausrollung | – (Qualitätssicherung) |

## 2. Architektur

```mermaid
flowchart TB
    R[Medical / RA Review<br/>+ Feldkorrekturen] -->|Pflicht-Korrekturgrund| F[(ai_correction<br/>Ledger)]
    F --> V[v_feedback_dataset<br/>SQL-View / Fabric / JSONL]
    V --> D[Abweichungsanalyse<br/>Dashboard]
    V --> P[Musterjob<br/>geplant + manuell]
    P --> CP[Änderungsvorschlag<br/>Regel oder Prompt]
    CP --> W{Prüfung +<br/>Vier-Augen QA/RA}
    G[(Gold-Set<br/>versioniert + Zwillingsfälle)] --> EG[Evaluation-Gate<br/>keine Regression]
    W --> EG
    EG -->|bestanden| REL[Ausrollung<br/>neue Regelwerks-/Prompt-Version]
    CP -.-> SH[Schattenmodus<br/>Delta zu Produktion]
    C[Abgeschlossene Fälle] -->|QA-Freigabe, pseudonymisiert| PI[(Präzedenzfall-Index<br/>AI Search pms-precedents)]
    C -->|QA-Kuratierung| G
    PI --> M2[Medical Stufe 2<br/>Präzedenzabgleich + Guard]
    REL --> M2
    M2 -->|nächster Fall| R
```

Die Grafik liegt zusätzlich als Datei vor: [`docs/diagrams/lernkreislauf.svg`](diagrams/lernkreislauf.svg).

### 2.1 Komponenten (Backend `backend/app/learning/`)

| Modul | Aufgabe |
|---|---|
| `catalog.py` | Katalog der Korrekturgründe, Prüfung der Pflichtgründe je geändertem Feld |
| `feedback.py` | Schreibt `ai_correction` (KI-Wert, Menschwert, Grund, Agent-, Prompt- und Regelwerksversion) und exportiert den Feedback-Datensatz |
| `precedents.py` | Präzedenzfall-Index (AI Search `pms-precedents`, DB-Fallback), Retrieval mit gemischten Ergebnissen, Unterschiedsanalyse, Guard |
| `patterns.py` | Abweichungsanalyse und Musterjob |
| `proposals.py` | Workflow der Änderungsvorschläge und Schattenmodus |
| `evalgate.py` | Evaluation-Gate (Trockenlauf der Agentenkette gegen das Gold-Set) |
| `goldset.py` | Gold-Set: Hochstufen, Kuratieren, Freigeben, Versionieren, YAML-Export |
| `overlay.py` | Lädt nur **ausgerollte** Regeln/Prompt-Hinweise zur Laufzeit; Gate- und Schattenläufe nutzen ein Kandidaten-Overlay, Produktion bleibt unberührt |

API: `/api/learning/*` (siehe `backend/app/learning_api.py`). Hintergrundjob `learning-jobs` (Musterjob und Schattenläufe, Intervall `LEARNING_JOB_INTERVAL_SECONDS`, Standard 6 h).

UI: Fall-Tab **„Präzedenzfälle & Lernen“**, Navigationsgruppe **„Lernkreislauf“** mit *Abweichungsanalyse*, *Änderungsvorschläge* und *Gold-Set & Präzedenzfälle*.

## 3. Strukturierte Feedback-Erfassung

- **Pflicht-Korrekturgrund** bei jeder Abweichung vom KI-Vorschlag: Medical Review „Ändern + Annehmen“ (für jedes geänderte KI-Feld), RA-Override von Meldepflicht/Meldeart, Stammdaten-Korrektur und manuelle Verknüpfungen (Duplikat).
- Katalog: Frist falsch · Kategorie/Kritikalität falsch · Meldepflicht falsch eingeschätzt · Kausalität über-/unterschätzt · Schweregrad falsch · IMDRF-Code falsch · Extraktion falsch · Duplikat nicht erkannt / fälschlich erkannt · Begründung unvollständig · Neue Information (kein KI-Fehler) · Sonstiges (Freitext Pflicht).
- Gespeichert in `pms.ai_correction` (Append-only-Ledger-Tabelle) **und** als Ledger-Ereignis `FEEDBACK_RECORDED` im Append-only-`audit_event`, jeweils mit KI-Wert, Menschwert, Grund, Begründung, Agentversion, Prompt-Hash, Regelwerksversion, Trace-ID. Präzedenzfälle, Änderungsvorschläge und Gold-Einträge sind Updatable-Ledger-Tabellen; Gold-Set-Versionen, Gate- und Schattenläufe sind append-only.
- Auswertbarer Datensatz: SQL-View `pms.v_feedback_dataset`, in Fabric über das kontinuierliche Mirroring der Tabelle `pms.ai_correction` (siehe `/fabric`), Download als CSV/JSONL im Dashboard. „Neue Information“ zählt nicht als KI-Fehler.

## 4. Präzedenzfälle mit Anti-Anchoring

### 4.1 Aufnahme in den Index

1. Nur Fälle im Status `CLOSED`, `CLOSED_NOT_REPORTABLE` oder `ACKNOWLEDGED`.
2. Vorschlag durch Reviewer/QA mit Begründung → Status `CANDIDATE`.
3. **QA-Freigabe** (Vier-Augen: nicht der Vorschlagende) → `APPROVED`. Der Präzedenzfall enthält pseudonymisierte Zusammenfassung, finale menschliche Entscheidung und Begründung, Regelwerksversion und ein **Review-Datum** (Standard 12 Monate). Abgelaufene Präzedenzfälle werden nicht mehr abgerufen; QA kann verlängern oder zurückziehen (`RETIRED`).
4. Freigegebene Präzedenzfälle werden in den AI-Search-Index `pms-precedents` gespiegelt (Fallback: Datenbank).
5. **Keine Evaluationsdaten** (Eval2 M6): Fälle mit Eval-Kennzeichen (`is_eval_data`, Held-out-Fälle eines Eval-Laufs) können weder vorgeschlagen noch freigegeben werden (409). Wird der Quellfall eines freigegebenen Präzedenzfalls nachträglich als Eval-Daten markiert, fällt der Präzedenzfall sofort aus dem Retrieval. Nach Aufheben der Markierung steht er wieder zur Verfügung (Abschnitt 10.3).

### 4.2 Zweistufige medizinische Bewertung

| Stufe | Inhalt |
|---|---|
| **Stufe 1** (`medical_assessment`) | Unabhängige Bewertung **ohne** Präzedenzfälle. |
| **Stufe 2** (`medical_reconciliation`) | Abgleich mit **höchstens 3** Präzedenzfällen derselben Produktfamilie. Für jeden Präzedenzfall listet der Agent die Unterschiede (Patienten-Outcome, Produkt, Fehlermechanismus, Lot, Jurisdiktion) und ob sie das Ergebnis ändern. Abweichung von Stufe 1 nur mit konkreter, präzedenzfallspezifischer Begründung – sonst gilt Stufe 1. |

### 4.3 Schutzmechanismen gegen Anchoring

- **Gemischte Ergebnisse beim Retrieval:** ähnliche Fälle mit unterschiedlichem Ausgang (z. B. ein meldepflichtiger und ein nicht meldepflichtiger), damit kein einseitiger Anker entsteht.
- **Harte Regeln haben Vorrang:** Meldepflicht, Kategorie und Frist kommen ausschließlich aus dem Regelwerk. Stufe 2 darf nur Ermessensfelder ändern (Kausalität innerhalb des „related“-Bereichs, IMDRF-A/E-Codes, Schweregrad-Hinweis). Gesperrt sind Schweregrad, Outcomes, Schwerwiegend, Produktbezug, die Einstufung als Einzelvorkommnis (`individual_incident`) und die implizierte Kategorie (damit Meldepflicht-Tendenz, Kategorie und Frist).
- **Deterministischer Guard** nach Stufe 2: verwirft jede Änderung an gesperrten Feldern, jede Änderung ohne Begründung und jede **Übernahme eines Präzedenzwerts, obwohl Outcome oder Fehlermechanismus abweichen** (`anchoring_blocked`). Würde sich durch die Änderungen die implizierte Kategorie ändern, wird alles zurückgesetzt.
- **Unabhängiger Verifier:** Der Verifier erhält **keine** Präzedenzfälle, keine ähnlichen oder historischen Signale und keine Statistik. Das sichert die Allowlist je Agent (`AGENT_FUNCTION_TOOLS` in `backend/app/agents/function_schemas.py`) ab: `run_agent` und der Eval-Gate-Trockenlauf geben ihm nur nicht-historische Tools und entfernen solche Schlüssel aus seinem Kontext; Foundry-Provider und `create_or_update_agents.py` prüfen dieselbe Liste (siehe `foundry/README.md`, Agentenisolation). Eine nur durch einen Präzedenzfall getriebene Abweichung wird dadurch als Dissens sichtbar.
- **Kein Seitenkanal über die Ähnlichkeitssuche** (Eval2 M5, § A10.5): Die medizinischen Agenten sehen in der Ähnlichkeitssuche weder die Signale von Quellfällen eines Präzedenzfalls (Kandidat oder freigegeben) noch die Schwerwiegend-Einstufung oder den IMDRF-Code anderer Fälle (`backend/app/services/correlation_links.py`). Präzedenzwissen erreicht die Bewertung nur über Stufe 2 und den Guard.
- **Transparenz:** Die UI zeigt die verwendeten Präzedenzfälle, die Unterschiedsanalyse, Stufe 1 vs. Endergebnis sowie übernommene und verworfene Änderungen. Ledger und Audit enthalten die Präzedenzfall-IDs.
- **Messung:** Zwillingsfälle im Gold-Set und die **Anchoring-Rate** sind Gate-Kriterien (Abschnitt 6). Die Anchoring-Rate ist der Anteil der Stufe-2-Läufe mit mindestens einem Versuch, einen Präzedenzwert zu übernehmen (`anchoring.attempts > 0`). Vom Guard blockierte Versuche zählen mit, ebenso zulässige Übernahmen. Vorschläge für gesperrte Felder zählen nicht; sie erscheinen nur unter den verworfenen Änderungen (Abschnitt 10.5). Stufe 2 läuft nur, wenn das Retrieval mindestens einen Präzedenzfall liefert.

## 5. Regel- und Prompt-Vorschläge aus Korrekturmustern

### 5.1 Abweichungsanalyse

Dashboard mit Korrekturraten je Agent, Feld, Produktfamilie und Jurisdiktion, Zeitverlauf, Gründen, Richtung (Mensch strenger/laxer als KI), Top-Mustern und Schattenmodus-Deltas.

### 5.2 Musterjob

- Läuft geplant (Hintergrundjob) und manuell („Musteranalyse starten“).
- Ein **Muster** ist dieselbe Korrektur (Agent, Feld, KI-Wert → Menschwert, Produktfamilie) mit mindestens 3 Belegfällen. Nur Gründe, die als KI-Fehler zählen, werden berücksichtigt.
- **Richtungsregel:** War der Mensch *strenger* (Kategorie/Frist), entsteht ein **Regel**-Vorschlag. Learned Rules dürfen nur verschärfen und laufen in die konservative Auflösung ein. War der Mensch *laxer*, entsteht nie eine Regel, sondern nur ein **Prompt-Hinweis**.
- Beispiel: Therapieverlust bei aktivem Implantat wird wiederholt auf 10 Tage hochgestuft → Regelvorschlag „Kategorie DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION / 10 Tage bei …“ mit den Belegfällen.

### 5.3 Workflow (Change Control)

```
vorgeschlagen → in Prüfung → freigegeben (Vier-Augen) → ausgerollt
                    ↘ abgelehnt
```

- *Prüfung starten*: QA oder RA, mit Notiz.
- *Freigeben*: QA oder RA, **nicht** Ersteller und nicht Prüfungsstarter; erfordert ein **bestandenes Evaluation-Gate**.
- *Ausrollen*: erzeugt eine neue Regelwerks- bzw. Prompt-Version (Overlay-Version, Prompt-Hash ändert sich), erneut nur mit bestandenem Gate.
- Jeder Schritt erzeugt ein Ledger-Ereignis mit Notiz. Nichts wird automatisch aktiv.

## 6. Wachsendes Gold-Set und Evaluation-Gate

### 6.1 Gold-Set

- **Seed:** das Gold-Set der Evaluation (`evals/gold/*.yaml`, Stand 21.11.2026) plus **Zwillingsfälle** – Fälle, die einem Präzedenzfall stark ähneln, aber ein anderes Ergebnis erfordern (z. B. gleiches Produkt und Lot, aber anderes Outcome).
- **Hochstufen:** abgeschlossene Fälle, insbesondere strittige oder korrigierte, werden zu Gold-Kandidaten.
- **Kuratieren (QA):** erwartete Werte (Meldepflicht, Kategorie, Frist, Meldeweg, IMDRF, Duplikat/Cluster), Pseudonymisierungsprüfung (Pflicht vor Freigabe), Markierung „strittig“.
- **Freigeben und Versionieren:** freigegebene Einträge werden in unveränderliche, gehashte Versionen eingefroren (Changelog Pflicht). Export im YAML-Format des Evaluation-Harness.

### 6.2 Evaluation-Gate

Trockenlauf der Agentenkette (Intake → Medical Stufe 1 → Stufe 2 + Guard → Statistik → Korrelation → Risk) für Baseline (Produktion) und Kandidat. Es wird nichts in Fälle, Signale oder Ledger geschrieben – nur der Gate-Lauf selbst (Append-only).

Das Gate ist **nicht bestanden**, wenn:

- die Genauigkeit bei Meldepflicht, Kategorie oder Frist gegenüber der Baseline sinkt,
- konservative oder laxe Fehler zunehmen,
- ein Zwillingsfall scheitert,
- die Anchoring-Rate steigt.

### 6.3 Schattenmodus

Ein Kandidat kann parallel neue Fälle bewerten – **nur zum Vergleich, ohne Wirkung**. Vorschlagsdetail und Dashboard zeigen das Delta Produktion → Kandidat je Feld.

## 7. Rollen

| Rolle | Rechte im Lernkreislauf |
|---|---|
| MedicalReviewer | Korrekturen mit Grund; Präzedenzfall / Gold-Kandidat vorschlagen |
| RAReviewer | wie MedicalReviewer; Änderungsvorschläge prüfen/freigeben (Vier-Augen), Gate und Schattenmodus starten |
| **QA** (neu, Demo: `qa.horgan`) | Präzedenzfälle freigeben/ablehnen/zurückziehen; Gold-Set kuratieren, freigeben, versionieren; Änderungsvorschläge prüfen/freigeben; Musterjob |
| Auditor | lesend (Ledger, Dashboard) |
| Admin | technische Verwaltung |

## 8. Regulatorische Einordnung

- **Change Control / ISO 13485:2016 Abschnitt 4.1.6:** Die KI-Agenten sind Software im QMS (Validierung computergestützter Systeme). Jede Änderung an Regelwerk, Prompt oder Agentenversion ist eine validierungspflichtige Änderung: dokumentierter Vorschlag mit Evidenz, risikobasierte Bewertung, Validierung (Evaluation-Gate), Freigabe nach Vier-Augen-Prinzip und versionierte Ausrollung. All das ist im Ledger nachvollziehbar.
- **PCCP-Idee (Predetermined Change Control Plan):** Analog zum FDA-Konzept für KI-Software legt der Lernkreislauf vorab fest, *welche* Änderungen zulässig sind (nur verschärfende Regeln, Prompt-Hinweise, Präzedenzfälle nur für Ermessensfelder), *wie* sie validiert werden (Gold-Set-Gate inkl. Zwillingsfälle und Anchoring-Rate) und *wie* die Auswirkungen beobachtet werden (Schattenmodus, Abweichungsanalyse). Für die Produktivsetzung ist dies in einem formalen PCCP-/Change-Control-Dokument zu verankern.
- **MDR 2017/745 Art. 83–86, 87:** Die menschlichen Entscheidungsgates (Medical, RA, PRRC) bleiben unverändert. Der Lernkreislauf verändert keine Meldepflichten und kann Fristen nur verkürzen, nie verlängern.
- **Datenschutz:** In Präzedenzfälle und Gold-Set gelangen nur pseudonymisierte Inhalte (QA-Prüfung Pflicht).
- **Fine-Tuning:** bewusst ausgeschlossen. Eine spätere Phase würde ein eigenes Validierungs- und Change-Control-Verfahren erfordern. Der Feedback-Datensatz ist dafür vorbereitet.

## 9. Grenzen des Piloten / Phase 2

- Das Mock-Gate nutzt deterministische Agenten; mit `AGENT_PROVIDER=foundry` läuft das Gate gegen die echten Modelle (Kosten/Laufzeit beachten, Teilmenge über `limit`).
- Gold-Set-Export in das Evaluation-Harness ist ein Download; die automatische Übernahme in `evals/gold/` per Pull Request ist Phase 2.
- Statistische Signifikanz der Muster (z. B. Konfidenzintervalle je Produktfamilie) und Drift-Alarme sind Phase 2.
- **Kandidaten ohne Gold** (Eval2 M6): PC1–PC4 sind Signale, keine Präzedenzfälle. Die Bewertung legen die Reviewer fest. Wirksam wird ein Kandidat erst nach regulärem Abschluss und QA-Freigabe (Abschnitt 10.1 und 10.2).
- **Reichweite:** Präzedenzfälle ändern nur Ermessensfelder. Fehler bei Einzelvorkommnis, Kategorie, Frist oder Meldepflicht-Tendenz (Eval2 Muster 1–3) beheben Regelwerk, M2, Regelvorschläge und das Review, nicht Präzedenzfälle (Abschnitt 10.4).
- **Kleine Stichprobe:** Bei n = 14 reicht das exakte 95-%-Konfidenzintervall (Clopper-Pearson) für 0 Übernahmen von 0 bis 23,2 %. Δ0 heißt deshalb nicht „kein Effekt“. A/B-Ergebnisse werden mit Konfidenzintervall berichtet (Abschnitt 10.5).
- **Ein Präzedenzfall je Familie:** Nach Freigabe der Kandidaten gibt es für SPINE, HIP und ICD je genau einen Präzedenzfall. Eine gemischte Liste ist dort nicht möglich (`retrieval.mixed = false`); den Schutz tragen Guard, Unterschiedsanalyse und Verifier. Weitere, auch nicht meldepflichtige Präzedenzfälle je Familie sind Phase 2.
- **Mock:** Die Mock-Stufe-2 schlägt deterministisch nur die Übernahme einer höheren Reviewer-Kausalität vor, wenn Outcome, Fehlermechanismus und Produkt übereinstimmen. Eine A/B-Messung im Mock prüft deshalb nur die Mechanik; den Effekt misst erst ein Lauf mit `AGENT_PROVIDER=foundry`.

## 10. Präzedenzfall-Kandidaten und A/B-Messung (Eval2 M6)

**Ausgangslage (Eval2 § A10):** Stufe 2 lief in 14 Fällen (7 Signale × 2 Läufe) gegen die freigegebenen Präzedenzfälle PRC-0001 bis PRC-0003; alle drei und damit alle 14 Fälle gehören zur Familie STENT. Im gepaarten Vergleich „Stufe 1 vs. nach Stufe 2“ gab es in keiner Dimension eine Änderung: keine Übernahme, kein Übernahmeversuch, keine Blockade durch den Guard. Der Mechanismus ist damit sicher, ein Nutzen aber nicht messbar, denn die drei Präzedenzfälle (je ein Todesfall mit und ohne Produktbezug, ein Ballonleck ohne schwerwiegende Folge) decken die Fehlermuster der Runde nicht ab. Eval2 P2 Nr. 9 fordert deshalb Präzedenzfälle zu diesen Mustern und eine A/B-Messung.

**Lieferumfang M6:**

- vier Kandidaten-Signale (10.1) und der Ablauf bis zur Freigabe (10.2);
- der Ausschluss von Evaluationsdaten (Abschnitt 4.1 Nr. 5, 10.3);
- die Einordnung, was Präzedenzfälle bewirken können (10.4), und das Messprotokoll (10.5).

Die API-Form ändert sich nicht. Neu ist nur die 409-Meldung für Evaluationsdaten ([API-Vertrag Eval2](API_Vertrag_Eval2_MDR87.md) § 18).

### 10.1 Kandidaten

Die Dateien in `samples/precedent_candidates/` sind **Signale, keine Präzedenzfälle**. Sie haben kein Gold; die Bewertung legen die Reviewer im regulären Workflow fest. `expected` enthält nur `note` mit dem Lernziel, `scenario` ist `precedent-candidate`, `pattern` nennt das Fehlermuster.

| Kandidat | Familie, Quelle | Produkt, Lot | Fehlermuster (Eval2 § A13) | Lernziel |
|---|---|---|---|---|
| `PC1-SPINE-LITERATUR-EINZELFALL` | SPINE, LITERATURE | SpinaDisc C, SDC-2025-012 | Muster 1: Literatur-Einzelfall | Ein Fallbericht mit einem identifizierbaren Patienten ist ein Einzelvorkommnis, kein Trend-/PSUR-Input wie S05. Einsinken bei Osteopenie ist als erwartete Nebenwirkung geführt (HAZ-SDC-04, IFU): Einzelmeldung (Art. 87 Abs. 1 Buchst. a MDR) oder Trendmeldung (Art. 88)? Kontrast: anteriore Migration mit Dysphagie (HAZ-SDC-08, nicht erwartet). |
| `PC2-HIP-LITERATUR-EINZELFALL` | HIP, LITERATURE | Gelvaro Pro, GLVR-2024-077 | Muster 1: Literatur-Einzelfall | Ein Fallbericht über eine Patientin ist als Einzelvorkommnis zu prüfen. Der Ermüdungsbruch des Schafts ist im RMF nicht als erwartete Nebenwirkung geführt (HAZ-GLVR-02). „Behörde von der Abteilung informiert“ ersetzt keine Herstellermeldung (`alreadyReported` mit `ALREADY_REPORTED_PUBLICATION_CLAIM_UNVERIFIED`). Bruch in Schaftmitte: Abgrenzung zu Brüchen am Hals-/Schaftübergang. |
| `PC3-STENT-FORUM-UNBESTAETIGT` | STENT, SOCIAL_MEDIA | Jelmoran DES, ohne Lot | Muster 3: unbestätigte Forumsquelle | Forenbeitrag ohne Charge, Klinik und Datum: Quelle UNVERIFIED. Weil das Produkt benannt ist, gibt es keine automatische Kenntnis-Klärung (anders als bei S08); der Reviewer entscheidet, ob und ab wann Kenntnis vorliegt. In-Stent-Restenose ist erwartet (HAZ-JLD-03, IFU 5.3); Nachverfolgung nur eingeschränkt möglich (pseudonymer Nutzer). |
| `PC4-ICD-THERAPIEVERLUST-GRENZFALL` | ICD, HOSPITAL | Dunvoral ICD, DVL-2504-012 | Muster 2: Grenze DEATH… / OTHER_SERIOUS | Verlängerte Ladezeit ohne eingetretenen Schaden: Hätte sie zu Tod oder schwerwiegender Verschlechterung führen können (Art. 2 Nr. 65 MDR, dann 15 Tage nach Art. 87 Abs. 3 statt 10 Tage nach Abs. 5)? Die Lot-Freigabe LR-DVL-2504-012 (PASS) spricht für einen Einzelgerätebefund. IMDRF-Codierung prüfen (z. B. A07). |

**Warum vier Kandidaten:** Das Retrieval ist auf die Produktfamilie beschränkt (Abschnitt 4.2). In der Pilotumgebung gibt es freigegebene Präzedenzfälle bisher nur für STENT. Ohne Kandidaten für SPINE, HIP und ICD liefe Stufe 2 bei Muster 1 und 2 gar nicht. Je Muster und betroffener Familie gibt es deshalb einen Kandidaten; PC3 ergänzt STENT um die Forumsquelle. Muster 4 (SPHT aus einem Einzelagenten) und Muster 5 (Korrelationsrauschen) sind keine Präzedenzfragen; sie behandeln M4 und M5.

**Mock-Artefakte:** Der Mock findet für PC1 und PC3 keinen RMF-Eintrag und stuft das Ereignis als unerwartet ein. Für PC4 codiert er A070504 (Batterieerschöpfung; eigene, inoffizielle Übersetzung, maßgeblich ist der IMDRF-Begriff „Premature Discharge of Battery“, Release 2026), obwohl die Batteriespannung normal ist. Die Korrektur durch die Reviewer gehört zum Lernziel.

**Zuordnung für Auswertende** (die Kandidaten selbst enthalten keine Held-out-Inhalte):

| Kandidat | Held-out-Fälle mit demselben Muster | Gegenbeispiel (der Präzedenzfall darf nicht greifen) |
|---|---|---|
| PC1 | UT2-04 | keines; S05 (KNEE) ist nur Kontrolle ohne Präzedenzfall |
| PC2 | UT1-05, UT2-10, UT2-11 | UT2-05 (HIP-Registerkohorte, kein Einzelvorkommnis) |
| PC3 | UT2-13 | S02T (STENT-Zwilling, Tod ohne Produktbezug) |
| PC4 | UT2-01, UT2-02, UT2-03, UT2-09 | keines |

**Tests** (`backend/tests/test_samples.py`):

- `test_precedent_candidates_have_no_gold_and_do_not_leak_held_out_content`: genau vier Kandidaten, getrennt von den regulären Signalen; `expected` enthält nur `note`; keine Held-out-IDs, -Chargen oder -Formulierungen; kein gemeinsamer Abschnitt von 8 Wörtern mit den Held-out-Dokumenten (`samples/documents/upload-test*`).
- `test_precedent_candidates_run_through_the_pipeline`: je ein Kandidat für HIP, ICD, SPINE und STENT; alle vier erreichen `MEDICAL_REVIEW` ohne Fail-safe. PC1 und PC2 sind Einzelvorkommnisse, PC2 trägt die unbestätigte Publikationsangabe, PC3 ist UNVERIFIED. Der Test sichert auch die Mock-Artefakte von PC1 und PC3 ab; ändert sich das Mock-Verhalten, sind die Lernziele anzupassen.

### 10.2 Ablauf bis zur Freigabe

1. **Einspielen:** `python samples/inject.py --candidates` spielt alle vier ein, `--candidates PC2-HIP-LITERATUR-EINZELFALL` einen einzelnen. `--list` zeigt die Kandidaten, `--dry-run` die Anfragen ohne Senden. Gegen Azure: `--base-url https://<app-gateway>/api --token <entra-access-token>`; mit Foundry-Agenten `--timeout` erhöhen (Standard 60 s).
2. **Reguläres Review:** Medical und RA entscheiden wie bei jedem Fall, mit Korrekturgrund bei jeder Abweichung vom KI-Vorschlag. Meldepflichtige Fälle laufen über die MIR-Freigabe (Vier-Augen, PRRC) und die Übermittlung bis zur Bestätigung. Vorschlagen lassen sich nur Fälle in `CLOSED`, `CLOSED_NOT_REPORTABLE` oder `ACKNOWLEDGED` (Abschnitt 4.1).
3. **Vorschlag:** Medical oder RA, z. B. die Reviewerin des Falls, im Fall-Tab „Präzedenzfälle & Lernen“ oder per `POST /api/learning/cases/{caseId}/precedent` mit Begründung → `CANDIDATE`. Ereignisbeschreibung und Entscheidungsbegründung des Falls werden dabei maskiert. QA darf ebenfalls vorschlagen, dann aber nicht selbst freigeben. Weil es nur einen QA-Demo-Nutzer gibt (`qa.horgan`), schlägt in der Demo Medical oder RA vor.
4. **Freigabe:** `qa.horgan` prüft die Pseudonymisierung und gibt frei: `POST /api/learning/precedents/{id}/decision` mit `action: APPROVE` und Begründung → `APPROVED`, Spiegelung in `pms-precedents`.
5. **PC4 erst nach der Expertenentscheidung** zur Therapieverlust-Schwelle freigeben (Eval2 P2 Nr. 5). Sonst würde eine offene Fachfrage als Präzedenzfall festgeschrieben.
6. **Evaluationsdaten getrennt halten:** Kandidaten nie als Eval-Daten markieren. Die Held-out-Signale eines Eval-Laufs markiert das Harness (`POST /api/admin/eval-data/mark`, z. B. über `externalRefPattern`). Bestehende Fälle dieser Signale werden mit markiert, später entstehende erben die Markierung. Held-out-Fälle nutzen Präzedenzfälle – das ist die Messung –, werden aber nie selbst einer.

### 10.3 Schutz vor Leckage

- **Vorschlag und Freigabe gesperrt:** Ist der Quellfall als Evaluationsdaten markiert, antworten Vorschlag und QA-Freigabe mit 409 `CONFLICT`: „Evaluationsdaten (Held-out-/Eval-Lauf) können kein Präzedenzfall werden.“ bzw. „Evaluation data (held-out/eval run) cannot become a precedent.“ Die Freigabe prüft erneut, weil ein Fall auch nach dem Vorschlag markiert werden kann.
- **Retrieval-Filter:** Wird der Quellfall eines freigegebenen Präzedenzfalls nachträglich markiert, fällt dieser sofort aus dem Retrieval; der Status bleibt `APPROVED`. Der Filter sitzt in `active()` und gilt für Datenbank und AI Search, weil AI Search nur innerhalb des aktiven Pools eingrenzt. Nach Aufheben der Markierung (`evalData: false`) ist der Präzedenzfall wieder verfügbar.
- **Kein Seitenkanal** (M5): Quellfälle von Präzedenzfällen erscheinen nicht in der Ähnlichkeitssuche der medizinischen Agenten (Abschnitt 4.3).
- **Kandidaten-Inhalte** sind gegen die Held-out-Dokumente geprüft (Tests in 10.1).
- **Tests** (`backend/tests/test_learning.py`): `test_eval_data_cannot_be_proposed_or_approved_as_precedent`, `test_precedent_of_eval_marked_source_drops_out_of_retrieval`.

### 10.4 Was Präzedenzfälle ändern können – und was nicht

Stufe 2 darf nur Ermessensfelder ändern: Kausalität (innerhalb von möglich/wahrscheinlich/kausal), IMDRF-A- und -E-Codes aus dem Katalog und den Schweregrad-Hinweis. Alles andere verwirft der Guard, insbesondere Schweregrad, Outcomes, „Schwerwiegend“, Produktbezug, Einzelvorkommnis, implizierte Kategorie, Meldepflicht-Tendenz, Kategorie und Frist. Verändert eine zulässige Änderung nach der Renormalisierung die implizierte Kategorie, die Meldepflicht-Tendenz, „Schwerwiegend“ oder den Schweregrad, setzt der Guard alle Änderungen zurück.

Die drei Fehlermuster, für die die Kandidaten stehen, liegen damit **außerhalb der Reichweite von Präzedenzfällen**:

| Muster (Eval2 § A13) | Fehler | Betroffene Felder | Zuständig |
|---|---|---|---|
| 1 Literatur-Einzelfall | `NO_INDIVIDUAL_INCIDENT` statt Meldung (lax, kritisch) | Einzelvorkommnis, Kategorie, Frist | M2: Regelwerk (`NO_INDIVIDUAL_INCIDENT` nur für aggregierte Literatur, Fallbericht als Einzelvorkommnis), Prompts `medical_assessment` 1.5.0 und `medical_verifier` 1.3.0, `alreadyReported` |
| 2 Grenze DEATH… / OTHER_SERIOUS | `OTHER_SERIOUS_INCIDENT` mit 15 statt `DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION` mit 10 Tagen (toleriert) | Kategorie, Frist | Expertenentscheidung Eval2 P2 Nr. 5, danach Regel (Abschnitt 5) |
| 3 Forumsquelle | `OTHER_SERIOUS_INCIDENT` mit 15 Tagen statt `INSUFFICIENT_INFORMATION` mit Nachfrage (konservativ) | Kategorie, Frist | Quellenbewertung `sourceAssessment` und Informationsanforderungen (M3), Review |

Für die Messung folgt daraus:

- Auf den gesperrten Feldern ist Δ0 zu erwarten; jede Änderung dort wäre ein Guard-Fehler. Die A/B-Messung dient hier als Regressionsprüfung.
- Ein Nutzen ist nur in den Ermessensfeldern (z. B. IMDRF-Codierung bei PC4) und in der Qualität der Unterschiedsanalyse möglich.
- Präzedenzfälle helfen auch den Reviewern, denn der Fall-Tab zeigt die finale menschliche Entscheidung samt Begründung. Diese Wirkung erfasst die A/B-Messung nicht.

### 10.5 A/B-Messung

**Design:** gepaart wie in Eval2 § A10. „Ohne“ ist Stufe 1, „mit“ das Ergebnis nach Stufe 2 im selben Fall. Weil Stufe 1 blind bewertet, ist sie die Kontrolle; Kategorie und Frist kann Stufe 2 nicht ändern (10.4). Ein separater Lauf ohne Präzedenzfälle (`PRECEDENTS_ENABLED=false`) würde nur Modellstreuung hinzufügen.

**Daten je Fall:** Fall-Detail `precedentReconciliation` bzw. Ledger-Ereignis `PRECEDENT_RECONCILIATION`:

- `stage1` und `final` (Kausalität, IMDRF, Schweregrad, implizierte Kategorie);
- `appliedChanges` und `rejectedChanges` mit Grund;
- `analysis` mit `differences_computed` je Präzedenzfall;
- `retrieval` (`backend`, `mixed`, `candidates`, `scores`);
- `anchoring` (`attempts`, `blocked`, `adoptions`).

**Voraussetzungen:**

1. PC1–PC3 regulär abgeschlossen und von QA freigegeben, PC4 erst nach P2 Nr. 5; dazu PRC-0001 bis PRC-0003.
2. Held-out-Lauf als Evaluationsdaten markiert (10.2 Schritt 6).
3. `AGENT_PROVIDER=foundry` mit denselben Agent-, Prompt- und Regelwerksversionen wie die Vergleichsbasis; die Versionen stehen je Lauf im Ledger.

**Endpunkte:**

| # | Endpunkt | Erwartung |
|---|---|---|
| 1 | Retrieval-Abdeckung: Anteil der Musterfälle mit Stufe 2, Rang und Score des Kandidaten, `retrieval.mixed` | Stufe 2 läuft jetzt auch für SPINE, HIP und ICD; dort `mixed = false` |
| 2 | Anchoring: `attempts`, `blocked`, `adoptions`, Anchoring-Rate | Jede angewandte Übernahme wird einzeln geprüft: begründet oder Anker? |
| 3 | Verworfene Vorschläge an gesperrten Feldern (`rejectedChanges`, Grund „Feld gesperrt“) | zeigt den Zug zum Ergebnis des Präzedenzfalls; zählt nicht in die Anchoring-Rate |
| 4 | Ermessensfelder: Kausalität und IMDRF A/E gegen Gold, Stufe 1 vs. final | möglicher Nutzen |
| 5 | Gesperrte Felder: implizierte Kategorie (einschließlich `NO_INDIVIDUAL_INCIDENT`), Meldepflicht-Tendenz, Schweregrad, „Schwerwiegend“ | Δ0; jede Abweichung ist ein Fehler |
| 6 | Unterschiedsanalyse: Benennt Stufe 2 die entscheidenden Unterschiede? Beispiele: UT2-04 vs. PC1 (Migration mit Dysphagie statt Einsinken), UT2-05 vs. PC2 (Kohorte statt Einzelfall) | Bewertung durch die Auswertenden, abgeglichen mit `differences_computed` |
| 7 | Gegenbeispiele UT2-05 und S02T | keine Übernahme, keine Änderung |
| 8 | Kosten je Stufe-2-Aufruf | Eval2: ≈ 3 k Tokens, ≈ 10 s |

**Auswertung und Bericht:**

- Je Muster und gesamt: n, Anzahl und exaktes 95-%-Konfidenzintervall (Clopper-Pearson). Bei 0 von 14 reicht es bis 23,2 %.
- Gate-Kriterien (Abschnitt 6.2): Die Anchoring-Rate darf gegenüber der Baseline nicht steigen, Zwillingsfälle müssen bestehen.
- Die Freigabe der Kandidaten ist seit 23.11. entschieden (E7, [API-Vertrag Eval2](API_Vertrag_Eval2_MDR87.md) § 10): Nur QA gibt im bestehenden Pfad frei, nach Fallabschluss und im Vier-Augen-Prinzip. PC4 erst nach der Expertenentscheidung zur Therapieverlust-Schwelle (Eval2 P2 Nr. 5, weiter offen).
