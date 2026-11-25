# Marktbeobachtung: FSN-Abruf, EUDAMED-Stammdatenabgleich und Literatur-Monitoring

Dieses Dokument beschreibt drei zusätzliche PMS-Datenquellen (MDR Art. 83/84, Anhang III). Sie liegen als eigenständige
Module in `backend/app/connectors/`. Die gemeinsamen Dateien erhalten nur Registrierungs-Hooks.

| Funktion | Quelle | Ergebnis im Pilot |
|---|---|---|
| **FSN-Abruf** | BfArM (DE), HPRA (IE), MHRA (GB/NI), ANSM (FR) | FSN-Signale. Eigenes Produkt → Vigilanz/FSCA-Workflow. Wettbewerber/ähnlich → Übertragbarkeitsprüfung. Sonstiges → gefiltert, aber protokolliert |
| **EUDAMED-Stammdatenabgleich** | Offizielle EUDAMED Public Data API (`/actors`, `/udi`) | Delta-Prüfpunkte gegen die lokalen Stammdaten. Es wird nichts stillschweigend überschrieben |
| **Literatur-Monitoring** (Agent `pms-literature-screening`) | PubMed, Europe PMC, Crossref, ClinicalTrials.gov v2, openFDA | Kontinuierlicher Hintergrundlauf. Treffer werden je nach Klassifikation und Konfidenz automatisch importiert oder manuell gescreent. Zusätzlich gibt es eine optionale Live-Recherche |

## Architektur

```mermaid
flowchart LR
  subgraph Job["Container Apps Jobs (Cron)"]
    J1[caj-pms-fsn-fetch<br/>täglich]
    J2[caj-pms-masterdata-sync<br/>wöchentlich]
    J3[caj-pms-literature-watch<br/>stündlich, Kadenz je Quelle]
  end
  UI[Web-App: Jetzt abrufen / Jetzt suchen / Live-Recherche] --> API
  J1 & J2 & J3 --> F[app.jobs.connector_fetch]
  API[FastAPI /api/fsn, /api/masterdata, /api/literature] --> S
  F --> S[Connector-Services]
  S --> P[PoliteClient<br/>robots.txt, Rate-Limit je Host, User-Agent]
  P --> X[(Behörden / EUDAMED-API / Literatur-APIs)]
  S --> N[Normalisierung + Matching gegen Stammdaten]
  N --> DB[(fsn_notice, masterdata_delta, literature_hit,<br/>connector_run, connector_cursor, Quelldokumente)]
  S --> L[(Ledger audit_event)]
  N -->|OWN_PRODUCT / CASE_REPORT_OWN_DEVICE| PIPE[normale Signal-Pipeline<br/>Agenten 1–6]
  S --> LA[Agent pms-literature-screening<br/>Function Tools]
```

- **Inkrementell:** Je Quelle (und beim Literatur-Monitoring je Quelle und Suchprofil) speichert `connector_cursor` den
  zuletzt gesehenen Stand. Gesucht wird nur ab diesem Stand. Beim ersten Lauf gelten `FSN_INITIAL_LOOKBACK_DAYS` und
  `LITERATURE_INITIAL_LOOKBACK_DAYS`.
- **Audit:** Jeder Lauf erzeugt einen `connector_run` (Statistik, Fehler, Auslöser SCHEDULE/MANUAL/LIVE) und ein
  Ledger-Ereignis. Ebenso ins Ledger gehen jede Klassifikation, jeder Import, jede Review-Entscheidung, jede
  Delta-Übernahme oder -Ablehnung und jede Profiländerung.
- **Originaldokumente:** HTML- oder PDF-Seiten der Behörden, Abstracts und Open-Access-Volltexte werden als
  Quelldokument gespeichert und in der UI angezeigt (PDF im Viewer, HTML in einer Sandbox).
- **Fixtures** in `backend/tests/fixtures/connectors/` dienen ausschließlich Tests. Im Betrieb ruft das System immer live
  die APIs ab. Es gibt keinen Upload-Mechanismus.

## FSN-Abruf

| Behörde | Zugriff | Dokument | Nutzungsbedingungen |
|---|---|---|---|
| MHRA | gov.uk Search API `api/search.json?filter_format=medical_safety_alert` und Content API für die wöchentlichen Seiten „Field Safety Notices: …“ | Nur Link. Der Hersteller-PDF-Host (filecamp) ist per robots.txt gesperrt | Open Government Licence v3.0 mit Quellenangabe „Contains public sector information licensed under the Open Government Licence v3.0.“ |
| BfArM | HTML-Liste `SharedDocs/Kundeninfos` mit Detailseite und Hersteller-PDF | PDF | © BfArM; robots.txt liefert 404 (keine Einschränkung). Nur zur internen Nutzung, nicht weiterveröffentlichen |
| HPRA | Monatliche FSN-Listen (HTML) und PDFs auf `assets.hpra.ie` | PDF | Vervielfältigung und Weitergabe nur mit schriftlicher Erlaubnis der HPRA; PSI-Nachnutzung nur auf Antrag (CC BY 4.0 bei Genehmigung). robots.txt erlaubt den Abruf, das ist keine Lizenz |
| ANSM | Liste „Informations de sécurité – dispositifs médicaux“ mit Detailseite und PDF | PDF | Weiterverwendung nach CRPA (L. 321-1 ff., L. 322-1): unverändert, Sinn nicht entstellt, Quelle und Datum der letzten Aktualisierung angeben; ANSM-Logo und Dokumente Dritter (z. B. Herstellerbriefe) ausgenommen |

**Normalisierung:** Jede FSN wird auf ein einheitliches Schema gebracht: Behörde, Behördenreferenz, Hersteller,
Produkt/Handelsname, Modell/REF, Lose/UDI und Maßnahmenart (RECALL, IFU_CHANGE, SOFTWARE_UPDATE, ADVISORY, OTHER).
Hinzu kommen Problem und Risiko, ob Implantate betroffen sind, die geforderten Maßnahmen, die Antwortfrist, das
Veröffentlichungsdatum und die URL. Die Felder werden zuerst regelbasiert extrahiert. Fehlen Felder, kommt die bestehende
LLM-/CU-Extraktion zum Einsatz.

**Matching** gegen die Stammdaten (Hersteller, Handelsnamen, UDI-DI, Lose, EMDN/Gerätefamilie):

- `OWN_PRODUCT` → das System legt ein Signal an. Es durchläuft den normalen Vigilanz/FSCA-Workflow.
- `COMPETITOR_SIMILAR` (gleiche EMDN oder Gerätefamilie) → Übertragbarkeitsprüfung. Es entsteht ein Review-Item, kein
  Vorkommnis.
- `IRRELEVANT` → wird gefiltert, bleibt aber im Eingang sichtbar („Gefilterte anzeigen“).
- **Dubletten** über Behörden hinweg (z. B. dieselbe Sicherheitsinformation bei BfArM und HPRA) werden über Hersteller, Produkt, Referenz und
  Ähnlichkeit erkannt und als `DUPLICATE` mit dem Original verknüpft.

## EUDAMED-Stammdatenabgleich

- Grundlage ist ausschließlich die **offizielle Public Data API** `https://api.datalake.sante.service.ec.europa.eu/eudamed`
  (GET, `api-version=v1.0`, keine Authentifizierung). Die EUDAMED-Website lehnt automatisierte Zugriffe ab (HTTP 429,
  Verweis auf die API).
- Die API liefert **keine FSN- oder Vigilanzdaten** und **keine Zertifikate**. Die Zertifikatsgültigkeit für die
  Prüfung nach Art. 120 MDR (Legacy-Produkte) wird deshalb gegen die lokalen Stammdaten geprüft und im Lauf vermerkt.
- `/udi` antwortet auf der Produktiv-API derzeit mit HTTP 404. In diesem Fall fällt der Abgleich auf die Test-API
  `tst-api…` zurück. Der Lauf erhält dann den Status `PARTIAL` und einen Hinweis.
- Unbekannte Query-Parameter führen zu HTTP 400. Das gilt als Fehler, nicht als „keine Daten“.
- **Personenbezogene Daten** (PRRC-Namen, E-Mails, Telefonnummern) werden vor dem Speichern entfernt (`strip_pii`).
- Abweichungen bei Status, Risikoklasse, Handelsname, Zertifikat oder Legacy-Status werden zu `masterdata_delta`
  (OPEN → ACCEPTED/REJECTED/RESOLVED). Erst eine Übernahme durch Admin oder RA ändert die lokalen Stammdaten.
- Der Abgleich liest nur öffentliche Stammdaten. Akteurs- und Produktregistrierung, Zertifikate und den M2M-Zugang für
  Meldungen beschreibt [EUDAMED registration and certificates](implementation/eudamed-registration.md) (englisch).

## Literatur-Monitoring (Agent `pms-literature-screening`)

**Primärer Modus: kontinuierlicher Hintergrundlauf.** Der Job `caj-pms-literature-watch` läuft standardmäßig stündlich
(`LITERATURE_FETCH_CRON`). Jede Quelle hat eine eigene Kadenz und wird nur abgefragt, wenn sie fällig ist.

| Quelle | API | Standard-Kadenz | Rate-Limit (Client) | Bedingungen / Attribution |
|---|---|---|---|---|
| PubMed | NCBI E-utilities `esearch`/`efetch` mit `tool` und `email`, `api_key` optional | 60 min (`LITERATURE_CADENCE_PUBMED`) | 3/s, mit `NCBI_API_KEY` 10/s | NLM-Nutzungsbedingungen. Quelle: PubMed, U.S. National Library of Medicine |
| Europe PMC | REST `search`, `fullTextXML` (nur Open Access) | 60 min | 2/s | EMBL-EBI. Volltexte unterliegen der jeweiligen Artikellizenz |
| Crossref | REST `works` (Metadaten, DOI) | 240 min | 5/s, „polite pool“ per `mailto` | Metadaten unter CC0 |
| ClinicalTrials.gov | API v2 `studies` (Ergebnisse, TERMINATED/SUSPENDED) | 360 min | ca. 50/min | Quelle: ClinicalTrials.gov (NLM) |
| openFDA | `device/event` (MAUDE), `device/recall` | 360 min | 2/s, `OPENFDA_API_KEY` optional | CC0. Meldungen belegen keinen Kausalzusammenhang |

- **Suchprofile** je Produkt werden aus den Stammdaten erzeugt: Gerätetyp/EMDN, Handelsnamen, Hersteller, Synonyme
  und Gefährdungsbegriffe aus der Risikomanagementakte (z. B. *stent thrombosis*, *battery depletion*, *valve migration*,
  *stem fracture*, *tibial debonding*, *disc migration*). Admins können sie unter „Literatur-Monitoring → Suchprofile“
  bearbeiten. Jede Änderung erzeugt eine neue Version mit Änderungsnotiz im Ledger.
- **Agent:** Ein Prompt-Agent mit Function Tools (`search_pubmed`, `search_europepmc`, `fetch_fulltext`,
  `lookup_device` …). Er kann seine Suche selbst iterativ verfeinern. Modell und Reasoning stellt man über
  `AGENT_MODEL_LITERATURE` (Standard `gpt-6.1-terra`) und `AGENT_REASONING_LITERATURE` (Standard `medium`) ein.
  `gpt-6.2-astra` eignet sich nicht, weil es kein Tool Calling unterstützt. Lokal und in CI kommt der Mock-Provider zum
  Einsatz.
- **Klassifikation** (Titel, Abstract, Open-Access-Volltext) mit Begründung, Zitaten und Konfidenz:
  - `CASE_REPORT_OWN_DEVICE` → das System importiert den Treffer als Signal der Quelle LITERATURE in die normale Pipeline.
  - `SAFETY_SIGNAL_DEVICE_CLASS` → Trend/PSUR, Übertragbarkeitsprüfung.
  - `STATE_OF_THE_ART` → PSUR/CER.
  - `IRRELEVANT` → gefiltert.
  - Liegt die Konfidenz unter `LITERATURE_CONFIDENCE_THRESHOLD` (0,75) oder ist der Agent unsicher, landet der Treffer
    in der **manuellen Screening-Queue** und wird nicht automatisch importiert.
- **Deduplizierung** über DOI, PMID, PMCID, NCT oder MAUDE-ID sowie Titel-Fingerprint, quellenübergreifend (`also_in`).
  Gegen bestehende Signale und Dokumente wird ebenfalls geprüft. Treffer lassen sich mit Fällen verknüpfen.
- **Status in der UI:** „Hintergrundlauf je Quelle“ zeigt Kadenz, letzten Lauf, Läufe, Treffer und Fehler der letzten
  24 h, den letzten Erfolg und den nächsten fälligen Lauf.
- **Optionale Live-Recherche** (`/literature/live`, auch über „Literatur zu diesem Fall suchen“ in der Fallansicht): Das
  System sucht in Echtzeit, der Agent screent die Treffer sofort. Mit einem Klick lassen sie sich als Signal importieren
  oder mit dem Fall verknüpfen.

## Betrieb

| Variable | Standard | Zweck |
|---|---|---|
| `FSN_FETCH_CRON` / `MASTERDATA_SYNC_CRON` / `LITERATURE_FETCH_CRON` | `30 5 * * *` / `0 4 * * 1` / `7 * * * *` | Cron der drei Container-Apps-Jobs (azd-Parameter) |
| `LITERATURE_CADENCE_<QUELLE>` | siehe oben | Mindestabstand je Quelle in Minuten |
| `FSN_AUTHORITIES`, `LITERATURE_SOURCES` | alle | aktive Quellen |
| `FSN_INITIAL_LOOKBACK_DAYS`, `LITERATURE_INITIAL_LOOKBACK_DAYS` | 60 / 180 | Zeitfenster beim ersten Lauf |
| `LITERATURE_CONFIDENCE_THRESHOLD` | 0.75 | Schwelle für den Auto-Import |
| `OWN_MANUFACTURER_SRN` | `IE-MF-000012345` (fiktiv) | eigene SRN für den EUDAMED-Abgleich |
| `CONNECTOR_CONTACT_EMAIL`, `CONNECTOR_USER_AGENT` | Pilot-Adresse | Kontaktangabe in User-Agent, Crossref `mailto` und NCBI `email` |
| `NCBI_API_KEY`, `OPENFDA_API_KEY` | – | optional, für höhere Rate-Limits (als Secret setzen) |
| `CONNECTOR_RESPECT_ROBOTS` | `true` | robots.txt beachten |
| `CONNECTOR_SCHEDULER_ENABLED`, `CONNECTOR_SCHEDULER_TICK_SECONDS` | `false`, 300 | Hintergrundlauf im Backend-Prozess, nur lokal oder für Demos. In Azure übernehmen das die Jobs |

**Manuelle Läufe:** Admins nutzen in der UI „Jetzt abrufen“ (FSN), „EUDAMED-Abgleich jetzt“ und „Jetzt suchen“
(Literatur). Auf der Kommandozeile:

```bash
cd backend
python -m app.jobs.connector_fetch --kind fsn          # fsn | masterdata | literature
python scripts/connectors_live_smoke.py                # Live-Smoke-Test ohne DB-Schreibzugriff (nicht in CI)
```

### Egress aus Azure Container Apps

Das ACA-Subnetz hat eine NSG nur mit einer Inbound-Regel. Ein NAT-Gateway oder eine Firewall gibt es nicht, der
Standard-Outbound-Zugang ins Internet funktioniert also. Wird später eine Azure Firewall oder ein NAT mit Allowlist
eingeführt, müssen folgende FQDNs per HTTPS (443) erlaubt sein:

| Zweck | FQDNs |
|---|---|
| MHRA | `www.gov.uk`, `assets.publishing.service.gov.uk` |
| BfArM | `www.bfarm.de` |
| HPRA | `www.hpra.ie`, `assets.hpra.ie` |
| ANSM | `ansm.sante.fr` |
| EUDAMED | `api.datalake.sante.service.ec.europa.eu`, `tst-api.datalake.sante.service.ec.europa.eu` |
| Literatur | `eutils.ncbi.nlm.nih.gov`, `www.ebi.ac.uk`, `api.crossref.org`, `clinicaltrials.gov`, `api.fda.gov` |
| Hersteller-PDFs | wechselnde Hosts aus den FSN-Seiten. Bei strikter Allowlist landen diese Dokumente als „nur Link“ |

Die ausgehenden IPs von Container Apps (Consumption) sind nicht statisch. Brauchen Behörden eine IP-Allowlist, ist ein
NAT-Gateway mit statischer IP nötig. Derzeit verlangt das keine der Quellen.

### Live-Status (Smoke-Test vom 20.11.2026)

Alle 11 Endpunkte sind erreichbar:

- **FSN:** MHRA 120, BfArM 20, HPRA 44 und ANSM 19 Einträge in 60 Tagen. Die PDFs von BfArM, HPRA und ANSM werden
  geladen, bei MHRA bleibt es beim Link.
- **EUDAMED:** `/actors` antwortet über die Produktiv-API, `/udi` über den Fallback auf die Test-API.
- **Literatur:** PubMed, Europe PMC, Crossref, ClinicalTrials.gov und openFDA liefern Treffer.
