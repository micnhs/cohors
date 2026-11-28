# Technical documentation & product database (test corpus)

> **Fictional – for demo/test only.** All documents, measured values, suppliers, studies and persons are entirely made up
> (manufacturer *Example Cardio-Ortho Ltd*, SRN IE-MF-000012345, notified body 9901). No real manufacturer
> data were adopted; real sources served only as a template for structure, depth of testing and typical
> value ranges (see [Research sources](#research-sources)).

For each seed device, the corpus models technical documentation according to MDR Annex II/III – in depth and structure
comparable to an FDA SSED or an EU SSCP. It feeds three things:

1. **PDFs** (with a text layer) under `<product>/` – for reviewers, document search and AI Search.
2. **Product database** (SQL, additive tables) – structured data of the same content for API, UI and agents.
3. **Technical correlation** – the Correlation Agent and the Risk-Criticality Agent check incoming signals against
   specification, design verification, lot QA, bill of materials (down to the component/supplier lot) and risk management file.

## Devices

| Code | Device | Folder | Typical design verification standards |
|---|---|---|---|
| JLD | Jelmoran DES (coronary stent, sirolimus/PLGA) | `jelmoran-des/` | ISO 25539-2, FDA Non-Clinical Guidance Stents, ISO 10993 |
| AVTX | AortaValve TX (TAVI, nitinol/pericardium) | `aortavalve-tx/` | ISO 5840-1/-3, ISO 10993 |
| DVL | Dunvoral ICD (incl. legacy MDD variant) | `dunvoral-icd/` | ISO 14708-1/-6, ISO 27185, ISO 27186, IEC 62304 |
| GLVR | Gelvaro Pro (hip stem/head/cup/liner) | `gelvaro-pro/` | ISO 7206-4/-6/-10, ISO 7206-2, ISO 13779 (HA) |
| LRV | Lorvinta (knee endoprosthesis) | `lorvinta/` | ISO 14243-1/-3, ASTM F1800, ASTM F1223, ASTM F2083 |
| SDC | SpinaDisc-C (cervical disc prosthesis) | `spinadisc-c/` | ISO 18192-1, ASTM F2346, ASTM F2423, ASTM F1717 |

Document numbers per device: `TD-<Code>-01` specification · `-02` design verification · `-03` risk management ·
`-04` PMS/PMCF plan · `-05` IFU excerpt · `-06` construction description with bill of materials and schematic drawings ·
`LR-<lot>` lot test/release record.

## Documents

| Document | Device | Lot | Purpose | Relation to test signals |
|---|---|---|---|---|
| `aortavalve-tx/LR-AVTX-2025-031_Chargenfreigabe.pdf` | AortaValve TX | AVTX-2025-031 | Lot test/release record with measured values, limits, component lots, deviations | S01 – valve thrombosis (attribution DESIGN) |
| `aortavalve-tx/LR-AVTX-2025-047_Chargenfreigabe.pdf` | AortaValve TX | AVTX-2025-047 | Lot test/release record with measured values, limits, component lots, deviations | – (reference lot without anomaly) |
| `aortavalve-tx/LR-AVTX-2025-058_Chargenfreigabe.pdf` | AortaValve TX | AVTX-2025-058 | Lot test/release record with measured values, limits, component lots, deviations | S10b (NI), upload-test-2 no. 08 – migration |
| `aortavalve-tx/TD-AVTX-01_Technische_Spezifikation.pdf` | AortaValve TX | – | Device data sheet: construction, materials, dimensions, variants/REF, intended purpose, contraindications, shelf life, clinical data | S01, S10b |
| `aortavalve-tx/TD-AVTX-02_Design-Verifizierungsbericht.pdf` | AortaValve TX | – | Design verification: test method, standard, n, acceptance criterion, Min/Mean/Max/SD, result; biocompatibility ISO 10993; sterilisation/shelf life | S01, S10b |
| `aortavalve-tx/TD-AVTX-03_Risikomanagement-Auszug.pdf` | AortaValve TX | – | Risk management excerpt ISO 14971: hazards, IMDRF codes, S/P, measures, rates | S01, S10b |
| `aortavalve-tx/TD-AVTX-04_PMS-PMCF-Plan-Auszug.pdf` | AortaValve TX | – | PMS/PMCF plan excerpt: data sources, thresholds, trend methodology | S01, S10b |
| `aortavalve-tx/TD-AVTX-05_IFU-Auszug.pdf` | AortaValve TX | – | IFU excerpt: warnings, contraindications, side effects | S01, S10b |
| `aortavalve-tx/TD-AVTX-06_Konstruktion-Stueckliste.pdf` | AortaValve TX | – | Construction description: bill of materials/component tree, assembly/joining steps, interfaces, schematic drawings, matrix component↔hazard↔test | S01, S10b |
| `dunvoral-icd/LR-DVL-1910-005_Chargenfreigabe.pdf` | Dunvoral ICD (MDD legacy) | DVL-1910-005 | Lot test/release record with measured values, limits, component lots, deviations | S13, upload-test-2 no. 09 (legacy MDD) |
| `dunvoral-icd/LR-DVL-2504-012_Chargenfreigabe.pdf` | Dunvoral ICD | DVL-2504-012 | Lot test/release record with measured values, limits, component lots, deviations | – (reference lot without anomaly) |
| `dunvoral-icd/LR-DVL-2505-033_Chargenfreigabe.pdf` | Dunvoral ICD | DVL-2505-033 | Lot test/release record with measured values, limits, component lots, deviations | S03a–c (SPHT cluster, battery depletion) |
| `dunvoral-icd/LR-DVL-2507-018_Chargenfreigabe.pdf` | Dunvoral ICD | DVL-2507-018 | Lot test/release record with measured values, limits, component lots, deviations | upload-test-2 no. 01–03 (SPHT cluster), no. 07 (competitor FSN) |
| `dunvoral-icd/TD-DVL-01_Technische_Spezifikation.pdf` | Dunvoral ICD | – | Device data sheet: construction, materials, dimensions, variants/REF, intended purpose, contraindications, shelf life, clinical data | S03a–c, S13 |
| `dunvoral-icd/TD-DVL-02_Design-Verifizierungsbericht.pdf` | Dunvoral ICD | – | Design verification: test method, standard, n, acceptance criterion, Min/Mean/Max/SD, result; biocompatibility ISO 10993; sterilisation/shelf life | S03a–c, S13 |
| `dunvoral-icd/TD-DVL-03_Risikomanagement-Auszug.pdf` | Dunvoral ICD | – | Risk management excerpt ISO 14971: hazards, IMDRF codes, S/P, measures, rates | S03a–c, S13 |
| `dunvoral-icd/TD-DVL-04_PMS-PMCF-Plan-Auszug.pdf` | Dunvoral ICD | – | PMS/PMCF plan excerpt: data sources, thresholds, trend methodology | S03a–c, S13 |
| `dunvoral-icd/TD-DVL-05_IFU-Auszug.pdf` | Dunvoral ICD | – | IFU excerpt: warnings, contraindications, side effects | S03a–c, S13 |
| `dunvoral-icd/TD-DVL-06_Konstruktion-Stueckliste.pdf` | Dunvoral ICD | – | Construction description: bill of materials/component tree, assembly/joining steps, interfaces, schematic drawings, matrix component↔hazard↔test | S03a–c, S13 |
| `jelmoran-des/LR-JLD-2025-112_Chargenfreigabe.pdf` | Jelmoran DES | JLD-2025-112 | Lot test/release record with measured values, limits, component lots, deviations | – (reference lot without anomaly) |
| `jelmoran-des/LR-JLD-2025-139_Chargenfreigabe.pdf` | Jelmoran DES | JLD-2025-139 | Lot test/release record with measured values, limits, component lots, deviations | S02, S11 (duplicate) – stent thrombosis/death |
| `jelmoran-des/LR-JLD-2025-161_Chargenfreigabe.pdf` | Jelmoran DES | JLD-2025-161 | Lot test/release record with measured values, limits, component lots, deviations | upload-test-2 no. 13, 15 (balloon rupture, user error) |
| `jelmoran-des/TD-JLD-01_Technische_Spezifikation.pdf` | Jelmoran DES | – | Device data sheet: construction, materials, dimensions, variants/REF, intended purpose, contraindications, shelf life, clinical data | S02, S11 |
| `jelmoran-des/TD-JLD-02_Design-Verifizierungsbericht.pdf` | Jelmoran DES | – | Design verification: test method, standard, n, acceptance criterion, Min/Mean/Max/SD, result; biocompatibility ISO 10993; sterilisation/shelf life | S02, S11 |
| `jelmoran-des/TD-JLD-03_Risikomanagement-Auszug.pdf` | Jelmoran DES | – | Risk management excerpt ISO 14971: hazards, IMDRF codes, S/P, measures, rates | S02, S11 |
| `jelmoran-des/TD-JLD-04_PMS-PMCF-Plan-Auszug.pdf` | Jelmoran DES | – | PMS/PMCF plan excerpt: data sources, thresholds, trend methodology | S02, S11 |
| `jelmoran-des/TD-JLD-05_IFU-Auszug.pdf` | Jelmoran DES | – | IFU excerpt: warnings, contraindications, side effects | S02, S11 |
| `jelmoran-des/TD-JLD-06_Konstruktion-Stueckliste.pdf` | Jelmoran DES | – | Construction description: bill of materials/component tree, assembly/joining steps, interfaces, schematic drawings, matrix component↔hazard↔test | S02, S11 |
| `lorvinta/LR-LRV-2025-014_Chargenfreigabe.pdf` | Lorvinta | LRV-2025-014 | Lot test/release record with measured values, limits, component lots, deviations | – (reference lot without anomaly) |
| `lorvinta/LR-LRV-2025-029_Chargenfreigabe.pdf` | Lorvinta | LRV-2025-029 | Lot test/release record with measured values, limits, component lots, deviations | S12 – infection, not device-related (USE) |
| `lorvinta/LR-LRV-2025-044_Chargenfreigabe.pdf` | Lorvinta | LRV-2025-044 | Lot test/release record with measured values, limits, component lots, deviations | upload-test-2 no. 06, 12 – tibial debonding |
| `lorvinta/TD-LRV-01_Technische_Spezifikation.pdf` | Lorvinta | – | Device data sheet: construction, materials, dimensions, variants/REF, intended purpose, contraindications, shelf life, clinical data | S12 |
| `lorvinta/TD-LRV-02_Design-Verifizierungsbericht.pdf` | Lorvinta | – | Design verification: test method, standard, n, acceptance criterion, Min/Mean/Max/SD, result; biocompatibility ISO 10993; sterilisation/shelf life | S12 |
| `lorvinta/TD-LRV-03_Risikomanagement-Auszug.pdf` | Lorvinta | – | Risk management excerpt ISO 14971: hazards, IMDRF codes, S/P, measures, rates | S12 |
| `lorvinta/TD-LRV-04_PMS-PMCF-Plan-Auszug.pdf` | Lorvinta | – | PMS/PMCF plan excerpt: data sources, thresholds, trend methodology | S12 |
| `lorvinta/TD-LRV-05_IFU-Auszug.pdf` | Lorvinta | – | IFU excerpt: warnings, contraindications, side effects | S12 |
| `lorvinta/TD-LRV-06_Konstruktion-Stueckliste.pdf` | Lorvinta | – | Construction description: bill of materials/component tree, assembly/joining steps, interfaces, schematic drawings, matrix component↔hazard↔test | S12 |
| `gelvaro-pro/LR-GLVR-2024-077_Chargenfreigabe.pdf` | Gelvaro Pro | GLVR-2024-077 | Lot test/release record with measured values, limits, component lots, deviations | – (reference lot without anomaly) |
| `gelvaro-pro/LR-GLVR-2025-015_Chargenfreigabe.pdf` | Gelvaro Pro | GLVR-2025-015 | Lot test/release record with measured values, limits, component lots, deviations | S04a/S04b – stem fracture, upload-test-2 no. 05 |
| `gelvaro-pro/LR-GLVR-2025-033_Chargenfreigabe.pdf` | Gelvaro Pro | GLVR-2025-033 | Lot test/release record with measured values, limits, component lots, deviations | S09a–d (loosening/debonding), upload-test-2 no. 05, 10, 11 (GB/NI) |
| `gelvaro-pro/TD-GLVR-01_Technische_Spezifikation.pdf` | Gelvaro Pro | – | Device data sheet: construction, materials, dimensions, variants/REF, intended purpose, contraindications, shelf life, clinical data | S04a/b, S09a–d |
| `gelvaro-pro/TD-GLVR-02_Design-Verifizierungsbericht.pdf` | Gelvaro Pro | – | Design verification: test method, standard, n, acceptance criterion, Min/Mean/Max/SD, result; biocompatibility ISO 10993; sterilisation/shelf life | S04a/b, S09a–d |
| `gelvaro-pro/TD-GLVR-03_Risikomanagement-Auszug.pdf` | Gelvaro Pro | – | Risk management excerpt ISO 14971: hazards, IMDRF codes, S/P, measures, rates | S04a/b, S09a–d |
| `gelvaro-pro/TD-GLVR-04_PMS-PMCF-Plan-Auszug.pdf` | Gelvaro Pro | – | PMS/PMCF plan excerpt: data sources, thresholds, trend methodology | S04a/b, S09a–d |
| `gelvaro-pro/TD-GLVR-05_IFU-Auszug.pdf` | Gelvaro Pro | – | IFU excerpt: warnings, contraindications, side effects | S04a/b, S09a–d |
| `gelvaro-pro/TD-GLVR-06_Konstruktion-Stueckliste.pdf` | Gelvaro Pro | – | Construction description: bill of materials/component tree, assembly/joining steps, interfaces, schematic drawings, matrix component↔hazard↔test | S04a/b, S09a–d |
| `spinadisc-c/LR-SDC-2025-005_Chargenfreigabe.pdf` | SpinaDisc C | SDC-2025-005 | Lot test/release record with measured values, limits, component lots, deviations | upload-test-2 no. 04 – migration |
| `spinadisc-c/LR-SDC-2025-012_Chargenfreigabe.pdf` | SpinaDisc C | SDC-2025-012 | Lot test/release record with measured values, limits, component lots, deviations | S10a (GB) – migration |
| `spinadisc-c/TD-SDC-01_Technische_Spezifikation.pdf` | SpinaDisc C | – | Device data sheet: construction, materials, dimensions, variants/REF, intended purpose, contraindications, shelf life, clinical data | S10a |
| `spinadisc-c/TD-SDC-02_Design-Verifizierungsbericht.pdf` | SpinaDisc C | – | Design verification: test method, standard, n, acceptance criterion, Min/Mean/Max/SD, result; biocompatibility ISO 10993; sterilisation/shelf life | S10a |
| `spinadisc-c/TD-SDC-03_Risikomanagement-Auszug.pdf` | SpinaDisc C | – | Risk management excerpt ISO 14971: hazards, IMDRF codes, S/P, measures, rates | S10a |
| `spinadisc-c/TD-SDC-04_PMS-PMCF-Plan-Auszug.pdf` | SpinaDisc C | – | PMS/PMCF plan excerpt: data sources, thresholds, trend methodology | S10a |
| `spinadisc-c/TD-SDC-05_IFU-Auszug.pdf` | SpinaDisc C | – | IFU excerpt: warnings, contraindications, side effects | S10a |
| `spinadisc-c/TD-SDC-06_Konstruktion-Stueckliste.pdf` | SpinaDisc C | – | Construction description: bill of materials/component tree, assembly/joining steps, interfaces, schematic drawings, matrix component↔hazard↔test | S10a |

Test signals: `samples/signals/S*.json` (injection via `samples/inject.py`) and `samples/documents/upload-test-2/`.

### Deliberately correlatable anomalies (within tolerance, close to the limit)

| Lot | Anomaly in the lot record | Expected attribution |
|---|---|---|
| JLD-2025-139 | Sirolimus content 91.4 % LC, coating thickness/defects at the margin | lot-related (LOT) |
| DVL-2505-033 | Quiescent current 9.6 µA close to the upper limit; battery cell component lot VC-2504-17 (Example Battery Industries, fictional) | lot-related (LOT) |
| DVL-2507-018 | usable cell capacity 1.803 Ah at the lower limit | lot-related (LOT) |
| DVL-1910-005 | Legacy MDD, insulation resistance of the Gen. 1 hybrid circuit at the margin | lot-related (LOT) |
| GLVR-2025-015 | Neck/stem transition radius 1.82 mm, alpha case 4.6 µm – low fatigue reserve | lot-related (LOT) |
| GLVR-2025-033 | HA tensile adhesion 22.6 MPa / shear strength / coating thickness at the lower margin | lot-related (LOT) |
| AVTX-2025-058 | Radial force 40.6 N (min. 40.1 N) at the lower margin – migration risk | lot-related (LOT) |
| AVTX-2025-031 | unremarkable → thrombosis explainable via RMF/DV | design-related (DESIGN) |
| LRV-2025-029 | unremarkable, infection unrelated to the device | use-related (USE) |
| LRV-2025-044 | Roughness of the tibial plateau underside Ra 3.0–3.1 µm at the lower margin – debonding | lot-related (LOT) |
| SDC-2025-005 / -012 | Keel height or push-out force at the limit – migration | lot-related (LOT) |

## Product database (backend module `backend/app/technical/`)

Additive tables (FK only to `devices`/`lots`, existing schemas unchanged; DDL in `backend/db/schema.sql`):

| Table | Content |
|---|---|
| `product_spec` | Characteristic, value, unit, tolerance, source document |
| `design_component` | Bill of materials, **hierarchical** (`parent_id`): item, component, material/standard, dimension/tolerance, supplier, process, hazards, tests |
| `verification_test` | Test, standard, n, criterion, Min/Mean/Max/SD, result, report reference |
| `lot_qa_record` | Lot, test, measured value, limits, status (PASS/NEAR_LIMIT/OOS), distance to the limit, component lots, deviation/NCR |
| `risk_hazard` | Hazard, harm, IMDRF codes, S/P before/after, measures, rate, affected components |
| `technical_document` | Document register (doc. no., type, title, path, lot) |
| `product_technical` · `lot_release` · `lot_component` | Device header (construction, assembly, interfaces, clinical data) · lot release (date, quantity, notes, deviations) · component lots per lot |

Seed: `backend/app/seed_data/technical_data.json` (produced by the generator, identical to the PDFs).

Read-only API:

- `GET /api/products` · `GET /api/products/{id}/technical[?lot=]` (id = device code, slug, device ID or UDI-DI)
- `GET /api/lots/{lot}/qa`
- `GET /api/technical-docs/search?q=&product=` (AI Search, local fallback) · `GET /api/technical-docs/{docNo}/file`

UI: navigation **PMS & master data → Product database** (`/products`, `/products/:id`) with the tabs Construction · Specification ·
Tests · Lot QA · Risks · Documents; master data link to the product page. In the case, under
**Correlations** the section **Technical correlation** appears.

## Agent correlation

- Function tools `get_product_technical_data(product, lot)` and `search_technical_docs(query, product)`: the Correlation
  Agent (v1.4.0) has both, the Risk-Criticality Agent (v1.5.0) only `get_product_technical_data`; Foundry definitions in `foundry/agents/*.yaml`.
- Models without tool calling (gpt-6.2-astra) receive the technical correlation as precomputed grounding.
- Result in the case: affected hazards (match via IMDRF code/keyword), components with component lot and
  supplier, lot values close to the limit, deviation references, citations (`TD-…`/`LR-…`) and classification of the cause as
  **design-, lot- or use-related** (hypothesis for QA/Medical Review, no automatic decision).
- Tests: `backend/tests/test_technical.py` (S02, S03 cluster, S04 → lot-related with citation of the lot record).

## AI Search

`technical-docs.jsonl` (one chunk per section, schema as in `samples/knowledge/*.jsonl`) is incorporated by
`samples/knowledge/build_knowledge.py` into `samples/knowledge/product-knowledge.jsonl` and loaded by
`infra/scripts/setup_search.py` into the index `product-knowledge`. Document types: TECH_SPEC,
DESIGN_VERIFICATION, DESIGN_DESCRIPTION, BATCH_RECORD, RMF, PMS_PLAN, IFU.

## Regenerate

```powershell
python samples/documents/technical-docs/generate_technical_docs.py      # PDFs, technical-docs.jsonl, backend/app/seed_data/technical_data.json
python samples/documents/technical-docs/export_frontend_fixture.py      # frontend/src/technical/mockTechnical.json (Python env with backend requirements)
python samples/knowledge/build_knowledge.py                             # product-knowledge.jsonl incl. technical documents
cd backend; python -m app.db_schema > db/schema.sql                     # SQL DDL (additive tables)
```

## Research sources

As a template for structure, scope of testing and typical value ranges (no data adopted):

| Source | Used for | URL |
|---|---|---|
| FDA SSED P150003 (Synergy DES) | DES: bench tests, coating, drug release | https://www.accessdata.fda.gov/cdrh_docs/pdf15/P150003b.pdf |
| FDA SSED P150003 S105 | DES: supplementary tests | https://www.accessdata.fda.gov/cdrh_docs/pdf15/P150003S105B.pdf |
| FDA Guidance Non-Clinical Engineering Tests for Intravascular Stents | DES: test catalogue/acceptance criteria | https://www.fda.gov/media/71639/download |
| FDA SSED P140031 (SAPIEN 3) | TAVI: hydrodynamics, durability, frame fatigue | https://www.accessdata.fda.gov/cdrh_docs/pdf14/P140031b.pdf |
| FDA SSED P140031 S182 | TAVI: supplement | https://www.accessdata.fda.gov/cdrh_docs/pdf14/P140031S182B.pdf |
| FDA SSED P130021 S174 (Evolut) | TAVI self-expanding: radial force, nitinol | https://www.accessdata.fda.gov/cdrh_docs/pdf13/P130021S174B.pdf |
| FDA SSED P220012 (Aurora EV-ICD) | ICD: battery, longevity, hermeticity, software | https://www.accessdata.fda.gov/cdrh_docs/pdf22/P220012B.pdf |
| FDA SSED P110002 (Mobi-C) | Cervical disc: wear, fatigue, expulsion | https://www.accessdata.fda.gov/cdrh_docs/pdf11/P110002b.pdf |
| FDA 510(k) K011623 (Exeter V40) | Hip stem: ISO 7206-4/-6 fatigue | https://www.accessdata.fda.gov/cdrh_docs/pdf/K011623.pdf |
| FDA 510(k) K254043 (TRIVANCE Hip) | Hip: performance testing | https://fda.innolitics.com/device/K254043 |
| FDA 510(k) K230078 (knee) | Knee: ISO 14243-1, ASTM F1800/F1814/F1223/F2083 | https://www.accessdata.fda.gov/cdrh_docs/pdf23/K230078.pdf |
| FDA 510(k) K142807 (knee) | Knee: tibial plateau fatigue, contact area | https://www.accessdata.fda.gov/CDRH510K/K142807.pdf |
| Acandis SSCP ACCERO heal | Structure of an SSCP under MDR Art. 32 | https://acandis.com/wp-content/uploads/2026/08/AC_SSCP_ACCERO_heal_Rev04_20260624_web.pdf |
| MDCG 2019-9 rev.1 | SSCP guidance (structure) | https://health.ec.europa.eu/system/files/2020-09/md_mdcg_2019_9_sscp_en_0.pdf |
| MDCG 2023-3 | Vigilance terms (relation signal ↔ cause) | https://health.ec.europa.eu/document/download/af1433fd-ed64-4c53-abc7-612a7f16f976_en?filename=mdcg_2023-3_en_0.pdf |
| NJR Annual Report 2024 | Hip/knee revision rates (PMS thresholds) | https://www.njrcentre.org.uk/national-joint-registry-annual-report-2024/ |
| EPRD Annual Report 2024 | Revision rates DE (PMS thresholds) | https://www.eprd.de/fileadmin/user_upload/Dateien/Publikationen/Berichte/AnnualReport2024-Web_2025-03-27_F.pdf |
