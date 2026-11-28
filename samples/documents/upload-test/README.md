# Upload test set: fictional input documents for the file upload

All documents are **fictional** and contain no real personal data. They use only seed devices and lots from `samples/seed/devices.json`, so that master data reconciliation and correlation take effect. The manufacturer is *Example Cardio-Ortho Ltd* (SRN IE-MF-000012345).

**Dates are relative to the day of generation.** Regenerate before a demo so that the deadlines are current:

```powershell
python samples\documents\upload-test\generate_upload_test.py            # today
python samples\documents\upload-test\generate_upload_test.py --today 2026-12-01
```

The only prerequisite is Pillow (for the scan and the fax image). The text PDFs are generated without an additional library and have a real text layer.

## Upload in the UI

Signal intake → **File upload** → select source, jurisdiction and awareness date, select file, submit. Role MedicalReviewer, RAReviewer, PRRC or Admin. On Azure the pipeline takes approx. 5–6 minutes per document (status RECEIVED → PROCESSED).

Alternatively via API (multipart):

```powershell
curl.exe -k -H "Authorization: Bearer <token>" -F "file=@01_S02_Arztbrief_Stentthrombose_Tod_DE.pdf" `
  -F sourceType=HOSPITAL -F jurisdiction=EU -F awarenessDate=<today> https://<host>/api/signals/upload
```

**Awareness date (awarenessDate) = upload day**, unless stated otherwise. The deadline runs from this date (MDR Art. 87).

## Documents and expected results

The extraction method corresponds to `EXTRACTION_MODE=auto`:
- **llm**: text PDF/TXT/EML, field extraction by the intake model.
- **cu**: scan or image without a text layer, via Content Understanding (`CU_ENABLED=true`, Azure default). Without CU the fallback `llm_vision` or `manual` (locally without a model) applies.

| # | File | Source (`sourceType`) / jurisdiction | Scenario | Extraction | Expected result |
|---|---|---|---|---|---|
| 1 | `01_S02_Arztbrief_Stentthrombose_Tod_DE.pdf` | `HOSPITAL` / `EU` | **S02** – physician's letter from "Klinikum Musterstadt" (DE, German original name): Jelmoran DES, lot JLD-2025-139, acute stent thrombosis on the following day, STEMI, death | llm | **DEATH_OR_SERIOUS_DETERIORATION**, deadline **10 days**, channel **EUDAMED**, MIR_INITIAL. Correlation: SAME_LOT JLD-2025-139 (historical); no SPHT, as there is no positively confirmed cluster |
| 2 | `02_S11_Haendlermeldung_Stent_Duplikat_DE.pdf` | `EUDAMED` (like sample signal S11) / `EU` | **S11** – distributor report of the same event (same device, lot, event date, 68-year-old male) | llm | **DUPLICATE** of document 1 (same device, event date ±1 day, same patient descriptor). No new case; the signal is linked to the S02 case as DUPLICATE. **Upload after document 1.** |
| 3 | `03_Discharge_Letter_TAVI_Valve_Thrombosis_IE_EN.pdf` | `HOSPITAL` / `IE` | Discharge letter from Dublin (EN): AortaValve TX, lot AVTX-2025-047, valve thrombosis, hospitalisation, anticoagulation | llm | **SERIOUS_INCIDENT** (hospitalisation/intervention to prevent permanent damage), deadline **15 days**, channel **HPRA**. Correlation with S01 (valve thrombosis AortaValve TX); note "listed in the IFU" → check for expected side-effect/trend |
| 4 | `04_Kurzbrief_ICD_Batterie_SCAN_DE.pdf` | `HOSPITAL` / `EU` | **Scan without a text layer** – short physician's letter: Dunvoral ICD, lot DVL-2505-033, premature battery discharge, inpatient generator replacement | **cu** (without CU: `llm_vision`, locally `manual`) | **DEATH_OR_SERIOUS_DETERIORATION** (serious deterioration, surgical intervention), deadline **10 days**, **EUDAMED**. Correlation: cluster of the same lot with S03a–c → where applicable an **SPHT**/FSCA proposal if S03 signals have already been injected |
| 5 | `05_Literatur_Fallbericht_Gelvaro_Schaftbruch_EN.pdf` | `LITERATURE` / `EU` | Case report (fictional journal, `doi:10.0000/jfacr.<year>.1123`): Gelvaro Pro, lot GLVR-2025-015, fatigue fracture, revision | llm | Literature case report → **SERIOUS_INCIDENT**, deadline **15 days**, **EUDAMED** (unless already reported). Correlation with S04a (QA fatigue fracture) and S04b (field fracture), same lot |
| 6 | `06_Literatur_Registerstudie_Lorvinta_Kohorte_EN.pdf` | `LITERATURE` / `EU` | Registry cohort study (n = 61,408), Lorvinta revision rate 3.1% vs. 2.6%, no individual case | llm | **NOT_AN_INCIDENT** (no individual report), no deadline. **Trend/PSUR input** (literature section); correlation with S05 (literature Lorvinta) |
| 7 | `07_EUDAMED_FSN_Wettbewerber_Koronarstent_EN.pdf` | `AUTHORITY` / `EU` | EUDAMED FSN of **another manufacturer** (Nordlicht Vascular, fictional): stent thromboses due to a coating defect, same EMDN as Jelmoran DES | llm | **NOT_AN_INCIDENT** (not our own device), no deadline. **Review task** on transferability (coating/supply chain); correlation with stent thromboses Jelmoran DES (S02) |
| 8 | `08_EUDAMED_MIR_Export_TAVI_Migration_FR_EN.pdf` | `EUDAMED` / `EU` | EUDAMED MIR export (fictional), user report forwarded by ANSM: AortaValve TX, lot AVTX-2025-058, valve migration, emergency surgery, ICU | llm | **DEATH_OR_SERIOUS_DETERIORATION** (life-threatening, unexpected), deadline **10 days** from awareness (export date), **EUDAMED**. Correlation: SAME_LOT AVTX-2025-058 with S10b (NI, migration) |
| 9 | `09_Fax_SpinaDisc_Migration_GB_EN.png` | `HOSPITAL` / `GB` | **Image/fax** (PNG): SpinaDisc C, lot SDC-2025-012, migration, dysphagia, revision | **cu** (without CU: `llm_vision`) | **SERIOUS_INCIDENT**, deadline **15 days**, channel **MHRA_MORE**. Correlation SAME_LOT with S10a; certificate NB9901-TE-2021-0077 expires soon → pre-check **warning** |

### Notes

- **Order for the duplicate test:** first document 1, then, once the pipeline has finished, document 2.
- **Duplicate detection** checks same device, event date ±1 day and same patient descriptor (age/sex) or text similarity. If the environment already contains S02 cases with an event date within ±1 day (e.g. created via `inject.py` on the same day), document 1 is also detected as a duplicate.
- **Criticality is an AI proposal.** The medical and verifier models may differ; the conservative resolution then adopts the stricter category and the shorter deadline. The table describes the classification expected from a domain perspective.
- **Extraction:** method, model or analyzer and confidences per field are shown in the case view (`extractionMethod`) and in the ledger.
