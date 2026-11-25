# Demo-Daten und Eingangssignale

Fallbeispiele, Personen, Kliniken, Hersteller und Produkte in diesen Demo-Daten sind **fiktiv**; Ähnlichkeiten mit
realen Einrichtungen, Unternehmen oder Produkten sind nicht beabsichtigt. Der Hersteller ist
*Example Cardio-Ortho Ltd* (SRN `IE-MF-000012345`), die Benannte Stelle NB 9901.

Nicht fiktiv sind die IMDRF-Codes mit ihren offiziellen englischen Begriffen (u. a. in `seed/imdrf_codes.json`) und die
Bezüge auf MDR und MDCG-Leitlinien; deren Inhalt fasst das Projekt mit eigenen Worten zusammen
(`knowledge/regulatory-corpus.jsonl`). Die Konnektor-Testdaten in
[`backend/tests/fixtures/connectors/`](../backend/tests/fixtures/connectors/README.md) enthalten außerdem Auszüge
öffentlicher Behördenseiten (MHRA, ANSM) mit realen Sicherheitsmeldungen. Quellen und Bedingungen:
[THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

## Inhalt

| Pfad | Inhalt |
|---|---|
| `signals/*.json` | 21 Demo-Signale gemäß Konzept Kap. 12 (S01–S14 inkl. Serien a–d), jeweils mit erwarteter Einstufung unter `expected` |
| `precedent_candidates/*.json` | 4 Präzedenzfall-Kandidaten (PC1–PC4, Eval2 M6). Sie haben **kein Gold**, die Reviewer entscheiden. Unter `expected.note` steht nur das Lernziel; siehe [`docs/Lernkreislauf_Praezedenzfaelle.md`](../docs/Lernkreislauf_Praezedenzfaelle.md) Kap. 10 |
| `documents/` | Arztbrief TAVI (PDF), Arztbrief Hüftlockerung (TXT), ICD-Kurzbrief (TXT), Klinik-E-Mail Stent (EML) |
| `scenarios.json` | Szenarien: `tavi`, `stent`, `icd-cluster`, `hip-fracture`, `hip-trend`, `gb-ni`, `all` |
| `seed/` | Export der Seed-Daten aus `backend/app/seed_data`, siehe unten |
| `inject.py` | Injektor, der nur die Standardbibliothek nutzt |
| `generate_samples.py` | Erzeugt die Dokumente in `documents/` neu |

Die Dateien in `seed/`:

- Akteure (Hersteller, AR, Importeur, gesperrter Hersteller, GB-Hersteller)
- Produkte, Lose und Exposition pro Markt und Quartal
- Profil der historischen Signale (8 Quartale, für Baselines)
- NB-Zertifikate (gültig, Ablauf in 45 Tagen, abgelaufene MDD)
- PMS-Plan-Indikatoren
- IMDRF-Code-Auszug

Das Backend lädt die Seed-Daten beim Start automatisch (`SEED_ON_STARTUP=true`).

## Signale einspielen

```bash
python samples/inject.py --list                                  # Samples und Szenarien anzeigen
python samples/inject.py S02-STENT-TOD                           # ein Signal (JSON)
python samples/inject.py --scenario icd-cluster                  # ein Szenario
python samples/inject.py --scenario all --user admin
python samples/inject.py S01-TAVI-THROMBOSE --as-document        # das zugehörige PDF hochladen statt JSON
python samples/inject.py --file samples/documents/S17_email_klinik_stent.eml --source HOSPITAL --jurisdiction IE
python samples/inject.py --base-url https://<app-gateway>/api --token <entra-access-token> S02-STENT-TOD
python samples/inject.py --candidates                            # alle Präzedenzfall-Kandidaten (PC1–PC4)
python samples/inject.py --candidates PC2-HIP-LITERATUR-EINZELFALL
```

`awarenessDaysAgo` und `eventDaysAgo` werden relativ zu heute aufgelöst, damit die Fristen (2/10/15 Tage) in der Demo
immer laufen. Dokument-Uploads gehen an `POST /api/signals/upload`. Text, PDF mit Textebene und E-Mail werden per LLM
extrahiert. Scans und Bilder laufen über Content Understanding, wenn es aktiviert ist; sonst wird der Fall zur manuellen
Prüfung markiert.
