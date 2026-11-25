# Demo-Skript – PMS-Pilot Klasse-III-Implantate

Dieses Skript führt durch die Demo-Szenarien aus Konzept Kapitel 12. Alle Daten sind fiktiv; Hersteller, SRN und
Benannte Stelle stammen aus den fiktiven Stammdaten (`backend/app/seed_data/actors.json`).

## 0. Vorbereitung

| Schritt | Befehl / Aktion |
|---|---|
| Umgebung starten | Einmalig `.env` anlegen ([Installation.md §2.1](Installation.md#21-docker-compose-empfohlen)), dann `docker compose up --build`. Ohne Docker: Backend lokal starten (siehe README) und Gateway/Frontend separat |
| Frontend | http://localhost:5173. Oben rechts den Demo-Benutzer wählen (`X-Demo-User`) |
| API-Doku | http://localhost:8000/api/docs |
| Zurücksetzen | `docker compose down -v`. Lokal: `backend/data/` löschen |

Die Demo-Benutzer und ihre Rollen sind fest vorgegeben (Header `X-Demo-User` bei `AUTH_MODE=demo`):

| Benutzer | Rolle |
|---|---|
| `dr.mueller`, `dr.fischer` | MedicalReviewer |
| `s.schmidt` | RAReviewer |
| `j.keller` | RAReviewer + PRRC |
| `dr.weber` | PRRC |
| `k.becker` | Auditor |
| `admin` | Admin |

Beim Start werden die Seed-Daten geladen: Akteure, Produkte, Lose, Exposition, 8 Quartale historischer Signale,
Zertifikate, PMS-Plan-Indikatoren und IMDRF-Codes. Signale spielen Sie mit `samples/inject.py` ein
(siehe `samples/README.md`). Die Datumswerte werden relativ zu heute berechnet, damit die Fristen immer aktuell sind.

---

## Szenario 1 – TAVI-Klappenthrombose aus einem Arztbrief (IE, 15 Tage)

```bash
python samples/inject.py S01-TAVI-THROMBOSE --as-document      # lädt samples/documents/S01_arztbrief_tavi.pdf hoch
```

1. **Signale**: Das PDF ist eingegangen. Die **Extraktionsmethode `llm`** wird angezeigt, weil das PDF eine Textebene hat;
   Content Understanding wird nur für Scans genutzt. Für jedes Feld (UDI-DI, Lot, Implantationsdatum, Ereignis,
   Outcome, Alter) zeigt die Oberfläche Konfidenz und Textzitat. Personenbezogene Daten sind pseudonymisiert.
2. **Fall-Detail** (`dr.mueller`):
   - Die medizinische Bewertung enthält Schaden, Schweregrad, IMDRF-Codes (Anhang A/E/F) und die Kausalität nach MDCG 2023-3.
   - Die **ausführliche medizinisch-technische Begründung** gliedert sich in 9 Abschnitte, mit Zitaten aus der Wissensbasis.
   - Korrelation: historische Signale desselben Loses bzw. derselben Produktfamilie.
   - Statistik: Rate pro 1.000 Implantate mit 95-%-KI, Poisson-Test gegen die Baseline und CUSUM.
   - Kritikalitätsvorschlag: **SERIOUS_INCIDENT, 15 Tage** (Art. 87 Abs. 3 MDR), Kanal **HPRA**.
3. **Medical Review**: Wählen Sie `ACCEPT_WITH_CHANGES`, ergänzen Sie die Begründung um einen Satz und geben Sie eine
   Rechtfertigung an. Der Diff (Feld `rationale`) erscheint unter „Review-Entscheidungen“.
4. **RA Review** (`s.schmidt`): `REPORTABLE`, Berichtstyp MIR, Jurisdiktion IE, Kanal HPRA. Damit wird ein MIR-Entwurf
   (MIR 7.3.1) erzeugt.
5. **Bericht**: Prüfen Sie die Sektionen und passen Sie sie bei Bedarf an (PUT).
   - **Vier-Augen-Prinzip**: Versuchen Sie, den Bericht als Autor freizugeben. Das wird mit **403** abgelehnt.
   - Danach gibt `dr.weber` (PRRC) frei.
6. **Submit**: Vor der Übermittlung prüft das System Akteurs-, Produkt- und Zertifikatsdaten. Danach geht der Bericht über
   das Gateway/AS4 an den Simulator.
   - Der Status wechselt von `SUBMITTED` zu `ACKNOWLEDGED`, die Referenz hat das Format `HPRA-VIG-2026-…`.
   - Der Processing Report wird angezeigt, und die Evidence-Hashes sind im Audit-Trail abgelegt.

## Szenario 2 – Todesfall nach Stent-Thrombose und Duplikat (EU, 10 Tage)

```bash
python samples/inject.py --scenario stent      # S02 + S11
```

- S02 wird als **DEATH_OR_SERIOUS_DETERIORATION** mit **10 Tagen** und Kanal EUDAMED eingestuft.
- S11 ist dasselbe Ereignis, gemeldet über einen Händler. Es wird als **DUPLICATE** erkannt und mit dem Fall von S02 verknüpft.
- Der Deadline-Watch-Agent prüft die Frist und eskaliert bei 50/75/90 % (Dashboard → Alerts). Manuell auslösen:
  `POST /api/deadlines/watch` bzw. `python -m app.jobs.deadline_watch`.

## Szenario 3 – ICD-Batterie-Cluster → SPHT (2 Tage) und FSCA

```bash
python samples/inject.py --scenario icd-cluster      # S03a, S03b, S03c (gleiches Lot DVL-2505-033)
```

- S03a und S03b werden jeweils mit 10 Tagen eingestuft.
- Mit S03c erkennt die Korrelation die Häufung im Los. Das Ergebnis ist **SPHT – 2 Tage** (Art. 87 Abs. 4) mit
  FSCA-Empfehlung.
- RA Review: `REPORTABLE` mit Berichtstyp FSCA. Daraus entsteht ein FSCA-Bericht inkl. FSN-Bezug.

## Szenario 4 – QS-Befund korreliert mit einem Feldereignis (Hüfte)

```bash
python samples/inject.py --scenario hip-fracture      # S04a (QS-Ermüdungsbruch), S04b (Feld-Bruch)
```

- S04a ist ein interner Qualitätstest und wird als NOT_AN_INCIDENT eingestuft.
- S04b (Feldereignis) wird als SERIOUS_INCIDENT mit 15 Tagen eingestuft. Die Korrelation verweist auf S04a (gleiches Lot).

## Szenario 5 – Trend nicht schwerwiegender Lockerungen → MTR (Art. 88)

```bash
python samples/inject.py --scenario hip-trend      # S09a–d
```

- Die einzelnen Lockerungen werden als NON_SERIOUS eingestuft.
- Die Serie überschreitet den PMS-Plan-Schwellenwert (Poisson/CUSUM). Daraus entsteht ein **Trendfall `TRD-…`**.
- Unter „PMS-Berichte → Trend“ legen Sie einen MTR an: `POST /api/reports/trend` mit `{deviceFamily, periodFrom, periodTo}`.
  Der Bericht wird freigegeben und übermittelt.
- Analog dazu: **PSR** (Sammelmeldung) und **PSUR**. Die PSUR geht nur an EUDAMED; Referenz `PSUR-9901-2026-…`.

## Szenario 6 – GB und Nordirland (MHRA MORE)

```bash
python samples/inject.py --scenario gb-ni
```

- S10a (GB, Wirbelsäule) wird als SERIOUS_INCIDENT mit 15 Tagen eingestuft, Kanal **MHRA_MORE** (UK MDR 2002 / PMS SI 2024).
- S10b (NI, TAVI) wird als DEATH_OR_SERIOUS_DETERIORATION mit 10 Tagen eingestuft. Kanal ist MHRA_MORE mit dem EU-MIR-Formular
  (Windsor Framework). Die Referenz hat das Format `YYYY/MM/DD/XXX/XXX`.

## Szenario 7 – Human Gates: Zurückstellen, Rückfrage, nicht meldepflichtig

| Signal | Aktion |
|---|---|
| `S08-SOCIAL-GERUECHT` | Social-Media-Gerücht ohne Gerätedaten. Medical Review: **DEFER** (Zurückstellen) |
| `S14-STENT-INFO-FEHLT` | Unvollständige Meldung. Medical Review: **REQUEST_INFO**. Ein Follow-up-Signal setzt den Fall fort |
| `S12-KNIE-INFEKTION-NICHT-PRODUKT` | Nicht produktbezogen. Im Medical Review erscheint der Hinweis **„Dissens“**: Der Verifier (Zweitmeinung) bewertet die Kausalität abweichend (`POSSIBLE`). RA Review: **NOT_REPORTABLE** mit Begründung |
| `S05-KNIE-LITERATUR`, `S06-FSN-WETTBEWERBER`, `S07-PATIENT-SCHMERZ` | Input für Trend/PSUR, Korrelation zum Material |

Falsche Statusübergänge liefern **409**, fehlende Rollen **403** (z. B. RA Review als `dr.mueller`).

## Szenario 8 – Pre-Check mit abgelaufenem Zertifikat (Legacy-MDD)

```bash
python samples/inject.py S13-ICD-LEGACY-MDD
```

- Das Zertifikat `NB9901-MDD-2019-0042` ist abgelaufen und hat keine Übergangsverlängerung nach Art. 120 MDR. Beim
  Submit schlägt der Pre-Check fehl (**422**, mit Liste der Prüfungen). Backend-Pre-Check, Gateway-Pre-Check und
  Simulator wenden dieselbe Regel an: Legacy-Gerät mit abgelaufenem Zertifikat ergibt nur dann eine **WARNING**, wenn
  `transitionExtendedUntil` in der Zukunft liegt und das Zertifikat nicht zurückgezogen oder ausgesetzt ist.
- `NB9901-TE-2021-0077` (SpinaDisc C) läuft in 45 Tagen ab und erzeugt eine **WARNING**.

## Szenario 9 – Scan ohne Textebene (Extraktionsstrategie)

```bash
python samples/inject.py --file <scan>.png --source HOSPITAL --jurisdiction IE
```

- Mit `CU_ENABLED=false` (Standard ohne `CONTENT_UNDERSTANDING_ENDPOINT`) ist die Methode `manual`. Die Konfidenz ist
  niedrig (≤ 0,1), und der Fall erhält **„Manuelle Prüfung erforderlich“** (fail-safe) mit vorläufiger 10-Tage-Frist.
- Mit Content Understanding (`CU_ENABLED=true`) ist die Methode `cu`. Analyzer und Version werden im Fall und im Ledger
  angezeigt.

## Szenario 10 – Audit und Ledger (`k.becker`)

- **Audit-Trail eines Falls**: Er enthält jede Transition, jeden Agentenlauf mit Agent-, Modell-, Prompt- und
  Regelwerk-Version und `trace_id`, jede menschliche Entscheidung inklusive Diff und Begründung sowie die
  Gateway-Evidence (sha256).
- **Ledger prüfen**: `GET /api/audit/verify`.
  - Mit Digest-Ablage (Azure SQL): Die Prüfung läuft gegen die gespeicherten Digests
    (`sp_verify_database_ledger_from_digest_storage`). Schlägt sie fehl, meldet die API „Ledger nicht verifiziert“
    mit dem Fehlertext und weicht nicht auf einen frisch erzeugten Digest aus.
  - Ohne Digest-Ablage (lokaler SQL-Server-Container): Die Prüfung läuft gegen einen frisch erzeugten Digest
    (`sp_verify_database_ledger`). Die Meldung kennzeichnet das: kein externer Anker (`freshDigest: true`).
  - Lokal mit SQLite wird die Hash-Kette geprüft.
- **Manipulationsnachweis** (nur lokal): Ändern Sie ein Payload-Feld direkt in `backend/data/pms.db`. `verify` meldet
  dann den Bruch (siehe Test `test_ledger_tamper_detected`).

## Observability

Wenn `APPLICATIONINSIGHTS_CONNECTION_STRING` gesetzt ist, enthält Application Insights:

- die Spans `invoke_agent <name>` mit `gen_ai.agent.name`
- die Metriken `signal_to_decision_seconds`, `ai_override_total`, `deadline_escalations_total`, `gateway_ack_total` und
  `agent_failures_total`
- die durchgängige `trace_id` vom Backend über das Gateway bis zum Ack
