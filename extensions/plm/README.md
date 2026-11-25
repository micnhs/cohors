# PLM-Simulation (geplante Ausbaustufe) – SYNTHETISCHE DATEN

> **Status: geplant / Simulation.** Dieses Verzeichnis gehört zur geplanten Ausbaustufe aus
> [docs/Ausbaustufe_Fabric_Zugriffsschicht_PLM_ERP.md](../../docs/Ausbaustufe_Fabric_Zugriffsschicht_PLM_ERP.md).
> Es ist **kein** Teil des laufenden Pilots: Backend, Agenten, Fabric-Setup und Infra greifen nicht darauf zu.
> Alle Daten sind **synthetisch und fiktiv** (`data_origin = SYNTHETIC`). Sie stammen aus keinem realen PLM-System.

## Zweck

Ein herstellerneutraler PLM-Auszug für **Gelvaro Pro (GLVR-STEM-12)** wird als
**Open-Mirroring-Landing-Zone** für OneLake erzeugt. Damit lässt sich die erste Zusatzquelle der Ausbaustufe
ohne echtes PLM-System durchspielen. Ziel ist die Prüffrage
„Gab es für Los **GLVR-2025-015** eine wirksame Konstruktions- oder Prozessänderung an einem Merkmal,
das die Gefährdung *Ermüdungsbruch Schaft* (HAZ-GLVR-02) beherrscht?“

Die Daten machen diese Hypothese **prüfbar**. Sie **beweisen sie nicht**. Ob ein Kausalzusammenhang besteht,
bewerten Medical/RA und das QM-System (CAPA-2025-0117), nicht die Daten.

## Inhalt

| Datei | Zweck |
|---|---|
| `generate_plm_testdata.py` | Erzeugt den Datensatz deterministisch (nur Standardbibliothek; `--seed`, Standard 20251114). Schreibt `landing_zone_out/`. |
| `landing_zone_out/` | Erzeugte Landing Zone (27 Dateien, 85 Zeilen, ca. 32 KB), inklusive `manifest.json` mit SHA-256 je Datei. Wird eingecheckt; ein Test prüft die Übereinstimmung mit dem Generator. |
| `upload_landing_zone.py` | Upload nach OneLake. **Standard ist ein Dry-Run**; hochgeladen wird nur mit `--execute`. Nie überschreiben, Manifest- und Prüfsummenkontrolle. |
| [`UPLOAD.md`](UPLOAD.md) | Kurzanleitung für Infra: Upload erst nach grünem Fabric-Nachweis. |
| `tests/test_plm_testdata.py` | 16 Integritätstests (Format, referenzielle Integrität, Wirksamkeit, Negativkontrollen, Determinismus, Upload-Schutz). |
| [`ontology/`](ontology/README.md) | Entwurf der Ontologie-Erweiterung (Part, PartRevision, ChangeOrder …) und ihrer Beziehungen zu Lot/Device/Signal. |

```powershell
python extensions\plm\generate_plm_testdata.py           # Landing Zone neu erzeugen
python -m pytest extensions\plm\tests -q                 # Integritätstests
python extensions\plm\upload_landing_zone.py --workspace-id <GUID> --mirrored-db-id <GUID>   # Dry-Run
```

## Herstellerneutrales PLM-Modell (Schema `plm`)

| Tabelle | Schlüssel | Inhalt |
|---|---|---|
| `part` | `part_id` | Teile, Baugruppen, Merkmale und Arbeitspläne (`part_type` ASSEMBLY/COMPONENT/FEATURE/PROCESS_PLAN), Material, Lieferant, Zeichnung; `basic_udi_di` nur bei ASSEMBLY als Brücke zu `DeviceMaster` |
| `part_revision` | `revision_id` | Revisionen mit Lebenszyklus (IN_REVIEW → RELEASED → SUPERSEDED), Freigabedatum, freigebende Änderung |
| `bom_line` | `bom_line_id` | eBOM (Konstruktion) und mBOM (Fertigung mit Arbeitsgang M10–M40) |
| `process_parameter` | `parameter_id` | Sollwerte und Grenzen je Arbeitsplanrevision, z. B. Übergangsradius 2,00 mm (1,80–2,20), Werkzeugwechsel 1000 Teile, Alpha-Case ≤ 5 µm |
| `change_item` | `change_id` | ECR, ECO, befristete Abweichung (DEVIATION), Lieferantenänderung (SUPPLIER_CHANGE); Status, CAPA-Bezug |
| `change_effectivity` | `effectivity_id` | Wirksamkeit nach **Los** (`lot_number`) oder **Datum** (`date_from`/`date_to`, bezogen auf das Herstelldatum des Loses) |
| `change_affected_item` | `affected_id` | Betroffene Teile, Revisionen und Parameter einer Änderung |
| `material`, `supplier` | `material_id`, `supplier_id` | Werkstoffe (Normbezug) und Lieferanten (Qualifikationsstatus) |
| `design_verification` | `dv_result_id` | Ergebnisse der Design-Verifikation (DV-GLVR-01 Schaftermüdung ISO 7206-4, DV-GLVR-02 Halsbereich ISO 7206-6) und Rückstellmuster-Prüfung |
| `document_ref` | `doc_ref_id` | Verweise auf die technische Dokumentation TD-GLVR-01…06 (MDR Anhang II/III); Dokumentinhalte bleiben im Dokumentensystem |
| `risk_ref` | `risk_ref_id` | Verweise auf die Risikoakte (ISO 14971, TD-GLVR-03): welches Teil, welcher Parameter und welche Änderung welche Gefährdung beherrscht oder berührt |

Alle Tabellen haben die Spalten `data_origin` (immer `SYNTHETIC`) und `source_modified_at`.
Diese Spalte trägt den Quellzeitstempel für den Frische-Vertrag.

## Szenario und Kontrollen

Wiederverwendet werden die fiktiven IDs aus dem Cohors-Seed (`backend/app/seed_data/devices.json`, `technical_data.json`):
Lose, Herstelldaten, Gefährdungen HAZ-GLVR-02/-07, DV-Tests, TD-Dokumente und CAPA-2025-0117.
Ein Test prüft die Übereinstimmung mit dem Seed.

| Los / Produkt | PLM-Befund (synthetisch) | Rolle im Test |
|---|---|---|
| **GLVR-2025-015** | `DEV-GLVR-2025-002`: befristete Abweichung „Werkzeugwechsel M20 nach 1400 statt 1000 Teilen“, wirksam nur für dieses Los; berührt Parameter `PP-GLVR-B-04`, der HAZ-GLVR-02 beherrscht. Rückstellmuster-Prüfung FAIL (Bruch bei 4,1 Mio. Zyklen). | Hypothese **prüfbar** |
| GLVR-2024-077 | keine wirksame Änderung | Negativkontrolle (sauberes Los) |
| GLVR-2025-033 | `CR-GLVR-2025-012`: Plasmabrennerwechsel Beschichtung; betrifft HAZ-GLVR-07 (Lockerung), nicht HAZ-GLVR-02 | Störfaktor/Negativkontrolle für die Bruch-Hypothese |
| Lorvinta LRV-CR-4 (3 Lose) | Teile und Revisionen, keine Änderungen | Negativkontrolle (Produkt ohne Änderung) |
| `ECO-GLVR-2025-011` (CAPA-Folge) | Arbeitsplan Rev. C, wirksam ab 2025-12-01 | Prüft, dass die CAPA-Änderung **nicht rückwirkend** auf alte Lose wirkt |

Die im Seed genannte verkürzte Beizzeit liegt bewusst **nicht** im PLM-Auszug.
Die Ist-Prozessdaten gehören zu ERP/MES (siehe ERP-Skizze im Konzept). Das zeigt, dass PLM allein die Ursache nicht vollständig belegt.

Die Landing Zone enthält eine Erstladung `00000000000000000001.csv`, ohne `__rowMarker__`; laut Learn wird die Datei dann als Insert behandelt.
Für `change_item` und `part_revision` folgt eine inkrementelle Datei `00000000000000000002.csv` mit `__rowMarker__ = 1` (Update) als letzter Spalte.
Sie bildet die Freigabe von ECO-GLVR-2025-011 ab.

## Abbildung auf kommerzielle PLM-Systeme `[verify]`

Diese Zuordnung dient nur der Orientierung und ist **nicht gegen eine konkrete Installation geprüft**.
Objektnamen hängen von Version, Datenmodell-Anpassung und Lizenz ab. Vor einem echten Anschluss gilt:
Mapping mit dem PLM-Team und der Hersteller-Dokumentation verifizieren.

| Neutral | Siemens Teamcenter | PTC Windchill | Dassault 3DEXPERIENCE | Aras Innovator |
|---|---|---|---|---|
| `part` / `part_revision` | Item / Item Revision `[verify]` | WTPart (Iteration/Version) `[verify]` | Physical Product / VPMReference `[verify]` | Part (Generation/Revision) `[verify]` |
| `bom_line` | BOM Line (BOM View Revision) `[verify]` | WTPartUsageLink `[verify]` | Instance (Product Structure) `[verify]` | Part BOM `[verify]` |
| `change_item` (ECR/ECO) | Change Request / Change Notice `[verify]` | Change Request / Change Notice / Change Task `[verify]` | Change Request / Change Order / Change Action `[verify]` | ECR / ECN / Express ECO `[verify]` |
| `change_item` (Deviation) | Deviation/Waiver (konfigurationsabhängig) `[verify]` | Variance (Deviation/Waiver) `[verify]` | konfigurationsabhängig `[verify]` | konfigurationsabhängig `[verify]` |
| `change_effectivity` | Effectivity (Unit/Date) `[verify]` | Effectivity (Date/Lot/Serial) `[verify]` | Effectivity (Configuration) `[verify]` | Effectivity (Lösungsabhängig) `[verify]` |
| `document_ref` | Dataset / Document Revision `[verify]` | WTDocument `[verify]` | Document `[verify]` | Document `[verify]` |

## Grenzen

- Nur synthetische Daten. Kein IP-Schutz nötig, aber **echte PLM-Daten** brauchen Klassifizierung,
  Zugriffsmodell und Labels in Fabric (siehe Konzept, Abschnitt Governance).
- Das CSV-Format und `_metadata.json` folgen
  [Open mirroring landing zone requirements](https://learn.microsoft.com/fabric/mirroring/open-mirroring-landing-zone-format).
  Noch nicht live geprüft (`[verify]` beim ersten Upload):
  - Annahme der CSV-Variante mit `SchemaDefinition`.
  - Spaltenreihenfolge der Erstladung ohne `__rowMarker__`.
  - Typzuordnung `IDate`/`DateTime`.
- Kein Agent und kein Backend-Pfad nutzt diese Daten. Für eine Nutzung gelten die Prinzipien des Konzepts:
  - Snapshot in SQL.
  - Kein PLM-Zugriff für den Medical Verifier.
  - Fristen nie von PLM abhängig.
