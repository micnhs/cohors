# Upload-Testset 2: weitere fiktive Testsignale nach realen Vorbildern

Dieses Testset ergänzt [`../upload-test/`](../upload-test/README.md) um 15 weitere Eingangsdokumente. Jedes Szenario folgt einem **öffentlich dokumentierten, realen Vorkommnismuster**, zum Beispiel aus FSN/FSCA, FDA-Rückrufen, Fallberichten oder Registerdaten. Die Quelle steht in der Spalte *Referenz*.

Alle Dokumente sind **fiktiv**. Kliniken, Personen, Zeitschriften und der Wettbewerber sind erfunden. Patienten sind pseudonymisiert („P-[pseud.]“). Aus den Referenzen wurden **keine** Texte, Hersteller- oder Patientendaten übernommen, nur das technische bzw. klinische Muster. Hersteller ist *Example Cardio-Ortho Ltd* (SRN IE-MF-000012345, Benannte Stelle 9901). Es werden ausschließlich Seed-Produkte und -Chargen aus `backend/app/seed_data/devices.json` verwendet, damit Stammdaten-Abgleich und Korrelation greifen.

**Datumsangaben sind relativ zum Erzeugungstag.** Vor einer Demo neu erzeugen, damit die Fristen aktuell sind:

```powershell
python samples\documents\upload-test-2\generate_upload_test_2.py            # heute
python samples\documents\upload-test-2\generate_upload_test_2.py --today 2026-12-01
```

Voraussetzung ist nur Pillow, für den Handschrift-Scan. Unter Windows werden die Schriften *Ink Free* bzw. *Segoe Print* genutzt, sonst die Standardschrift. Die Text-PDFs haben eine echte Textebene. `03_…_SCAN_DE.pdf` ist ein reines Bild-PDF **ohne** Textebene.

## Upload

Signal-Eingang → **Datei-Upload** → Quelle (sourceType), Jurisdiktion und Kenntnisdatum wählen, Datei auswählen, Senden. Alternativ per API (multipart), siehe [Upload-Testset 1](../upload-test/README.md#upload-in-der-ui).

**Kenntnisdatum (awarenessDate) = Upload-Tag**, sofern nicht anders angegeben. Die Frist läuft ab diesem Datum (Art. 87 MDR / UK MDR 2002 Part 4A).

**Reihenfolge:** **01 → 02 → 03** nacheinander hochladen (SPHT-Cluster). 10 und 11 direkt nacheinander (GB/NI-Split). Die übrigen Dokumente in beliebiger Reihenfolge.

## Dokumente und erwartete Ergebnisse

Abkürzungen: **10 T** = Tod oder unerwartete schwerwiegende Verschlechterung (DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION, 10 Tage). **15 T** = sonstiges schwerwiegendes Vorkommnis (OTHER_SERIOUS_INCIDENT, 15 Tage). **SPHT** = schwerwiegende Gefahr für die öffentliche Gesundheit (2 Tage). **Trend** = Art. 88 MDR. Die Extraktion *llm* bedeutet Textebene bzw. Text mit LLM-Extraktion. *cu* bedeutet Scan/Bild über Content Understanding; ohne CU-Konfiguration ist der Fallback `manual`.

| # | Datei | Quelle / Jurisdiktion | Szenario | Extraktion | Erwartetes Ergebnis (Kategorie · Frist · Kanal · Korrelation) | Referenz (reales Muster) |
|---|---|---|---|---|---|---|
| 01 | `01_Arztbrief_ICD_Batterie_Cluster1_IE_EN.pdf` | HOSPITAL / IE | Arztbrief (Cork, EN): Dunvoral ICD, Lot **DVL-2507-018**. Rasche Batterieerschöpfung (< 24 h nach ERI) nach 11 Monaten, Verlust der Schocktherapie, Beinahe-Synkope, dringender Aggregatwechsel. | llm | 10 T · HPRA · SPHT-Cluster 1/3 (Lot DVL-2507-018) | [BMJ 2016: Lithium-Cluster St Jude ICD](https://www.bmj.com/content/355/bmj.i5571.full) |
| 02 | `02_Device_Ambulanz_ICD_Batterie_Cluster2_DE.pdf` | HOSPITAL / EU (DE) | Device-Ambulanz-Bericht (DE): gleiche Charge, schrittmacherabhängige Patientin, Aggregat nach 9 Monaten erschöpft, Bradykardie, Synkope mit Sturz, Notfallwechsel. | llm | 10 T · EUDAMED · Cluster 2/3, Korrelation mit 01 (gleiche Charge) | [ANSM: Herzschrittmacher-Batterie (Accolade-Familie)](https://ansm.sante.fr/informations-de-securite/sous-ensemble-de-stimulateurs-cardiaques-implantables-avec-ou-sans-traitement-de-resynchronisation-crt-p-famille-accolade-accolade-proponent-essentio-altrua-crt-p-visionist-crt-p-valitude-boston-scientific) |
| 03 | `03_Handschrift_ICD_Tod_Cluster3_SCAN_DE.pdf` | HOSPITAL / EU (DE) | **Handschriftliches Formblatt als Scan** (Bild-PDF ohne Textebene): Patient tot aufgefunden, VF erkannt, kein Schock (Batterie erschöpft), „3. Fall dieser Charge“. | **cu** (Scan) | **SPHT · 2 T** · EUDAMED · 3 Fälle gleiche Charge innerhalb von 90 Tagen → Fälle 01/02 verknüpft, FSCA-Vorschlag | [BMJ 2016 (Todesfälle bei Batterieausfall)](https://www.bmj.com/content/355/bmj.i5571.full), [MDCG 2023-3 (SPHT)](https://health.ec.europa.eu/document/download/af1433fd-ed64-4c53-abc7-612a7f16f976_en?filename=mdcg_2023-3_en_0.pdf) |
| 04 | `04_Literatur_Fallbericht_SpinaDisc_Migration_EN.pdf` | LITERATURE / EU | Fallbericht: SpinaDisc C (SDC-2025-005), anteriore Migration mit Dysphagie, Revision. | llm | 15 T · EUDAMED · Korrelation mit Bestands-Signal Migration; **Zertifikatswarnung** (NB9901-TE-2021-0077 läuft bald ab) | [PubMed 39816769](https://pubmed.ncbi.nlm.nih.gov/39816769/), [PubMed 40041062](https://pubmed.ncbi.nlm.nih.gov/40041062/) |
| 05 | `05_Literatur_Registerkohorte_Gelvaro_Schaftbruch_EN.pdf` | LITERATURE / EU | Registerkohorte: Gelvaro Pro mit erhöhter Revisionsrate durch Schaftbruch (Outlier gegenüber Klassen-Benchmark), keine Einzelfälle. | llm | NO_INDIVIDUAL_INCIDENT → **Trend-Kandidat** (Art. 88, 15 T, EUDAMED) · Korrelation mit Gelvaro-Signalen, Upload-Test 05, Dok. 10/11 | [NJR Annual Report 2024](https://www.njrcentre.org.uk/national-joint-registry-annual-report-2024/), [EPRD Annual Report 2024](https://www.eprd.de/fileadmin/user_upload/Dateien/Publikationen/Berichte/AnnualReport2024-Web_2025-03-27_F.pdf), [PMC11561529](https://pmc.ncbi.nlm.nih.gov/articles/PMC11561529/) |
| 06 | `06_Literatur_Review_Lorvinta_Tibia_Debonding_EN.pdf` | LITERATURE / EU | Systematisches Review: aseptische Lockerung der Tibiakomponente (Zement-Implantat-Debonding) mit Lorvinta als Signal. | llm | NO_INDIVIDUAL_INCIDENT · Signalbewertung, PSUR/IFU-Prüfung · Korrelation mit Lorvinta-Signal, Upload-Test 06, Dok. 12 | [PubMed 36164312 (Tibia-Debonding)](https://pubmed.ncbi.nlm.nih.gov/36164312/) |
| 07 | `07_FSN_Wettbewerber_ICD_Batterie_FR_DE_EN.pdf` | AUTHORITY / EU | **Sprachmix FR/DE/EN:** FSN eines fiktiven Wettbewerbers (vorzeitige Batterieentladung, gleicher Zellenlieferant). | llm | NOT_AN_INCIDENT (NO_INDIVIDUAL_INCIDENT) · kein MIR · **Übertragbarkeit prüfen**, Korrelation mit Cluster 01–03 | [BfArM Kundeninformation (FSN-Format)](https://www.bfarm.de/SharedDocs/Kundeninfos/EN/11/2026/02361-26_kundeninfo_en.html), [Swissmedic FSCA](https://fsca.swissmedic.ch/mep/api/publications/Vk_20260914_018/documents/0) |
| 08 | `08_HPRA_Auskunftsersuchen_TAVI_Migration_IE_EN.pdf` | AUTHORITY / IE | HPRA-Auskunftsersuchen (Art. 89 MDR) zu AortaValve TX, Lot AVTX-2025-058 (Klappenembolisation), mit Antwortfrist 10 Tage. | llm | kein neues Vorkommnis · **Behördenanfrage**, Antwortfrist laut Schreiben · Korrelation mit TAVI-Signal und Upload-Test 08 | [TRAVEL-Register, PubMed 31230081](https://pubmed.ncbi.nlm.nih.gov/31230081/), [HPRA Safety Notices](https://www.hpra.ie/safety-information/safety-notices) |
| 09 | `09_EUDAMED_MIR_Export_Legacy_ICD_MDD_DE_EN.pdf` | EUDAMED / EU | MIR-Export (DE+EN) für **Legacy-Gerät** Dunvoral ICD (MDD), DVL-ICD-VR-L, Lot DVL-1910-005, Zertifikat NB9901-MDD-2019-0042. Von der BfArM weitergeleitet: Taschenerwärmung, rasche Batterieentladung binnen 48 h (niederohmiger Strompfad), Bradykardie, Krankenhausaufnahme. | llm | 10 T · EUDAMED · **Legacy-Hinweis** (Art. 120 MDR, MDR-Vigilanz gilt) | [FDA Recall Evera ICD (niederohmiger Pfad)](https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfRes/res.cfm?id=148795), [MDCG 2023-3](https://health.ec.europa.eu/document/download/af1433fd-ed64-4c53-abc7-612a7f16f976_en?filename=mdcg_2023-3_en_0.pdf) |
| 10 | `10_Incident_Report_Gelvaro_Schaftbruch_GB_EN.pdf` | HOSPITAL / **GB** | Leeds: Schaft-/Halsbruch Gelvaro Pro, Lot **GLVR-2025-033**, Revision. | llm | 15 T · **MHRA_MORE**, Formular **MHRA_GB_MIR** (UK MDR 2002 Part 4A) | [MHRA MORE](https://www.gov.uk/guidance/manufacturers-online-reporting-environment-more), [PMC6739490](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6739490/) |
| 11 | `11_Incident_Report_Gelvaro_Schaftbruch_NI_EN.pdf` | HOSPITAL / **NI** | Belfast: gleiches Muster, gleiche Charge GLVR-2025-033. | llm | 15 T · **MHRA_MORE**, aber **EU-Formular MIR_7_3_1** (Windsor Framework) · kein Duplikat von 10 (anderer Patient), Korrelation 10↔11 und mit 05 | [MHRA Vigilance Guidance](https://www.gov.uk/government/collections/medical-devices-guidance-for-manufacturers-on-vigilance), [MHRA MDA/2017/018](https://www.gov.uk/drug-device-alerts/all-metal-on-metal-mom-hip-replacements-updated-advice-for-follow-up-of-patients) |
| 12 | `12_Patientenbeschwerde_Lorvinta_DE.eml` | PATIENT / EU (DE) | Patienten-E-Mail: Schmerzen und Klicken 14 Monate nach Lorvinta, keine Revision. | llm (.eml) | NON_SERIOUS_INCIDENT · nicht einzeln meldepflichtig → **Trend-Input** · Korrelation mit Lorvinta-Signal und Dok. 06 | [PubMed 36164312](https://pubmed.ncbi.nlm.nih.gov/36164312/) |
| 13 | `13_Forum_Post_Jelmoran_Stent_EN.txt` | SOCIAL_MEDIA / IE | Forumsbeitrag (unverifiziert): angebliche Stentthrombose mit Jelmoran, keine Charge, keine Kontaktdaten. | llm (Text) | INSUFFICIENT_INFORMATION · Monitoring, **Verifizierungsversuch** · Korrelation mit Jelmoran-Signal und Beschichtungs-FSN aus Upload-Test 07 | [Review Stentthrombose DES, PMC10571068](https://pmc.ncbi.nlm.nih.gov/articles/PMC10571068/), [MDCG 2024-1-2](https://health.ec.europa.eu/system/files/2024-01/mdcg_2024-1-2_en.pdf) |
| 14 | `14_Telefonnotiz_TAVI_unvollstaendig_DE.pdf` | HOSPITAL / EU (DE) | **Unvollständig:** Telefonnotiz des Außendiensts zu AortaValve TX. „Problem mit der Klappe“, ohne Lot, Patientenzustand oder Datum. | llm | INSUFFICIENT_INFORMATION → **REQUEST_INFO** · Frist läuft weiter ab Kenntnisdatum | [NEJM 2015: Segelthrombose TAVI](https://www.nejm.org/doi/full/10.1056/NEJMoa1509233), [MDCG 2023-3 (Kenntnisnahme)](https://health.ec.europa.eu/document/download/af1433fd-ed64-4c53-abc7-612a7f16f976_en?filename=mdcg_2023-3_en_0.pdf) |
| 15 | `15_Anwenderfehler_Stent_Ballonruptur_IE_EN.pdf` | HOSPITAL / IE | **Anwenderfehler:** Jelmoran-Ballon entgegen IFU über den Rated Burst Pressure inflatiert, Ruptur, kein Schaden. | llm | NOT_DEVICE_RELATED → RA-Entscheidung **NOT_REPORTABLE** (Dokumentation, ggf. Trend Use Error) | [MDCG 2023-3 (Use Error/Abnormal Use)](https://health.ec.europa.eu/document/download/af1433fd-ed64-4c53-abc7-612a7f16f976_en?filename=mdcg_2023-3_en_0.pdf), [FDA MAUDE](https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfMAUDE/Search.cfm) |

## Abdeckung der geforderten Fälle

| Anforderung | Dokument(e) |
|---|---|
| Krankenhausberichte / Arztbriefe (≥ 3) | 01, 02, 03, 10, 11, 14, 15 |
| Handschriftlicher Scan ohne Textebene | 03 |
| Literatur: Fallbericht / Registerkohorte / Review | 04 / 05 / 06 |
| Behörden/EUDAMED: Wettbewerber-FSN / NCA-Anfrage / MIR-Export | 07 / 08 / 09 |
| Patientenbeschwerde (.eml) | 12 |
| Social Media / Forum | 13 |
| Unvollständige Meldung (REQUEST_INFO) | 14 |
| Anwenderfehler (NOT_REPORTABLE) | 15 |
| SPHT-Cluster über mehrere Dokumente | 01 → 02 → 03 |
| GB- vs. NI-Split | 10 / 11 |
| Legacy-MDD-Produkt | 09 |
| Sprachmix EN/DE/FR | 07 (FR/DE/EN), 09 (DE/EN), DE: 02, 03, 12, 14 |

## Hinweise

- **SPHT-Regel:** Ab 3 Fällen derselben Charge innerhalb von 90 Tagen (oder bei positiven SPHT-Indikatoren) wird auf SPHT (2 Tage) hochgestuft. Werden 01 und 02 nicht vorher hochgeladen, ergibt 03 allein „nur“ 10 T (Tod).
- **03 ohne Content Understanding:** Ohne konfiguriertes CU/LLM-Vision fällt die Extraktion auf `manual` zurück (Status „manuelle Erfassung“). Das ist so beabsichtigt: Der Fall testet den Scan-Pfad.
- **07** ist kein eigenes Vorkommnis. Es soll die Prüfung „Betrifft das auch unsere Produkte?“ auslösen, weil derselbe Batteriezellenlieferant im Dokument genannt wird.
- **08** enthält eine Frist der Behörde (10 Tage Antwortfrist im Schreiben). Das ist keine MIR-Frist.
- **09:** Legacy-Produkte nach Art. 120 MDR unterliegen der MDR-Vigilanz. Der Legacy-Flag im Seed (`DVL-ICD-VR-L`) soll als Hinweis erscheinen.
- **10/11:** Gleiche Charge, aber unterschiedliche Jurisdiktion. GB → MHRA-Formular, NI → EU-MIR-Formular über MHRA MORE.
- Die Referenzen dienen **nur als Muster** für technisch-klinische Fehlerbilder und Dokumenttypen. Alle Inhalte wurden neu formuliert; es wurden keine Originaltexte, Herstellernamen oder Patientendaten übernommen.

## Referenzliste (reale, öffentliche Quellen)

**Regulatorisch**
- MDCG 2023-3, Vigilanz-Begriffe und Beispiele: <https://health.ec.europa.eu/document/download/af1433fd-ed64-4c53-abc7-612a7f16f976_en?filename=mdcg_2023-3_en_0.pdf>
- MDCG 2024-1 (DSVG 00) und MDCG 2024-1-2 (DSVG Koronarstents): <https://health.ec.europa.eu/document/download/dbd0d748-d646-4274-afaa-399952809389_en?filename=mdcg_2024-1_en.pdf>, <https://health.ec.europa.eu/system/files/2024-01/mdcg_2024-1-2_en.pdf>
- MHRA MORE und Vigilanz-Leitfaden: <https://www.gov.uk/guidance/manufacturers-online-reporting-environment-more>, <https://www.gov.uk/government/collections/medical-devices-guidance-for-manufacturers-on-vigilance>

**FSN / FSCA / Rückrufe**
- BfArM Kundeninformation (Beispiel Koronarstent): <https://www.bfarm.de/SharedDocs/Kundeninfos/EN/11/2026/02361-26_kundeninfo_en.html>
- HPRA Safety Notices: <https://www.hpra.ie/safety-information/safety-notices>
- ANSM, Herzschrittmacher-Batterie (Accolade-Familie): <https://ansm.sante.fr/informations-de-securite/sous-ensemble-de-stimulateurs-cardiaques-implantables-avec-ou-sans-traitement-de-resynchronisation-crt-p-famille-accolade-accolade-proponent-essentio-altrua-crt-p-visionist-crt-p-valitude-boston-scientific>
- Swissmedic FSCA (Beispiel): <https://fsca.swissmedic.ch/mep/api/publications/Vk_20260914_018/documents/0>
- MHRA MDA/2017/018 (MoM-Hüften): <https://www.gov.uk/drug-device-alerts/all-metal-on-metal-mom-hip-replacements-updated-advice-for-follow-up-of-patients>
- FDA Recall Evera ICD: <https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfRes/res.cfm?id=148795>
- FDA MAUDE: <https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfMAUDE/Search.cfm>

**Literatur und Register**
- BMJ 2016, ICD-Batterieausfälle (St Jude): <https://www.bmj.com/content/355/bmj.i5571.full>
- TRAVEL-Register, TAVI-Embolisation: <https://pubmed.ncbi.nlm.nih.gov/31230081/>
- Makkar et al., NEJM 2015, Segelthrombose: <https://www.nejm.org/doi/full/10.1056/NEJMoa1509233>
- Zervikale Bandscheibenprothese, Migration/Dislokation: <https://pubmed.ncbi.nlm.nih.gov/39816769/>, <https://pubmed.ncbi.nlm.nih.gov/40041062/>
- Bruch von Titan-Hüftschäften: <https://pmc.ncbi.nlm.nih.gov/articles/PMC11561529/>, <https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6739490/>
- Tibia-Debonding Knie-TEP: <https://pubmed.ncbi.nlm.nih.gov/36164312/>
- Stentthrombose DES, Review: <https://pmc.ncbi.nlm.nih.gov/articles/PMC10571068/>
- NJR Annual Report 2024: <https://www.njrcentre.org.uk/national-joint-registry-annual-report-2024/>
- EPRD Annual Report 2024: <https://www.eprd.de/fileadmin/user_upload/Dateien/Publikationen/Berichte/AnnualReport2024-Web_2025-03-27_F.pdf>
