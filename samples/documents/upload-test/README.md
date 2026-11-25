# Upload-Testset: fiktive Eingangsdokumente für den Datei-Upload

Alle Dokumente sind **fiktiv** und enthalten keine echten Personendaten. Sie verwenden ausschließlich Seed-Produkte und -Chargen aus `samples/seed/devices.json`, damit Stammdaten-Abgleich und Korrelation greifen. Hersteller ist *Example Cardio-Ortho Ltd* (SRN IE-MF-000012345).

**Datumsangaben sind relativ zum Erzeugungstag.** Vor einer Demo neu erzeugen, damit die Fristen aktuell sind:

```powershell
python samples\documents\upload-test\generate_upload_test.py            # heute
python samples\documents\upload-test\generate_upload_test.py --today 2026-12-01
```

Voraussetzung ist nur Pillow (für den Scan und das Fax-Bild). Die Text-PDFs werden ohne Zusatzbibliothek erzeugt und haben eine echte Textebene.

## Upload in der UI

Signal-Eingang → **Datei-Upload** → Quelle, Jurisdiktion und Kenntnisdatum wählen, Datei auswählen, Senden. Rolle MedicalReviewer, RAReviewer, PRRC oder Admin. Auf Azure dauert die Pipeline je Dokument ca. 5–6 Minuten (Status RECEIVED → PROCESSED).

Alternativ per API (multipart):

```powershell
curl.exe -k -H "Authorization: Bearer <token>" -F "file=@01_S02_Arztbrief_Stentthrombose_Tod_DE.pdf" `
  -F sourceType=HOSPITAL -F jurisdiction=EU -F awarenessDate=<heute> https://<host>/api/signals/upload
```

**Kenntnisdatum (awarenessDate) = Upload-Tag**, sofern nicht anders angegeben. Die Frist läuft ab diesem Datum (Art. 87 MDR).

## Dokumente und erwartete Ergebnisse

Die Extraktionsmethode entspricht `EXTRACTION_MODE=auto`:
- **llm**: Text-PDF/TXT/EML, Feldextraktion durch das Intake-Modell.
- **cu**: Scan bzw. Bild ohne Textebene, über Content Understanding (`CU_ENABLED=true`, Azure-Standard). Ohne CU greift der Fallback `llm_vision` bzw. `manual` (lokal ohne Modell).

| # | Datei | Quelle (`sourceType`) / Jurisdiktion | Szenario | Extraktion | Erwartetes Ergebnis |
|---|---|---|---|---|---|
| 1 | `01_S02_Arztbrief_Stentthrombose_Tod_DE.pdf` | `HOSPITAL` / `EU` | **S02** – Arztbrief Klinikum Musterstadt (DE): Jelmoran DES, Lot JLD-2025-139, akute Stent-Thrombose am Folgetag, STEMI, Tod | llm | **DEATH_OR_SERIOUS_DETERIORATION**, Frist **10 Tage**, Kanal **EUDAMED**, MIR_INITIAL. Korrelation: SAME_LOT JLD-2025-139 (historisch); keine SPHT, da kein positiv belegter Cluster |
| 2 | `02_S11_Haendlermeldung_Stent_Duplikat_DE.pdf` | `EUDAMED` (wie Mustersignal S11) / `EU` | **S11** – Händlermeldung desselben Ereignisses (gleiches Produkt, Lot, Ereignisdatum, 68 J. männlich) | llm | **DUPLICATE** von Dokument 1 (gleiches Gerät, Ereignisdatum ±1 Tag, gleicher Patientendeskriptor). Kein neuer Fall; Signal wird dem S02-Fall als DUPLICATE verknüpft. **Nach Dokument 1 hochladen.** |
| 3 | `03_Discharge_Letter_TAVI_Valve_Thrombosis_IE_EN.pdf` | `HOSPITAL` / `IE` | Entlassungsbrief Dublin (EN): AortaValve TX, Lot AVTX-2025-047, Klappenthrombose, Hospitalisierung, Antikoagulation | llm | **SERIOUS_INCIDENT** (Hospitalisierung/Intervention zur Vermeidung eines Dauerschadens), Frist **15 Tage**, Kanal **HPRA**. Korrelation zu S01 (Klappenthrombose AortaValve TX); Hinweis „in IFU gelistet“ → Prüfung erwartete Nebenwirkung/Trend |
| 4 | `04_Kurzbrief_ICD_Batterie_SCAN_DE.pdf` | `HOSPITAL` / `EU` | **Scan ohne Textebene** – Kurzarztbrief: Dunvoral ICD, Lot DVL-2505-033, Batterie-Frühentladung, stationärer Aggregatwechsel | **cu** (ohne CU: `llm_vision`, lokal `manual`) | **DEATH_OR_SERIOUS_DETERIORATION** (schwerwiegende Verschlechterung, chirurgischer Eingriff), Frist **10 Tage**, **EUDAMED**. Korrelation: Cluster gleiche Charge mit S03a–c → ggf. **SPHT**/FSCA-Vorschlag, wenn S03-Signale bereits eingespielt sind |
| 5 | `05_Literatur_Fallbericht_Gelvaro_Schaftbruch_EN.pdf` | `LITERATURE` / `EU` | Fallbericht (fiktives Journal, `doi:10.0000/jfacr.<Jahr>.1123`): Gelvaro Pro, Lot GLVR-2025-015, Ermüdungsbruch, Revision | llm | Einzelfall aus Literatur → **SERIOUS_INCIDENT**, Frist **15 Tage**, **EUDAMED** (sofern nicht bereits gemeldet). Korrelation zu S04a (QS-Ermüdungsbruch) und S04b (Feldbruch) gleiche Charge |
| 6 | `06_Literatur_Registerstudie_Lorvinta_Kohorte_EN.pdf` | `LITERATURE` / `EU` | Register-Kohortenstudie (n = 61.408), Lorvinta Revisionsrate 3,1 % vs. 2,6 %, kein Einzelfall | llm | **NOT_AN_INCIDENT** (keine Einzelmeldung), keine Frist. **Trend-/PSUR-Input** (Literaturabschnitt); Korrelation zu S05 (Literatur Lorvinta) |
| 7 | `07_EUDAMED_FSN_Wettbewerber_Koronarstent_EN.pdf` | `AUTHORITY` / `EU` | EUDAMED-FSN eines **anderen Herstellers** (Nordlicht Vascular, fiktiv): Stent-Thrombosen durch Beschichtungsfehler, gleiche EMDN wie Jelmoran DES | llm | **NOT_AN_INCIDENT** (kein eigenes Produkt), keine Frist. **Prüfauftrag** Übertragbarkeit (Beschichtung/Lieferkette); Korrelation zu Stent-Thrombosen Jelmoran DES (S02) |
| 8 | `08_EUDAMED_MIR_Export_TAVI_Migration_FR_EN.pdf` | `EUDAMED` / `EU` | EUDAMED-MIR-Export (fiktiv), von ANSM weitergeleitete Anwendermeldung: AortaValve TX, Lot AVTX-2025-058, Klappenmigration, Notfall-OP, ICU | llm | **DEATH_OR_SERIOUS_DETERIORATION** (lebensbedrohlich, unerwartet), Frist **10 Tage** ab Kenntnis (Exportdatum), **EUDAMED**. Korrelation: SAME_LOT AVTX-2025-058 mit S10b (NI, Migration) |
| 9 | `09_Fax_SpinaDisc_Migration_GB_EN.png` | `HOSPITAL` / `GB` | **Bild/Fax** (PNG): SpinaDisc C, Lot SDC-2025-012, Migration, Dysphagie, Revision | **cu** (ohne CU: `llm_vision`) | **SERIOUS_INCIDENT**, Frist **15 Tage**, Kanal **MHRA_MORE**. Korrelation SAME_LOT mit S10a; Zertifikat NB9901-TE-2021-0077 läuft bald ab → Pre-Check-**Warnung** |

### Hinweise

- **Reihenfolge für den Duplikat-Test:** zuerst Dokument 1, nach Abschluss der Pipeline Dokument 2.
- **Duplikaterkennung** prüft gleiches Gerät, Ereignisdatum ±1 Tag und gleichen Patientendeskriptor (Alter/Geschlecht) bzw. Textähnlichkeit. Liegen in der Umgebung bereits S02-Fälle mit einem Ereignisdatum innerhalb ±1 Tag vor (z. B. per `inject.py` am selben Tag erzeugt), wird auch Dokument 1 als Duplikat erkannt.
- **Kritikalität ist ein KI-Vorschlag.** Medical- und Verifier-Modell können abweichen; die konservative Auflösung übernimmt dann die strengere Kategorie und die kürzere Frist. Die Tabelle beschreibt die fachlich erwartete Einstufung.
- **Extraktion:** Methode, Modell bzw. Analyzer und Konfidenzen je Feld stehen in der Fallansicht (`extractionMethod`) und im Ledger.
