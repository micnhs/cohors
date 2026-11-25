# Technische Dokumentation & Produktdatenbank (Testkorpus)

> **Fiktiv – nur für Demo/Test.** Alle Dokumente, Messwerte, Lieferanten, Studien und Personen sind frei erfunden
> (Hersteller *Example Cardio-Ortho Ltd*, SRN IE-MF-000012345, Benannte Stelle 9901). Es wurden keine
> realen Herstellerdaten übernommen; reale Quellen dienten nur als Vorlage für Gliederung, Prüftiefe und typische
> Wertebereiche (siehe [Recherche-Quellen](#recherche-quellen)).

Der Korpus bildet je Seed-Produkt eine technische Dokumentation nach MDR Anhang II/III nach – in Tiefe und Aufbau
vergleichbar einem FDA-SSED bzw. EU-SSCP. Er speist drei Dinge:

1. **PDFs** (mit Textebene) unter `<produkt>/` – für Reviewer, Dokumentsuche und AI Search.
2. **Produktdatenbank** (SQL, additive Tabellen) – strukturierte Daten derselben Inhalte für API, UI und Agenten.
3. **Technische Korrelation** – Correlation Agent und Risk-Criticality Agent prüfen eingehende Signale gegen
   Spezifikation, Designverifizierung, Chargen-QA, Stückliste (bis auf Komponenten-/Lieferantenlos) und Risikomanagementakte.

## Produkte

| Code | Produkt | Ordner | Typische Normen der Designverifizierung |
|---|---|---|---|
| JLD | Jelmoran DES (Koronarstent, Sirolimus/PLGA) | `jelmoran-des/` | ISO 25539-2, FDA Non-Clinical Guidance Stents, ISO 10993 |
| AVTX | AortaValve TX (TAVI, Nitinol/Perikard) | `aortavalve-tx/` | ISO 5840-1/-3, ISO 10993 |
| DVL | Dunvoral ICD (inkl. Legacy-MDD-Variante) | `dunvoral-icd/` | ISO 14708-1/-6, ISO 27185, ISO 27186, IEC 62304 |
| GLVR | Gelvaro Pro (Hüftschaft/Kopf/Pfanne/Inlay) | `gelvaro-pro/` | ISO 7206-4/-6/-10, ISO 7206-2, ISO 13779 (HA) |
| LRV | Lorvinta (Knieendoprothese) | `lorvinta/` | ISO 14243-1/-3, ASTM F1800, ASTM F1223, ASTM F2083 |
| SDC | SpinaDisc-C (zervikale Bandscheibenprothese) | `spinadisc-c/` | ISO 18192-1, ASTM F2346, ASTM F2423, ASTM F1717 |

Dokumentnummern je Produkt: `TD-<Code>-01` Spezifikation · `-02` Designverifizierung · `-03` Risikomanagement ·
`-04` PMS/PMCF-Plan · `-05` IFU-Auszug · `-06` Konstruktionsbeschreibung mit Stückliste und Schemazeichnungen ·
`LR-<Los>` Chargenprüf-/Freigabeprotokoll.

## Dokumente

| Dokument | Produkt | Los | Zweck | Bezug zu Testsignalen |
|---|---|---|---|---|
| `aortavalve-tx/LR-AVTX-2025-031_Chargenfreigabe.pdf` | AortaValve TX | AVTX-2025-031 | Chargenprüf-/Freigabeprotokoll mit Messwerten, Grenzwerten, Komponentenlosen, Abweichungen | S01 – Klappenthrombose (Attribution DESIGN) |
| `aortavalve-tx/LR-AVTX-2025-047_Chargenfreigabe.pdf` | AortaValve TX | AVTX-2025-047 | Chargenprüf-/Freigabeprotokoll mit Messwerten, Grenzwerten, Komponentenlosen, Abweichungen | – (Referenzlos ohne Auffälligkeit) |
| `aortavalve-tx/LR-AVTX-2025-058_Chargenfreigabe.pdf` | AortaValve TX | AVTX-2025-058 | Chargenprüf-/Freigabeprotokoll mit Messwerten, Grenzwerten, Komponentenlosen, Abweichungen | S10b (NI), upload-test-2 Nr. 08 – Migration |
| `aortavalve-tx/TD-AVTX-01_Technische_Spezifikation.pdf` | AortaValve TX | – | Produktdatenblatt: Aufbau, Werkstoffe, Abmessungen, Varianten/REF, Zweckbestimmung, Kontraindikationen, Haltbarkeit, klinische Daten | S01, S10b |
| `aortavalve-tx/TD-AVTX-02_Design-Verifizierungsbericht.pdf` | AortaValve TX | – | Designverifizierung: Prüfmethode, Norm, n, Akzeptanzkriterium, Min/Mittel/Max/SD, Ergebnis; Biokompatibilität ISO 10993; Sterilisation/Haltbarkeit | S01, S10b |
| `aortavalve-tx/TD-AVTX-03_Risikomanagement-Auszug.pdf` | AortaValve TX | – | Risikomanagement-Auszug ISO 14971: Gefährdungen, IMDRF-Codes, S/P, Maßnahmen, Raten | S01, S10b |
| `aortavalve-tx/TD-AVTX-04_PMS-PMCF-Plan-Auszug.pdf` | AortaValve TX | – | PMS-/PMCF-Plan-Auszug: Datenquellen, Schwellenwerte, Trendmethodik | S01, S10b |
| `aortavalve-tx/TD-AVTX-05_IFU-Auszug.pdf` | AortaValve TX | – | Gebrauchsanweisungs-Auszug: Warnhinweise, Kontraindikationen, Nebenwirkungen | S01, S10b |
| `aortavalve-tx/TD-AVTX-06_Konstruktion-Stueckliste.pdf` | AortaValve TX | – | Konstruktionsbeschreibung: Stückliste/Komponentenbaum, Montage-/Fügeschritte, Schnittstellen, Schemazeichnungen, Matrix Komponente↔Gefährdung↔Test | S01, S10b |
| `dunvoral-icd/LR-DVL-1910-005_Chargenfreigabe.pdf` | Dunvoral ICD (MDD legacy) | DVL-1910-005 | Chargenprüf-/Freigabeprotokoll mit Messwerten, Grenzwerten, Komponentenlosen, Abweichungen | S13, upload-test-2 Nr. 09 (Legacy MDD) |
| `dunvoral-icd/LR-DVL-2504-012_Chargenfreigabe.pdf` | Dunvoral ICD | DVL-2504-012 | Chargenprüf-/Freigabeprotokoll mit Messwerten, Grenzwerten, Komponentenlosen, Abweichungen | – (Referenzlos ohne Auffälligkeit) |
| `dunvoral-icd/LR-DVL-2505-033_Chargenfreigabe.pdf` | Dunvoral ICD | DVL-2505-033 | Chargenprüf-/Freigabeprotokoll mit Messwerten, Grenzwerten, Komponentenlosen, Abweichungen | S03a–c (SPHT-Cluster Batterieerschöpfung) |
| `dunvoral-icd/LR-DVL-2507-018_Chargenfreigabe.pdf` | Dunvoral ICD | DVL-2507-018 | Chargenprüf-/Freigabeprotokoll mit Messwerten, Grenzwerten, Komponentenlosen, Abweichungen | upload-test-2 Nr. 01–03 (SPHT-Cluster), Nr. 07 (Wettbewerber-FSN) |
| `dunvoral-icd/TD-DVL-01_Technische_Spezifikation.pdf` | Dunvoral ICD | – | Produktdatenblatt: Aufbau, Werkstoffe, Abmessungen, Varianten/REF, Zweckbestimmung, Kontraindikationen, Haltbarkeit, klinische Daten | S03a–c, S13 |
| `dunvoral-icd/TD-DVL-02_Design-Verifizierungsbericht.pdf` | Dunvoral ICD | – | Designverifizierung: Prüfmethode, Norm, n, Akzeptanzkriterium, Min/Mittel/Max/SD, Ergebnis; Biokompatibilität ISO 10993; Sterilisation/Haltbarkeit | S03a–c, S13 |
| `dunvoral-icd/TD-DVL-03_Risikomanagement-Auszug.pdf` | Dunvoral ICD | – | Risikomanagement-Auszug ISO 14971: Gefährdungen, IMDRF-Codes, S/P, Maßnahmen, Raten | S03a–c, S13 |
| `dunvoral-icd/TD-DVL-04_PMS-PMCF-Plan-Auszug.pdf` | Dunvoral ICD | – | PMS-/PMCF-Plan-Auszug: Datenquellen, Schwellenwerte, Trendmethodik | S03a–c, S13 |
| `dunvoral-icd/TD-DVL-05_IFU-Auszug.pdf` | Dunvoral ICD | – | Gebrauchsanweisungs-Auszug: Warnhinweise, Kontraindikationen, Nebenwirkungen | S03a–c, S13 |
| `dunvoral-icd/TD-DVL-06_Konstruktion-Stueckliste.pdf` | Dunvoral ICD | – | Konstruktionsbeschreibung: Stückliste/Komponentenbaum, Montage-/Fügeschritte, Schnittstellen, Schemazeichnungen, Matrix Komponente↔Gefährdung↔Test | S03a–c, S13 |
| `jelmoran-des/LR-JLD-2025-112_Chargenfreigabe.pdf` | Jelmoran DES | JLD-2025-112 | Chargenprüf-/Freigabeprotokoll mit Messwerten, Grenzwerten, Komponentenlosen, Abweichungen | – (Referenzlos ohne Auffälligkeit) |
| `jelmoran-des/LR-JLD-2025-139_Chargenfreigabe.pdf` | Jelmoran DES | JLD-2025-139 | Chargenprüf-/Freigabeprotokoll mit Messwerten, Grenzwerten, Komponentenlosen, Abweichungen | S02, S11 (Duplikat) – Stentthrombose/Tod |
| `jelmoran-des/LR-JLD-2025-161_Chargenfreigabe.pdf` | Jelmoran DES | JLD-2025-161 | Chargenprüf-/Freigabeprotokoll mit Messwerten, Grenzwerten, Komponentenlosen, Abweichungen | upload-test-2 Nr. 13, 15 (Ballonruptur, Anwenderfehler) |
| `jelmoran-des/TD-JLD-01_Technische_Spezifikation.pdf` | Jelmoran DES | – | Produktdatenblatt: Aufbau, Werkstoffe, Abmessungen, Varianten/REF, Zweckbestimmung, Kontraindikationen, Haltbarkeit, klinische Daten | S02, S11 |
| `jelmoran-des/TD-JLD-02_Design-Verifizierungsbericht.pdf` | Jelmoran DES | – | Designverifizierung: Prüfmethode, Norm, n, Akzeptanzkriterium, Min/Mittel/Max/SD, Ergebnis; Biokompatibilität ISO 10993; Sterilisation/Haltbarkeit | S02, S11 |
| `jelmoran-des/TD-JLD-03_Risikomanagement-Auszug.pdf` | Jelmoran DES | – | Risikomanagement-Auszug ISO 14971: Gefährdungen, IMDRF-Codes, S/P, Maßnahmen, Raten | S02, S11 |
| `jelmoran-des/TD-JLD-04_PMS-PMCF-Plan-Auszug.pdf` | Jelmoran DES | – | PMS-/PMCF-Plan-Auszug: Datenquellen, Schwellenwerte, Trendmethodik | S02, S11 |
| `jelmoran-des/TD-JLD-05_IFU-Auszug.pdf` | Jelmoran DES | – | Gebrauchsanweisungs-Auszug: Warnhinweise, Kontraindikationen, Nebenwirkungen | S02, S11 |
| `jelmoran-des/TD-JLD-06_Konstruktion-Stueckliste.pdf` | Jelmoran DES | – | Konstruktionsbeschreibung: Stückliste/Komponentenbaum, Montage-/Fügeschritte, Schnittstellen, Schemazeichnungen, Matrix Komponente↔Gefährdung↔Test | S02, S11 |
| `lorvinta/LR-LRV-2025-014_Chargenfreigabe.pdf` | Lorvinta | LRV-2025-014 | Chargenprüf-/Freigabeprotokoll mit Messwerten, Grenzwerten, Komponentenlosen, Abweichungen | – (Referenzlos ohne Auffälligkeit) |
| `lorvinta/LR-LRV-2025-029_Chargenfreigabe.pdf` | Lorvinta | LRV-2025-029 | Chargenprüf-/Freigabeprotokoll mit Messwerten, Grenzwerten, Komponentenlosen, Abweichungen | S12 – Infektion, nicht produktbezogen (USE) |
| `lorvinta/LR-LRV-2025-044_Chargenfreigabe.pdf` | Lorvinta | LRV-2025-044 | Chargenprüf-/Freigabeprotokoll mit Messwerten, Grenzwerten, Komponentenlosen, Abweichungen | upload-test-2 Nr. 06, 12 – Tibia-Debonding |
| `lorvinta/TD-LRV-01_Technische_Spezifikation.pdf` | Lorvinta | – | Produktdatenblatt: Aufbau, Werkstoffe, Abmessungen, Varianten/REF, Zweckbestimmung, Kontraindikationen, Haltbarkeit, klinische Daten | S12 |
| `lorvinta/TD-LRV-02_Design-Verifizierungsbericht.pdf` | Lorvinta | – | Designverifizierung: Prüfmethode, Norm, n, Akzeptanzkriterium, Min/Mittel/Max/SD, Ergebnis; Biokompatibilität ISO 10993; Sterilisation/Haltbarkeit | S12 |
| `lorvinta/TD-LRV-03_Risikomanagement-Auszug.pdf` | Lorvinta | – | Risikomanagement-Auszug ISO 14971: Gefährdungen, IMDRF-Codes, S/P, Maßnahmen, Raten | S12 |
| `lorvinta/TD-LRV-04_PMS-PMCF-Plan-Auszug.pdf` | Lorvinta | – | PMS-/PMCF-Plan-Auszug: Datenquellen, Schwellenwerte, Trendmethodik | S12 |
| `lorvinta/TD-LRV-05_IFU-Auszug.pdf` | Lorvinta | – | Gebrauchsanweisungs-Auszug: Warnhinweise, Kontraindikationen, Nebenwirkungen | S12 |
| `lorvinta/TD-LRV-06_Konstruktion-Stueckliste.pdf` | Lorvinta | – | Konstruktionsbeschreibung: Stückliste/Komponentenbaum, Montage-/Fügeschritte, Schnittstellen, Schemazeichnungen, Matrix Komponente↔Gefährdung↔Test | S12 |
| `gelvaro-pro/LR-GLVR-2024-077_Chargenfreigabe.pdf` | Gelvaro Pro | GLVR-2024-077 | Chargenprüf-/Freigabeprotokoll mit Messwerten, Grenzwerten, Komponentenlosen, Abweichungen | – (Referenzlos ohne Auffälligkeit) |
| `gelvaro-pro/LR-GLVR-2025-015_Chargenfreigabe.pdf` | Gelvaro Pro | GLVR-2025-015 | Chargenprüf-/Freigabeprotokoll mit Messwerten, Grenzwerten, Komponentenlosen, Abweichungen | S04a/S04b – Schaftbruch, upload-test-2 Nr. 05 |
| `gelvaro-pro/LR-GLVR-2025-033_Chargenfreigabe.pdf` | Gelvaro Pro | GLVR-2025-033 | Chargenprüf-/Freigabeprotokoll mit Messwerten, Grenzwerten, Komponentenlosen, Abweichungen | S09a–d (Lockerung/Debonding), upload-test-2 Nr. 05, 10, 11 (GB/NI) |
| `gelvaro-pro/TD-GLVR-01_Technische_Spezifikation.pdf` | Gelvaro Pro | – | Produktdatenblatt: Aufbau, Werkstoffe, Abmessungen, Varianten/REF, Zweckbestimmung, Kontraindikationen, Haltbarkeit, klinische Daten | S04a/b, S09a–d |
| `gelvaro-pro/TD-GLVR-02_Design-Verifizierungsbericht.pdf` | Gelvaro Pro | – | Designverifizierung: Prüfmethode, Norm, n, Akzeptanzkriterium, Min/Mittel/Max/SD, Ergebnis; Biokompatibilität ISO 10993; Sterilisation/Haltbarkeit | S04a/b, S09a–d |
| `gelvaro-pro/TD-GLVR-03_Risikomanagement-Auszug.pdf` | Gelvaro Pro | – | Risikomanagement-Auszug ISO 14971: Gefährdungen, IMDRF-Codes, S/P, Maßnahmen, Raten | S04a/b, S09a–d |
| `gelvaro-pro/TD-GLVR-04_PMS-PMCF-Plan-Auszug.pdf` | Gelvaro Pro | – | PMS-/PMCF-Plan-Auszug: Datenquellen, Schwellenwerte, Trendmethodik | S04a/b, S09a–d |
| `gelvaro-pro/TD-GLVR-05_IFU-Auszug.pdf` | Gelvaro Pro | – | Gebrauchsanweisungs-Auszug: Warnhinweise, Kontraindikationen, Nebenwirkungen | S04a/b, S09a–d |
| `gelvaro-pro/TD-GLVR-06_Konstruktion-Stueckliste.pdf` | Gelvaro Pro | – | Konstruktionsbeschreibung: Stückliste/Komponentenbaum, Montage-/Fügeschritte, Schnittstellen, Schemazeichnungen, Matrix Komponente↔Gefährdung↔Test | S04a/b, S09a–d |
| `spinadisc-c/LR-SDC-2025-005_Chargenfreigabe.pdf` | SpinaDisc C | SDC-2025-005 | Chargenprüf-/Freigabeprotokoll mit Messwerten, Grenzwerten, Komponentenlosen, Abweichungen | upload-test-2 Nr. 04 – Migration |
| `spinadisc-c/LR-SDC-2025-012_Chargenfreigabe.pdf` | SpinaDisc C | SDC-2025-012 | Chargenprüf-/Freigabeprotokoll mit Messwerten, Grenzwerten, Komponentenlosen, Abweichungen | S10a (GB) – Migration |
| `spinadisc-c/TD-SDC-01_Technische_Spezifikation.pdf` | SpinaDisc C | – | Produktdatenblatt: Aufbau, Werkstoffe, Abmessungen, Varianten/REF, Zweckbestimmung, Kontraindikationen, Haltbarkeit, klinische Daten | S10a |
| `spinadisc-c/TD-SDC-02_Design-Verifizierungsbericht.pdf` | SpinaDisc C | – | Designverifizierung: Prüfmethode, Norm, n, Akzeptanzkriterium, Min/Mittel/Max/SD, Ergebnis; Biokompatibilität ISO 10993; Sterilisation/Haltbarkeit | S10a |
| `spinadisc-c/TD-SDC-03_Risikomanagement-Auszug.pdf` | SpinaDisc C | – | Risikomanagement-Auszug ISO 14971: Gefährdungen, IMDRF-Codes, S/P, Maßnahmen, Raten | S10a |
| `spinadisc-c/TD-SDC-04_PMS-PMCF-Plan-Auszug.pdf` | SpinaDisc C | – | PMS-/PMCF-Plan-Auszug: Datenquellen, Schwellenwerte, Trendmethodik | S10a |
| `spinadisc-c/TD-SDC-05_IFU-Auszug.pdf` | SpinaDisc C | – | Gebrauchsanweisungs-Auszug: Warnhinweise, Kontraindikationen, Nebenwirkungen | S10a |
| `spinadisc-c/TD-SDC-06_Konstruktion-Stueckliste.pdf` | SpinaDisc C | – | Konstruktionsbeschreibung: Stückliste/Komponentenbaum, Montage-/Fügeschritte, Schnittstellen, Schemazeichnungen, Matrix Komponente↔Gefährdung↔Test | S10a |

Testsignale: `samples/signals/S*.json` (Injektion über `samples/inject.py`) und `samples/documents/upload-test-2/`.

### Bewusst korrelierbare Auffälligkeiten (innerhalb der Toleranz, grenzwertnah)

| Los | Auffälligkeit im Chargenprotokoll | Erwartete Attribution |
|---|---|---|
| JLD-2025-139 | Sirolimus-Gehalt 91,4 % LC, Beschichtungsdicke/-defekte am Rand | chargenbezogen (LOT) |
| DVL-2505-033 | Ruhestrom 9,6 µA nahe Obergrenze; Batteriezelle Komponentenlos VC-2504-17 (Example Battery Industries, fiktiv) | chargenbezogen (LOT) |
| DVL-2507-018 | entnehmbare Zellkapazität 1,803 Ah am unteren Grenzwert | chargenbezogen (LOT) |
| DVL-1910-005 | Legacy MDD, Isolationswiderstand Hybridschaltung Gen. 1 am Rand | chargenbezogen (LOT) |
| GLVR-2025-015 | Übergangsradius Hals/Schaft 1,82 mm, Alpha-Case 4,6 µm – geringe Ermüdungsreserve | chargenbezogen (LOT) |
| GLVR-2025-033 | HA-Haftzug 22,6 MPa / Scherfestigkeit / Schichtdicke am unteren Rand | chargenbezogen (LOT) |
| AVTX-2025-058 | Radialkraft 40,6 N (min. 40,1 N) am unteren Rand – Migrationsrisiko | chargenbezogen (LOT) |
| AVTX-2025-031 | unauffällig → Thrombose über RMF/DV erklärbar | designbezogen (DESIGN) |
| LRV-2025-029 | unauffällig, Infektion ohne Produktbezug | anwendungsbezogen (USE) |
| LRV-2025-044 | Rauheit Tibiaplateau-Unterseite Ra 3,0–3,1 µm am unteren Rand – Debonding | chargenbezogen (LOT) |
| SDC-2025-005 / -012 | Kielhöhe bzw. Push-out-Kraft am Grenzwert – Migration | chargenbezogen (LOT) |

## Produktdatenbank (Backend-Modul `backend/app/technical/`)

Additive Tabellen (FK nur auf `devices`/`lots`, bestehende Schemata unverändert; DDL in `backend/db/schema.sql`):

| Tabelle | Inhalt |
|---|---|
| `product_spec` | Merkmal, Wert, Einheit, Toleranz, Quelldokument |
| `design_component` | Stückliste **hierarchisch** (`parent_id`): Pos., Komponente, Werkstoff/Norm, Abmessung/Toleranz, Lieferant, Prozess, Gefährdungen, Tests |
| `verification_test` | Prüfung, Norm, n, Kriterium, Min/Mittel/Max/SD, Ergebnis, Berichtsreferenz |
| `lot_qa_record` | Los, Prüfung, Messwert, Grenzwerte, Status (PASS/NEAR_LIMIT/OOS), Abstand zur Grenze, Komponentenlose, Abweichung/NCR |
| `risk_hazard` | Gefährdung, Schaden, IMDRF-Codes, S/P vor/nach, Maßnahmen, Rate, betroffene Komponenten |
| `technical_document` | Dokumentregister (Dok.-Nr., Typ, Titel, Pfad, Los) |
| `product_technical` · `lot_release` · `lot_component` | Produktkopf (Konstruktion, Montage, Schnittstellen, klinische Daten) · Chargenfreigabe (Datum, Menge, Vermerke, Abweichungen) · Komponentenlose je Charge |

Seed: `backend/app/seed_data/technical_data.json` (vom Generator erzeugt, identisch zu den PDFs).

Read-only-API:

- `GET /api/products` · `GET /api/products/{id}/technical[?lot=]` (id = Produktcode, Slug, Device-ID oder UDI-DI)
- `GET /api/lots/{lot}/qa`
- `GET /api/technical-docs/search?q=&product=` (AI Search, Fallback lokal) · `GET /api/technical-docs/{docNo}/file`

UI: Navigation **PMS & Stammdaten → Produktdatenbank** (`/products`, `/products/:id`) mit Tabs Aufbau · Spezifikation ·
Tests · Chargen-QA · Risiken · Dokumente; Stammdaten verlinken auf die Produktseite. Im Fall erscheint unter
**Korrelationen** der Abschnitt **Technische Korrelation**.

## Agenten-Korrelation

- Function Tools `get_product_technical_data(product, lot)` und `search_technical_docs(query, product)` für
  Correlation Agent (v1.2.0) und Risk-Criticality Agent (v1.3.0); Foundry-Definitionen in `foundry/agents/*.yaml`.
- Modelle ohne Tool Calling (gpt-6.2-astra) erhalten die Technische Korrelation als vorberechnetes Grounding.
- Ergebnis im Fall: betroffene Gefährdungen (Match über IMDRF-Code/Schlüsselwort), Komponenten mit Komponentenlos und
  Lieferant, grenzwertnahe Chargenwerte, Abweichungsreferenzen, Zitate (`TD-…`/`LR-…`) und Einstufung der Ursache als
  **design-, chargen- oder anwendungsbezogen** (Hypothese für QA/Medical Review, keine automatische Entscheidung).
- Tests: `backend/tests/test_technical.py` (S02, S03-Cluster, S04 → chargenbezogen mit Zitat des Chargenprotokolls).

## AI Search

`technical-docs.jsonl` (ein Chunk je Abschnitt, Schema wie `samples/knowledge/*.jsonl`) wird von
`samples/knowledge/build_knowledge.py` in `samples/knowledge/product-knowledge.jsonl` übernommen und von
`infra/scripts/setup_search.py` in den Index `product-knowledge` geladen. Dokumenttypen: TECH_SPEC,
DESIGN_VERIFICATION, DESIGN_DESCRIPTION, BATCH_RECORD, RMF, PMS_PLAN, IFU.

## Neu erzeugen

```powershell
python samples/documents/technical-docs/generate_technical_docs.py      # PDFs, technical-docs.jsonl, backend/app/seed_data/technical_data.json
python samples/documents/technical-docs/export_frontend_fixture.py      # frontend/src/technical/mockTechnical.json (Python-Env mit Backend-Requirements)
python samples/knowledge/build_knowledge.py                             # product-knowledge.jsonl inkl. technischer Dokumente
cd backend; python -m app.db_schema > db/schema.sql                     # SQL-DDL (additive Tabellen)
```

## Recherche-Quellen

Als Vorlage für Gliederung, Prüfumfang und typische Wertebereiche (keine Daten übernommen):

| Quelle | Verwendet für | URL |
|---|---|---|
| FDA SSED P150003 (Synergy DES) | DES: Bench-Tests, Beschichtung, Wirkstofffreisetzung | https://www.accessdata.fda.gov/cdrh_docs/pdf15/P150003b.pdf |
| FDA SSED P150003 S105 | DES: Ergänzungsprüfungen | https://www.accessdata.fda.gov/cdrh_docs/pdf15/P150003S105B.pdf |
| FDA Guidance Non-Clinical Engineering Tests for Intravascular Stents | DES: Prüfkatalog/Akzeptanzkriterien | https://www.fda.gov/media/71639/download |
| FDA SSED P140031 (SAPIEN 3) | TAVI: Hydrodynamik, Haltbarkeit, Rahmenermüdung | https://www.accessdata.fda.gov/cdrh_docs/pdf14/P140031b.pdf |
| FDA SSED P140031 S182 | TAVI: Ergänzung | https://www.accessdata.fda.gov/cdrh_docs/pdf14/P140031S182B.pdf |
| FDA SSED P130021 S174 (Evolut) | TAVI selbstexpandierend: Radialkraft, Nitinol | https://www.accessdata.fda.gov/cdrh_docs/pdf13/P130021S174B.pdf |
| FDA SSED P220012 (Aurora EV-ICD) | ICD: Batterie, Langlebigkeit, Hermetik, Software | https://www.accessdata.fda.gov/cdrh_docs/pdf22/P220012B.pdf |
| FDA SSED P110002 (Mobi-C) | Zervikale Bandscheibe: Verschleiß, Ermüdung, Expulsion | https://www.accessdata.fda.gov/cdrh_docs/pdf11/P110002b.pdf |
| FDA 510(k) K011623 (Exeter V40) | Hüftschaft: ISO 7206-4/-6 Ermüdung | https://www.accessdata.fda.gov/cdrh_docs/pdf/K011623.pdf |
| FDA 510(k) K254043 (TRIVANCE Hip) | Hüfte: Performance Testing | https://fda.innolitics.com/device/K254043 |
| FDA 510(k) K230078 (Knie) | Knie: ISO 14243-1, ASTM F1800/F1814/F1223/F2083 | https://www.accessdata.fda.gov/cdrh_docs/pdf23/K230078.pdf |
| FDA 510(k) K142807 (Knie) | Knie: Tibiaplateau-Ermüdung, Kontaktfläche | https://www.accessdata.fda.gov/CDRH510K/K142807.pdf |
| Acandis SSCP ACCERO heal | Aufbau eines SSCP nach MDR Art. 32 | https://acandis.com/wp-content/uploads/2026/08/AC_SSCP_ACCERO_heal_Rev04_20260624_web.pdf |
| MDCG 2019-9 rev.1 | SSCP-Leitfaden (Gliederung) | https://health.ec.europa.eu/system/files/2020-09/md_mdcg_2019_9_sscp_en_0.pdf |
| MDCG 2023-3 | Vigilanzbegriffe (Bezug Signal ↔ Ursache) | https://health.ec.europa.eu/document/download/af1433fd-ed64-4c53-abc7-612a7f16f976_en?filename=mdcg_2023-3_en_0.pdf |
| NJR Annual Report 2024 | Hüft-/Knie-Revisionsraten (PMS-Schwellenwerte) | https://www.njrcentre.org.uk/national-joint-registry-annual-report-2024/ |
| EPRD Jahresbericht 2024 | Revisionsraten DE (PMS-Schwellenwerte) | https://www.eprd.de/fileadmin/user_upload/Dateien/Publikationen/Berichte/AnnualReport2024-Web_2025-03-27_F.pdf |
