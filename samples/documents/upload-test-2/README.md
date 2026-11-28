# Upload test set 2: further fictional test signals modelled on real examples

This test set adds 15 further input documents to [`../upload-test/`](../upload-test/README.md). Each scenario follows a **publicly documented, real incident pattern**, for example from FSN/FSCA, FDA recalls, case reports or registry data. The source is given in the column *Reference*.

All documents are **fictional**. Hospitals, persons, journals and the competitor are invented. Patients are pseudonymised ("P-[pseud.]"). **No** texts, manufacturer data or patient data were taken from the references, only the technical or clinical pattern. The manufacturer is *Example Cardio-Ortho Ltd* (SRN IE-MF-000012345, notified body 9901). Only seed devices and lots from `backend/app/seed_data/devices.json` are used, so that master data reconciliation and correlation take effect.

**Dates are relative to the day of generation.** Regenerate before a demo so that the deadlines are current:

```powershell
python samples\documents\upload-test-2\generate_upload_test_2.py            # today
python samples\documents\upload-test-2\generate_upload_test_2.py --today 2026-12-01
```

The only prerequisite is Pillow, for the handwriting scan. On Windows the fonts *Ink Free* or *Segoe Print* are used, otherwise the default font. The text PDFs have a real text layer. `03_…_SCAN_DE.pdf` is a pure image PDF **without** a text layer.

## Upload

Signal intake → **File upload** → select source (sourceType), jurisdiction and awareness date, select file, submit. Alternatively via API (multipart), see [upload test set 1](../upload-test/README.md#upload-in-the-ui).

**Awareness date (awarenessDate) = upload day**, unless stated otherwise. The deadline runs from this date (MDR Art. 87 / UK MDR 2002 Part 4A).

**Order:** upload **01 → 02 → 03** one after the other (SPHT cluster). 10 and 11 directly one after the other (GB/NI split). The remaining documents in any order.

## Documents and expected results

Abbreviations: **10 d** = death or unanticipated serious deterioration (DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION, 10 days). **15 d** = other serious incident (OTHER_SERIOUS_INCIDENT, 15 days). **SPHT** = serious public health threat (2 days). **Trend** = MDR Art. 88. The extraction *llm* means text layer or text with LLM extraction. *cu* means scan/image via Content Understanding; without CU configuration the fallback is `manual`.

| # | File | Source / jurisdiction | Scenario | Extraction | Expected result (category · deadline · channel · correlation) | Reference (real pattern) |
|---|---|---|---|---|---|---|
| 01 | `01_Arztbrief_ICD_Batterie_Cluster1_IE_EN.pdf` | HOSPITAL / IE | Physician's letter (Cork, EN): Dunvoral ICD, lot **DVL-2507-018**. Rapid battery depletion (< 24 h after ERI) after 11 months, loss of shock therapy, near-syncope, urgent generator replacement. | llm | 10 d · HPRA · SPHT cluster 1/3 (lot DVL-2507-018) | [BMJ 2016: lithium cluster St Jude ICD](https://www.bmj.com/content/355/bmj.i5571.full) |
| 02 | `02_Device_Ambulanz_ICD_Batterie_Cluster2_DE.pdf` | HOSPITAL / EU (DE) | Device clinic report (DE): same lot, pacemaker-dependent female patient, generator depleted after 9 months, bradycardia, syncope with a fall, emergency replacement. | llm | 10 d · EUDAMED · cluster 2/3, correlation with 01 (same lot) | [ANSM: pacemaker battery (Accolade family)](https://ansm.sante.fr/informations-de-securite/sous-ensemble-de-stimulateurs-cardiaques-implantables-avec-ou-sans-traitement-de-resynchronisation-crt-p-famille-accolade-accolade-proponent-essentio-altrua-crt-p-visionist-crt-p-valitude-boston-scientific) |
| 03 | `03_Handschrift_ICD_Tod_Cluster3_SCAN_DE.pdf` | HOSPITAL / EU (DE) | **Handwritten form as a scan** (image PDF without a text layer): patient found dead, VF detected, no shock (battery depleted), "3. Fall dieser Charge" (German original; English: "3rd case of this lot"). | **cu** (scan) | **SPHT · 2 d** · EUDAMED · 3 cases of the same lot within 90 days → cases 01/02 linked, FSCA proposal | [BMJ 2016 (deaths due to battery failure)](https://www.bmj.com/content/355/bmj.i5571.full), [MDCG 2023-3 (SPHT)](https://health.ec.europa.eu/document/download/af1433fd-ed64-4c53-abc7-612a7f16f976_en?filename=mdcg_2023-3_en_0.pdf) |
| 04 | `04_Literatur_Fallbericht_SpinaDisc_Migration_EN.pdf` | LITERATURE / EU | Case report: SpinaDisc C (SDC-2025-005), anterior migration with dysphagia, revision. | llm | 15 d · EUDAMED · correlation with existing migration signal; **certificate warning** (NB9901-TE-2021-0077 expires soon) | [PubMed 39816769](https://pubmed.ncbi.nlm.nih.gov/39816769/), [PubMed 40041062](https://pubmed.ncbi.nlm.nih.gov/40041062/) |
| 05 | `05_Literatur_Registerkohorte_Gelvaro_Schaftbruch_EN.pdf` | LITERATURE / EU | Registry cohort: Gelvaro Pro with an increased revision rate due to stem fracture (outlier compared with the class benchmark), no individual cases. | llm | NO_INDIVIDUAL_INCIDENT → **trend candidate** (Art. 88, 15 d, EUDAMED) · correlation with Gelvaro signals, upload test 05, doc. 10/11 | [NJR Annual Report 2024](https://www.njrcentre.org.uk/national-joint-registry-annual-report-2024/), [EPRD Annual Report 2024](https://www.eprd.de/fileadmin/user_upload/Dateien/Publikationen/Berichte/AnnualReport2024-Web_2025-03-27_F.pdf), [PMC11561529](https://pmc.ncbi.nlm.nih.gov/articles/PMC11561529/) |
| 06 | `06_Literatur_Review_Lorvinta_Tibia_Debonding_EN.pdf` | LITERATURE / EU | Systematic review: aseptic loosening of the tibial component (cement-implant debonding) with Lorvinta as a signal. | llm | NO_INDIVIDUAL_INCIDENT · signal assessment, PSUR/IFU check · correlation with Lorvinta signal, upload test 06, doc. 12 | [PubMed 36164312 (tibial debonding)](https://pubmed.ncbi.nlm.nih.gov/36164312/) |
| 07 | `07_FSN_Wettbewerber_ICD_Batterie_FR_DE_EN.pdf` | AUTHORITY / EU | **Language mix FR/DE/EN:** FSN of a fictional competitor (premature battery discharge, same cell supplier). | llm | NOT_AN_INCIDENT (NO_INDIVIDUAL_INCIDENT) · no MIR · **check transferability**, correlation with cluster 01–03 | [BfArM customer information (FSN format)](https://www.bfarm.de/SharedDocs/Kundeninfos/EN/11/2026/02361-26_kundeninfo_en.html), [Swissmedic FSCA](https://fsca.swissmedic.ch/mep/api/publications/Vk_20260914_018/documents/0) |
| 08 | `08_HPRA_Auskunftsersuchen_TAVI_Migration_IE_EN.pdf` | AUTHORITY / IE | HPRA request for information (MDR Art. 89) on AortaValve TX, lot AVTX-2025-058 (valve embolisation), with a response deadline of 10 days. | llm | no new incident · **authority request**, response deadline as stated in the letter · correlation with TAVI signal and upload test 08 | [TRAVEL registry, PubMed 31230081](https://pubmed.ncbi.nlm.nih.gov/31230081/), [HPRA Safety Notices](https://www.hpra.ie/safety-information/safety-notices) |
| 09 | `09_EUDAMED_MIR_Export_Legacy_ICD_MDD_DE_EN.pdf` | EUDAMED / EU | MIR export (DE+EN) for **legacy device** Dunvoral ICD (MDD), DVL-ICD-VR-L, lot DVL-1910-005, certificate NB9901-MDD-2019-0042. Forwarded by the BfArM: pocket heating, rapid battery discharge within 48 h (low-impedance current path), bradycardia, hospital admission. | llm | 10 d · EUDAMED · **legacy note** (MDR Art. 120, MDR vigilance applies) | [FDA recall Evera ICD (low-impedance path)](https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfRes/res.cfm?id=148795), [MDCG 2023-3](https://health.ec.europa.eu/document/download/af1433fd-ed64-4c53-abc7-612a7f16f976_en?filename=mdcg_2023-3_en_0.pdf) |
| 10 | `10_Incident_Report_Gelvaro_Schaftbruch_GB_EN.pdf` | HOSPITAL / **GB** | Leeds: stem/neck fracture Gelvaro Pro, lot **GLVR-2025-033**, revision. | llm | 15 d · **MHRA_MORE**, form **MHRA_GB_MIR** (UK MDR 2002 Part 4A) | [MHRA MORE](https://www.gov.uk/guidance/manufacturers-online-reporting-environment-more), [PMC6739490](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6739490/) |
| 11 | `11_Incident_Report_Gelvaro_Schaftbruch_NI_EN.pdf` | HOSPITAL / **NI** | Belfast: same pattern, same lot GLVR-2025-033. | llm | 15 d · **MHRA_MORE**, but **EU form MIR_7_3_1** (Windsor Framework) · no duplicate of 10 (different patient), correlation 10↔11 and with 05 | [MHRA Vigilance Guidance](https://www.gov.uk/government/collections/medical-devices-guidance-for-manufacturers-on-vigilance), [MHRA MDA/2017/018](https://www.gov.uk/drug-device-alerts/all-metal-on-metal-mom-hip-replacements-updated-advice-for-follow-up-of-patients) |
| 12 | `12_Patientenbeschwerde_Lorvinta_DE.eml` | PATIENT / EU (DE) | Patient e-mail: pain and clicking 14 months after Lorvinta, no revision. | llm (.eml) | NON_SERIOUS_INCIDENT · not individually reportable → **trend input** · correlation with Lorvinta signal and doc. 06 | [PubMed 36164312](https://pubmed.ncbi.nlm.nih.gov/36164312/) |
| 13 | `13_Forum_Post_Jelmoran_Stent_EN.txt` | SOCIAL_MEDIA / IE | Forum post (unverified): alleged stent thrombosis with Jelmoran, no lot, no contact details. | llm (text) | INSUFFICIENT_INFORMATION · monitoring, **verification attempt** · correlation with Jelmoran signal and coating FSN from upload test 07 | [Review of stent thrombosis with DES, PMC10571068](https://pmc.ncbi.nlm.nih.gov/articles/PMC10571068/), [MDCG 2024-1-2](https://health.ec.europa.eu/system/files/2024-01/mdcg_2024-1-2_en.pdf) |
| 14 | `14_Telefonnotiz_TAVI_unvollstaendig_DE.pdf` | HOSPITAL / EU (DE) | **Incomplete:** telephone note by the field service on AortaValve TX. "Problem with the valve", without lot, patient condition or date. | llm | INSUFFICIENT_INFORMATION → **REQUEST_INFO** · deadline continues to run from the awareness date | [NEJM 2015: leaflet thrombosis TAVI](https://www.nejm.org/doi/full/10.1056/NEJMoa1509233), [MDCG 2023-3 (awareness)](https://health.ec.europa.eu/document/download/af1433fd-ed64-4c53-abc7-612a7f16f976_en?filename=mdcg_2023-3_en_0.pdf) |
| 15 | `15_Anwenderfehler_Stent_Ballonruptur_IE_EN.pdf` | HOSPITAL / IE | **Use error:** Jelmoran balloon inflated above the rated burst pressure contrary to the IFU, rupture, no harm. | llm | NOT_DEVICE_RELATED → RA decision **NOT_REPORTABLE** (documentation, use error trend where applicable) | [MDCG 2023-3 (Use Error/Abnormal Use)](https://health.ec.europa.eu/document/download/af1433fd-ed64-4c53-abc7-612a7f16f976_en?filename=mdcg_2023-3_en_0.pdf), [FDA MAUDE](https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfMAUDE/Search.cfm) |

## Coverage of the required cases

| Requirement | Document(s) |
|---|---|
| Hospital reports / physician's letters (≥ 3) | 01, 02, 03, 10, 11, 14, 15 |
| Handwritten scan without a text layer | 03 |
| Literature: case report / registry cohort / review | 04 / 05 / 06 |
| Authorities/EUDAMED: competitor FSN / NCA request / MIR export | 07 / 08 / 09 |
| Patient complaint (.eml) | 12 |
| Social media / forum | 13 |
| Incomplete report (REQUEST_INFO) | 14 |
| Use error (NOT_REPORTABLE) | 15 |
| SPHT cluster across several documents | 01 → 02 → 03 |
| GB vs. NI split | 10 / 11 |
| Legacy MDD device | 09 |
| Language mix EN/DE/FR | 07 (FR/DE/EN), 09 (DE/EN), DE: 02, 03, 12, 14 |

## Notes

- **SPHT rule:** From 3 cases of the same lot within 90 days (or with positive SPHT indicators), the classification is upgraded to SPHT (2 days). If 01 and 02 are not uploaded beforehand, 03 alone results in "only" 10 d (death).
- **03 without Content Understanding:** Without configured CU/LLM vision, the extraction falls back to `manual` (status "manual entry"). This is intended: the case tests the scan path.
- **07** is not an incident of our own. It is meant to trigger the check "Does this also affect our devices?", because the document names the same battery cell supplier.
- **08** contains a deadline set by the authority (10-day response deadline in the letter). This is not an MIR deadline.
- **09:** Legacy devices under MDR Art. 120 are subject to MDR vigilance. The legacy flag in the seed (`DVL-ICD-VR-L`) is meant to appear as a note.
- **10/11:** Same lot, but different jurisdiction. GB → MHRA form, NI → EU MIR form via MHRA MORE.
- The references serve **only as patterns** for technical-clinical failure modes and document types. All content was reworded; no original texts, manufacturer names or patient data were taken over.

## Reference list (real, public sources)

**Regulatory**
- MDCG 2023-3, vigilance terms and examples: <https://health.ec.europa.eu/document/download/af1433fd-ed64-4c53-abc7-612a7f16f976_en?filename=mdcg_2023-3_en_0.pdf>
- MDCG 2024-1 (DSVG 00) and MDCG 2024-1-2 (DSVG coronary stents): <https://health.ec.europa.eu/document/download/dbd0d748-d646-4274-afaa-399952809389_en?filename=mdcg_2024-1_en.pdf>, <https://health.ec.europa.eu/system/files/2024-01/mdcg_2024-1-2_en.pdf>
- MHRA MORE and vigilance guidance: <https://www.gov.uk/guidance/manufacturers-online-reporting-environment-more>, <https://www.gov.uk/government/collections/medical-devices-guidance-for-manufacturers-on-vigilance>

**FSN / FSCA / recalls**
- BfArM customer information (example: coronary stent): <https://www.bfarm.de/SharedDocs/Kundeninfos/EN/11/2026/02361-26_kundeninfo_en.html>
- HPRA Safety Notices: <https://www.hpra.ie/safety-information/safety-notices>
- ANSM, pacemaker battery (Accolade family): <https://ansm.sante.fr/informations-de-securite/sous-ensemble-de-stimulateurs-cardiaques-implantables-avec-ou-sans-traitement-de-resynchronisation-crt-p-famille-accolade-accolade-proponent-essentio-altrua-crt-p-visionist-crt-p-valitude-boston-scientific>
- Swissmedic FSCA (example): <https://fsca.swissmedic.ch/mep/api/publications/Vk_20260914_018/documents/0>
- MHRA MDA/2017/018 (MoM hips): <https://www.gov.uk/drug-device-alerts/all-metal-on-metal-mom-hip-replacements-updated-advice-for-follow-up-of-patients>
- FDA recall Evera ICD: <https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfRes/res.cfm?id=148795>
- FDA MAUDE: <https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfMAUDE/Search.cfm>

**Literature and registries**
- BMJ 2016, ICD battery failures (St Jude): <https://www.bmj.com/content/355/bmj.i5571.full>
- TRAVEL registry, TAVI embolisation: <https://pubmed.ncbi.nlm.nih.gov/31230081/>
- Makkar et al., NEJM 2015, leaflet thrombosis: <https://www.nejm.org/doi/full/10.1056/NEJMoa1509233>
- Cervical disc prosthesis, migration/dislocation: <https://pubmed.ncbi.nlm.nih.gov/39816769/>, <https://pubmed.ncbi.nlm.nih.gov/40041062/>
- Fracture of titanium hip stems: <https://pmc.ncbi.nlm.nih.gov/articles/PMC11561529/>, <https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6739490/>
- Tibial debonding in total knee replacement: <https://pubmed.ncbi.nlm.nih.gov/36164312/>
- Stent thrombosis with DES, review: <https://pmc.ncbi.nlm.nih.gov/articles/PMC10571068/>
- NJR Annual Report 2024: <https://www.njrcentre.org.uk/national-joint-registry-annual-report-2024/>
- EPRD Annual Report 2024: <https://www.eprd.de/fileadmin/user_upload/Dateien/Publikationen/Berichte/AnnualReport2024-Web_2025-03-27_F.pdf>
