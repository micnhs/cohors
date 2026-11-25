# API-Vertrag Eval2 / MDR Art. 87 – v1.6 (additiv)

v1.1 (22.11. abends) beantwortet die Rückfragen des Frontends zu §3.2, §3.6 und §4. Alle Änderungen sind additiv und in
Abschnitt 13 aufgelistet. v1.2 (23.11. morgens) gehört zum Teilstand Fristenschutz R1. Sie präzisiert §1 und die
Kategorie- und Fristtyp-Enums (§12.6) und entfernt kein Feld. Die Änderungen stehen in Abschnitt 14. v1.3 (23.11.
vormittags) gehört zum Teilstand M1 (R2a). Sie korrigiert in §2 die Kopplung an `manualAssessmentRequired` und ergänzt
`adoptVerifierCategory`, `dissentResolutionPending` und `reviewDecisions[].dissentResolution` (Abschnitt 15). v1.4 (23.11.
nachmittags) gehört zum Teilstand M3a (R2b). Sie setzt §3.1 bis §3.4 um, präzisiert die Regeln für `PATIENT_IDENTIFIER`,
Qualitätstests und `VAGUE` und ergänzt `reviewDecisions[].reasonCode` (Abschnitt 16). v1.5 (23.11. nachmittags) gehört zum
Teilstand R3. Sie setzt §3.5, §3.6 und §4 um, korrigiert in §4 die Kopplung an `manualAssessmentRequired`, erweitert
`statisticsBasis.source` um `FABRIC` und ergänzt `missingFields[].sectionTitle` (Abschnitt 17). v1.6 (23.11. abends) gehört
zum Teilstand R4. Sie setzt §5, §6 und §7 um, legt die Statuswerte von `alreadyReported` fest, macht den Schwellwert
konfigurierbar und ergänzt den 409 für Evaluationsdaten im Präzedenzpfad. Zudem nennt sie die Pflicht zum `reasonCode`,
wenn RA von der KI-Tendenz abweicht. In §7 weicht sie von der Planung ab: Die Kandidaten erscheinen nicht automatisch als
`CANDIDATE` (Abschnitt 18).

Nachtrag 23.11. abends, ohne Verhaltensänderung: Die Fachentscheidungen E5 und E7 sind getroffen, jeweils wie die
Zwischenregel. Die Kennzeichnung in §6, §10 und Abschnitt 18 ist nachgezogen.

Nachtrag 23.11. abends, nach dem Frontend-Test von R4: Ist ein Fall als Dublette eines Falls ohne übermittelten MIR
bestätigt (`UNKNOWN`), enthält `alreadyReported.basis` jetzt `ALREADY_REPORTED_DUPLICATE_LINK` mit
`eudamedReference = null` statt `ALREADY_REPORTED_NO_MATCH`. Status und `matched*`-Felder bleiben gleich, es gibt kein
neues Feld (§9, Abschnitt 18 Nr. 2).

Nachtrag 23.11. abends, ohne Verhaltensänderung: Abschnitt 18 Nr. 3 nennt die Indizes von `pms-medical-assessment`
jetzt genau. Gehostet ist nur `product-knowledge` (ein Index pro Agent), `regulatory-corpus` nur über
`search_knowledge_base`.

Stand 22.11.2026, Workstream A (Backend). Basis: Integrationsstand vom 22.11.2026. Gilt für die sechs Eval2-Maßnahmen
(M1 Dissens, M2 Literatur, M3 Informationslücken/Kenntniszeitpunkt, M4 SPHT, M5 Korrelation, M6 Präzedenzfälle) und den
Fristenschutz. Fachlich maßgeblich ist die Nutzerentscheidung zu MDR Art. 87 Abs. 6 und 7:

> Fehlende Informationen halten die Meldefrist weder an noch verschieben sie sie. Informationen nachfordern und Fristen
> überwachen laufen parallel. `REQUEST_INFO` bedeutet nie „keine Meldefrist“. Im Zweifel erfolgt eine fristgerechte
> unvollständige Erstmeldung, parallel werden Angaben angefordert, später folgt eine vollständigere Folgemeldung.

Eine Regel „Frist erst ab vollständigen Mindestangaben“ gibt es nicht und wird es in diesem Vertrag nicht geben.

**Kennzeichnung:** **STABIL** = Name, Typ und Semantik stehen fest. **VORLÄUFIG** = Name steht fest, Semantik hängt an einer
offenen Fachentscheidung (Abschnitt 10). Die UI leitet keine Fachregeln aus Mocks ab: Pflichtangaben und Aktionen
kommen aus Backend-Flags (`resolutionRequired`, `decisionRequired`, `canX`), der Server prüft immer selbst.

## 0. Grundsätze (STABIL)

- Alle neuen Felder sind additiv und optional. Bestehende Felder bleiben unverändert, auch
  `medicalAssessment.dissent.resolution` (`HUMAN_REVIEW|INFO`), `manualAssessmentRequired` und `awarenessDate`.
- JSON in camelCase, Enums in UPPER_SNAKE_CASE, Zeitstempel ISO 8601 (UTC).
- Fehler behalten den bestehenden Body `{detail, code, message, lang, detailEn, detailDe, …extra}`. Die UI wertet nur
  `code` (und ggf. Extrafelder wie `deadlineImpact`) aus.
- Vom Server erzeugte, regelbasierte Texte kommen als `{messageCode, messageParams}` (Muster wie bei Fristwarnungen).
  Die UI pflegt die Texte in de/en (Tabelle Abschnitt 9). Freitexte (Begründungen, KI-Rationale) kommen unverändert.
- Jede neue Aktion schreibt ein Ledger-Ereignis in `audit_event` und, wo es eine menschliche Entscheidung ist, eine
  `ReviewDecision` (erscheint in `reviewDecisions[]`).

## 1. Fristenschutz R1 (STABIL, Ausnahme 1.4 VORLÄUFIG)

### 1.1 Regel

1. Automatische Pfade lockern nie eine laufende Meldefrist. Gemeint sind KI-Lauf und Re-Run, Fail-safe,
   15-Tage-Standard bei unzureichenden Angaben, Dokumenteingang/Folgedokument und eingegangene Angaben. Sie ersetzen keine
   offene Frist durch eine spätere und stornieren keine offene Frist. Der Vergleich erfolgt je Jurisdiktion über das
   Fälligkeitsdatum, bei gleicher Fälligkeit über die Strenge des Fristtyps (2 vor 10 vor 15 Tagen). Ein verhinderter
   Versuch erzeugt das Audit-Ereignis `DEADLINE_RELAXATION_BLOCKED` und einen Eintrag in
   `deadlineProtection.blockedRelaxations` (Abschnitt 1.3).
2. Verkürzungen gelten sofort, ohne Bestätigung im Review-Pfad. Bei Feldkorrekturen bleibt die bestehende
   409-Bestätigung.
3. Erstbewertung: Die Schutzfrist ist die kürzeste Frist aus diesen Quellen:
   - KI-Vorschlag,
   - 15-Tage-Standard bei `INSUFFICIENT_INFORMATION`,
   - SPHT-Hinweis/-Vorschlag (2 Tage),
   - Hinweis auf Tod, unerwartete schwerwiegende Verschlechterung oder Therapieverlust eines aktiven Implantats (10 Tage),
   - strengere Verifier-Frist.

   Sie wird vorläufig gesetzt (`legalBasis` beginnt mit „PROVISORISCH – “). Die Kategorie ändert sich dadurch nicht.
   Ein 2- oder 10-Tage-Hinweis wird also nie vom 15-Tage-Standard verdrängt.

   Präzisierung v1.2:
   - Ein SPHT-Hinweis ist ein positiver SPHT-Indikator der medizinischen Bewertung (z. B. mehrere Patienten derselben
     Charge) oder ein SPHT-Kandidat der Auflösungsregeln. Prüfnotizen wie „Häufung zu prüfen“ oder „kein Hinweis“ zählen
     nicht.
   - Ein 10-Tage-Hinweis ist ein Ausgang oder Schweregrad Tod, eine unerwartete schwerwiegende Verschlechterung oder ein
     Therapieverlust eines aktiven Implantats.
   - Hinweise verschärfen nur eine vorhandene Fristgrundlage: KI-Vorschlag mit Frist, `INSUFFICIENT_INFORMATION` oder
     Fail-safe. Ohne Grundlage legen sie keine Frist an, z. B. bei `NON_SERIOUS_INCIDENT` oder ausdrücklich keinem
     Einzelvorkommnis. Die strengere Verifier-Frist gilt immer.
   - Fail-safe (KI-Bewertung fehlgeschlagen): Es gilt mindestens die 10-Tage-Frist. Sie verkürzt eine laufende
     15-Tage-Frist; eine laufende 2-Tage-Frist bleibt.
4. `DEFER`, `REQUEST_INFO`, die Kenntnis-Klärung (Abschnitt 3.4) und Folgedokumente ändern keine Frist.

### 1.2 Menschliche Lockerung

| Pfad | Verhalten | Fehler |
|---|---|---|
| Medical Review `ACCEPT`/`ACCEPT_WITH_CHANGES` | Lockert nie. Ergibt die Entscheidung eine spätere oder keine Frist, bleibt die strengere Frist OPEN. Die Lockerung steht dann als `deadlineProtection.pendingRelaxation` an. | kein 409 |
| RA Review `REPORTABLE`, Ziel lockert eine offene Frist (z. B. `pendingRelaxation` oder entfernte Jurisdiktion) | Ausdrückliche Wahl nötig. `confirmDeadlineChange: true` bestätigt die Lockerung (mit `justification`; RA-Person ≠ medizinische Entscheiderin/Entscheider des Falls; Audit `DEADLINE_RELAXATION_CONFIRMED`; **VORLÄUFIG (E1)**). `confirmDeadlineChange: false` behält die strengere Frist (Audit `DEADLINE_RELAXATION_REJECTED`). Verkürzungen und neue Jurisdiktionen gelten in beiden Fällen. | ohne Feld: 409 `DEADLINE_CHANGE_CONFIRMATION_REQUIRED` + `deadlineImpact`; 403 `FOUR_EYES_VIOLATION` |
| RA Review `NOT_REPORTABLE` | Wie bisher: Begründung Pflicht, offene Meldefristen werden storniert. Neu: Vier-Augen gegenüber der medizinischen Entscheidung; gesperrt bei offener oder zweifelhafter Kenntnis-Klärung | 403 `FOUR_EYES_VIOLATION`, 422 `AWARENESS_CLARIFICATION_REQUIRED`, 422 `AWARENESS_IN_DOUBT_REPORT_REQUIRED` |
| `PATCH /api/cases/{id}/fields` (Kenntnisdatum, Jurisdiktion) | Früheres Datum bzw. kürzere Frist: wie bisher 409 und Bestätigung. Späteres Kenntnisdatum oder jede andere Fristverlängerung: gesperrt. **VORLÄUFIG (E2)** | 422 `DEADLINE_RELAXATION_NOT_PERMITTED` + `deadlineImpact` |

`deadlineImpact` behält die bisherigen Felder `{before, after, shortened, deadlineType}` und bekommt zusätzlich:

- `relaxed: boolean`
- `items: [{jurisdiction, previousJurisdiction, deadlineType, targetDeadlineType, before, after, effect}]`
  - `effect` = `SHORTENED|RELAXED|UNCHANGED|NEW|REMOVED`;
  - `before`/`after` sind Fälligkeiten (ISO), `before` ist `null` bei `NEW`, `after` ist `null` bei `REMOVED`;
  - `previousJurisdiction` ist nur bei einer Jurisdiktionskorrektur gesetzt.

Die bisherige 409-Behandlung in `CaseFieldsCard` bleibt gültig.

`RaReviewIn` erhält das neue Feld `confirmDeadlineChange?: boolean` (Bedeutung siehe Tabelle).

### 1.3 Neue Felder

`CaseDetail.deadlineProtection` (immer vorhanden, sobald es einen Vorschlag gibt):

```ts
deadlineProtection: {
  protectiveDeadlineApplied: boolean;      // läuft eine strengere Frist als die Kategorie allein ergäbe?
  protectiveDeadlineType: DeadlineType | null;
  protectiveDeadlineDays: number | null;
  proposalDeadlineType: DeadlineType | null; // Frist, die die (KI-/Regel-)Kategorie allein ergibt
  reasons: Message[];                        // DEADLINE_PROTECTION_* (Abschnitt 9)
  pendingRelaxation: null | {
    status: 'PENDING_RA_CONFIRMATION';
    source: 'MEDICAL_REVIEW' | 'DISSENT_RESOLUTION' | 'SPHT_REJECTED';
    proposedBy: string; proposedByName: string | null; proposedAt: string; justification: string | null;
    before: DeadlineRef[]; after: DeadlineRef[];   // after = [] heißt: keine Meldefrist mehr
    canConfirm: boolean;                           // aktuelle Person darf im RA Review bestätigen (Rolle, Status, Vier-Augen)
  };
  lastConfirmedRelaxation: null | { confirmedBy: string; confirmedByName: string | null; confirmedAt: string;
                                    justification: string; before: DeadlineRef[]; after: DeadlineRef[] };
  blockedRelaxations: Array<{ at: string; source: 'AI_RUN' | 'FAILSAFE' | 'SYSTEM';
                              before: DeadlineRef[]; after: DeadlineRef[] }>; // nur automatische Pfade, neueste zuerst, max. 10
}
DeadlineRef = { deadlineType: DeadlineType; jurisdiction: string; days: number | null; dueDate: string | null };
Message = { messageCode: string; messageParams: Record<string, unknown> };
```

Belegung (v1.2):

- `protectiveDeadlineType`/`protectiveDeadlineDays` nennen die tatsächlich laufende Schutzfrist. Hat ein automatischer
  Pfad eine Lockerung verhindert, ist das die weiterlaufende strengere Frist. `protectiveDeadlineApplied` ist dann `true`
  und `reasons` enthält `DEADLINE_RELAXATION_BLOCKED` mit `source` (`AI_RUN`, `FAILSAFE` oder `SYSTEM`). Begründungen des
  verhinderten Ziels (z. B. `DEADLINE_PROTECTION_INSUFFICIENT_INFORMATION`) entfallen dann; das Ziel steht in
  `blockedRelaxations[].after`.
- `proposalDeadlineType` ist `null`, wenn die Kategorie allein keine Frist ergibt (z. B. `INSUFFICIENT_INFORMATION`), und
  beim Fail-safe.
- Bei offener `pendingRelaxation` enthält `reasons` zusätzlich `DEADLINE_RELAXATION_PENDING`.

Weitere neue Felder:

- `CaseSummary.deadlineRelaxationPending: boolean`
- `Deadline.provisional: boolean` (Präfix „PROVISORISCH – “ in `legalBasis`)

### 1.4 Offene Punkte

Die Bestätigung einer Lockerung durch RA im Vier-Augen-Prinzip ist eine Zwischenregel (E1). Ein späteres Kenntnisdatum ist
bis zu einer Fachregel nicht korrigierbar (E2). Ein Begründungsfeld allein gilt nicht als fachliche Freigabe.

## 2. M1 Gerichteter Verifier-Dissens (STABIL)

`medicalAssessment.dissent` behält die bestehenden Felder `fields, primary, verifier, verifierNotes, severity, resolution`.
Neu hinzu kommen:

```ts
direction: 'VERIFIER_STRICTER' | 'VERIFIER_LAXER' | 'MIXED' | 'NONE';
fieldDirections: Record<string, 'STRICTER' | 'LAXER' | 'DIFFERENT'>; // Schlüssel wie in dissent.fields
underReportingRisk: boolean;     // Verifier ist bei Meldepflicht, Frist oder handlungsauslösender Kategorie strenger
primaryRationale: string | null; verifierRationale: string | null;   // in Ausgabesprache
resolutionRequired: boolean;
protectiveDeadlineApplied: boolean; protectiveDeadlineType: DeadlineType | null; protectiveDeadlineDays: number | null;
humanResolution: 'ADOPT_VERIFIER' | 'KEEP_PRIMARY' | 'OWN_ASSESSMENT' | null;
resolvedBy: string | null; resolvedByName: string | null; resolvedAt: string | null; resolutionJustification: string | null;
adoptVerifierCategory: UiCategory | null; // v1.3: Kategorie nach ADOPT_VERIFIER; null = nicht ableitbar (422 DISSENT_ADOPT_NOT_DERIVABLE)
```

Dazu `CaseSummary.dissentResolutionPending: boolean` (auch in `CaseDetail`, v1.3): `resolutionRequired` und noch keine
`humanResolution` für den aktuellen Dissens.

**Abgelehnt:** `provisionalCategory`, `provisionalApplied`, `provisionalDeadlineDays`. Die Kategorie bleibt bis zur
menschlichen Entscheidung die der Erstbewertung bzw. Regeln. Eine strengere Verifier-Frist läuft als Schutzfrist
(`protectiveDeadline*`, siehe Abschnitt 1). Die Rangfolgen für `direction` rechnet der Server; die UI zeigt nur
`direction`/`fieldDirections`.

**Regeln:**

- `resolutionRequired = true` bei Dissens in Kategorie, Frist oder Meldepflicht, unabhängig von der Richtung. Die UI
  zeigt das Auswahlfeld `dissentResolution`, solange `resolutionRequired && !humanResolution`, auch bei
  `direction = 'NONE'` (z. B. 15 Tage `OTHER_SERIOUS_INCIDENT` gegen 15 Tage `TREND`).
- `manualAssessmentRequired` bleibt das Fail-safe-Flag „KI-Bewertung fehlt“ und wird durch Dissens nicht gesetzt (v1.3,
  korrigiert v1.2). Die offene Auflösung zeigt `dissentResolutionPending`.
- Dissens nur in der Kausalität bleibt Hinweis (`resolutionRequired = false`).
- `direction` ergibt sich aus Meldepflicht, Kategorie und Frist. Nur wenn dort keine Richtung bestimmbar ist, entscheidet
  die Kausalität. „Keine abgeleitete Kategorie“ (`category = null`, Verifier sieht keinen Schaden) ist strenger als
  `NOT_DEVICE_RELATED`/`NO_INDIVIDUAL_INCIDENT`, laxer als jede handlungsauslösende Kategorie (`SPHT`,
  `DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION`, `OTHER_SERIOUS_INCIDENT`, `TREND`, `INSUFFICIENT_INFORMATION`) und
  `DIFFERENT` zu `NON_SERIOUS_INCIDENT`/`EXPECTED_SIDE_EFFECT`.
- `underReportingRisk = true`, wenn der Verifier bei Meldepflicht oder Frist strenger ist oder eine strengere,
  handlungsauslösende Kategorie sieht. Nur dann kann eine Schutzfrist entstehen.
- `dissent.resolution` behält seine alte Bedeutung (`HUMAN_REVIEW` = entscheidungsrelevant).

**Medical Review** (`POST /api/cases/{id}/medical-review`), neues Feld
`dissentResolution?: 'ADOPT_VERIFIER' | 'KEEP_PRIMARY' | 'OWN_ASSESSMENT'`:

- Pflicht bei `ACCEPT`/`ACCEPT_WITH_CHANGES`, wenn `resolutionRequired`. Sonst 422 `DISSENT_RESOLUTION_REQUIRED`.
  `justification` ist dann ebenfalls Pflicht (422 `JUSTIFICATION_REQUIRED`).
- `DEFER` und `REQUEST_INFO` gehen ohne Auflösung. Die Frist läuft weiter.

**G – Wirkung der Auflösung:**

| Wert | Kategorie | Frist |
|---|---|---|
| `ADOPT_VERIFIER` | Server übernimmt die Verifier-Kategorie, sonst die aus der Verifier-Frist abgeleitete. Kategorieänderungen in `changes` sind dann unzulässig (422 `DISSENT_RESOLUTION_CONFLICT`). Ist nichts ableitbar: 422 `DISSENT_ADOPT_NOT_DERIVABLE` → `OWN_ASSESSMENT` verwenden. | strengere Frist gilt sofort; laxere → `pendingRelaxation` |
| `KEEP_PRIMARY` | Erstbewertung bleibt; `changes.category` muss leer oder gleich sein (sonst 422 `DISSENT_RESOLUTION_CONFLICT`) | Schutzfrist bleibt OPEN, Lockerung → `pendingRelaxation` (RA, Vier-Augen) |
| `OWN_ASSESSMENT` | nur mit `ACCEPT_WITH_CHANGES` und eigener Kategorie bzw. eigenem `deadlineDays`, `serious` oder `spht` (sonst 422 `DISSENT_OWN_ASSESSMENT_CHANGES_REQUIRED`) | strenger sofort; laxer → `pendingRelaxation` |

Es gibt kein pauschales „zweites Modell gewinnt“. Beide Bewertungen, Belege und der konkrete Widerspruch
(`fieldDirections`) stehen im Audit-Ereignis `DISSENT_RESOLVED` und in den `changes` der `ReviewDecision`.
`reviewDecisions[].dissentResolution` enthält den gewählten Wert (v1.3). Ändert `ADOPT_VERIFIER` bei einfachem `ACCEPT`
die Kategorie, speichert der Server die Entscheidung als `ACCEPT_WITH_CHANGES` mit Korrekturgrund `CATEGORY_WRONG`, wenn
kein `reasonCode` mitkommt. Ein neuer KI-Lauf (Re-Run) erzeugt einen neuen Dissens; eine frühere Auflösung gilt dann
nicht mehr.

**Unabhängigkeit (technisch, keine API-Änderung; umgesetzt mit v1.3):**

- Der Verifier bekommt keinen Zugriff auf Historie, Präzedenzfälle oder Statistik. Das sichert eine Tool-Allowlist je
  Agent (`AGENT_FUNCTION_TOOLS` in `backend/app/agents/function_schemas.py`) auf allen Ebenen ab: `run_agent` und
  Eval-Gate übergeben nur erlaubte Tools und entfernen beim Verifier Historien-, Präzedenz- und Statistikschlüssel aus
  dem Kontext; der Foundry-Provider bietet nur erlaubte Tools an, führt andere Tool-Aufrufe nicht aus und legt Statistik
  nur erlaubten Agenten ins Grounding; `create_or_update_agents.py` bricht bei nicht erlaubten Tools in einer
  Agentdefinition ab. Die Live-Foundry-Agenten werden beim Deploy Di neu provisioniert (Stand v1.6:
  `pms-medical-verifier` 1.3.0, `pms-medical-assessment` 1.5.0); bis dahin lehnt das Backend nicht erlaubte
  Tool-Aufrufe einer älteren Agentversion ab.
- Statistik erhalten nur Correlation und Risk & Criticality (bewusst erlaubte Kontexte): `shared_statistics` wird
  einmal je Lauf deterministisch im Backend berechnet, aus den konsistenz- und aktualitätsgeprüften Fabric-Views, wenn
  `FABRIC_ANALYTICS_ENABLED` und der Spiegel aktuell ist, sonst aus Azure SQL (`calc_source = sql_fallback` mit Grund);
  ersatzweise eine Quartalsserie aus Azure SQL und, per Flag, `query_pms_analytics`. Medical Assessment und Verifier
  erhalten keine Statistik. Gehostete Tools (Index `historical-signals`, Fabric Data Agent) kann das Backend nicht
  abfangen; sie sind deshalb nur in den Definitionen der Agenten deklariert, denen der Zugriff zusteht. Seit v1.6
  gehört Medical Assessment nicht mehr dazu (Abschnitt 18 Nr. 3).

## 3. M3 Kenntniszeitpunkt, Informationslücken, Quelle, Kenntnis-Klärung, Erst-/Folgemeldung

### 3.1 `CaseDetail.awareness` (STABIL)

```ts
awareness: {
  receivedAt: string;            // Eingang des ersten Signals
  awarenessDate: string;         // = case.awarenessDate, Fristbeginn
  basis: 'SIGNAL_AWARENESS_DATE' | 'SIGNAL_RECEIPT' | 'MANUAL_CORRECTION';
  basisNote: Message | null;
  determinedBy: string; determinedByName: string | null; determinedAt: string;
  history: Array<{ awarenessDate: string; basis: string; determinedBy: string; determinedAt: string; justification: string | null }>;
}
```

- `SIGNAL_AWARENESS_DATE`: das mit dem Signal erfasste Kenntnisdatum.
- `SIGNAL_RECEIPT`: kein Datum mitgeliefert, deshalb der Eingangszeitpunkt.
- `MANUAL_CORRECTION`: korrigiert über `PATCH /fields`. Nur ein früheres Datum ist zulässig (Abschnitt 1.2).

**Abgelehnt:**

- `MINIMUM_INFO_COMPLETE`, `CLARIFICATION_RESULT`, `clockStarted`, `minimumInfo.complete`. Das wäre ein Fristbeginn erst
  ab Mindestangaben.
- Ein eigener `PATCH /awareness`.

Folgedokumente ändern `awarenessDate` nie und starten keine Frist neu. Sie haben ihren eigenen Eingang in `signals[]`.

### 3.2 Fehlende Angaben und Nachforderung (STABIL)

```ts
missingInformationItems: Array<{
  key: 'REPORTER' | 'PATIENT_IDENTIFIER' | 'DEVICE_IDENTIFICATION' | 'UDI_DI' | 'LOT_NUMBER' | 'EVENT_DATE' |
       'IMPLANT_DATE' | 'PATIENT_OUTCOME' | 'CLINICAL_DOCUMENTATION' | `AI_${number}`;
  label: string | null;          // nur bei AI_* (Freitext der KI); feste Schlüssel → UI-Label je key
  group: 'REPORTER' | 'PATIENT' | 'DEVICE' | 'EVENT' | 'CLINICAL';
  source: 'RULE' | 'AI';
  status: 'OPEN' | 'REQUESTED' | 'RECEIVED';
  requestedAt: string | null; receivedAt: string | null; requestId: string | null;
}>;
informationStatus: 'COMPLETE' | 'OPEN' | 'REQUESTED';   // auch in CaseSummary
informationRequests: Array<{ id: string; requestedAt: string; requestedBy: string; requestedByName: string | null;
                             recipient: string | null; items: string[]; note: string | null }>;
```

Die Felder liegen auf Fallebene, nicht in `medicalAssessment`, weil sie auch ohne KI-Bewertung (Fail-safe) gelten.
`medicalAssessment.missingInformation: string[]` bleibt.

**Abgelehnt:** `minimumInfo` mit `complete`.

`REQUEST_INFO` im Medical Review bekommt zwei optionale Felder:

- `requestedItems?: string[]` (Schlüssel aus `missingInformationItems`; unbekannte Schlüssel → 422 `VALIDATION_ERROR`)
- `recipient?: string`

`justification` bleibt Pflicht. Die Fristen bleiben unberührt. Hinweistext: `INFO_REQUEST_DEADLINE_RUNNING`.

**C – Wie ein Fall `INFO_REQUESTED` verlässt** (kein neuer Endpoint):

1. `REACTIVATE` im Medical Review (wie bisher) führt zurück zu `MEDICAL_REVIEW`.
2. `POST /api/cases/{id}/documents` (Folgedokument wie bisher) mit neuem optionalem Formularfeld `fulfillsItems`
   (kommagetrennte Schlüssel). Diese Angaben werden `RECEIVED`.
3. `rerun-ai` wie bisher.

Feste Schlüssel werden auch automatisch `RECEIVED`, sobald das Feld vorhanden ist, etwa nach `PATCH /fields` oder durch
Extraktion.

**Regeln (v1.1):** Ab dem Teilstand vom 23.11. prüft das Backend real alle neun festen Schlüssel aus Fall- und Signaldaten.
Die Mock-Liste mit sieben Schlüsseln ist eine Teilmenge. Die UI braucht zusätzlich Labels für `DEVICE_IDENTIFICATION` und
`IMPLANT_DATE`.

| key | group | fehlt, wenn |
|---|---|---|
| `REPORTER` | REPORTER | keine Melderangabe (Meldertyp) im Signal |
| `PATIENT_IDENTIFIER` | PATIENT | keine Patientenangabe im Signal: weder Alter noch Geschlecht (`U` zählt als fehlend). Das vom Server erzeugte Fallpseudonym zählt nicht (v1.4) |
| `DEVICE_IDENTIFICATION` | DEVICE | Produkt nicht im Produktstamm zugeordnet |
| `UDI_DI` | DEVICE | keine UDI-DI aus Extraktion oder Eingabe und keine über das zugeordnete Produkt |
| `LOT_NUMBER` | DEVICE | keine Charge bzw. Seriennummer |
| `EVENT_DATE` | EVENT | kein Ereignisdatum |
| `IMPLANT_DATE` | EVENT | kein Implantationsdatum aus Extraktion oder Eingabe |
| `PATIENT_OUTCOME` | PATIENT | kein Outcome aus Extraktion, Eingabe oder medizinischer Bewertung |
| `CLINICAL_DOCUMENTATION` | CLINICAL | kein Klinikbericht bzw. Arztbrief (kein Signal der Quelle `HOSPITAL`, kein Folgedokument) |

`AI_n` sind Freitexte aus `medicalAssessment.missingInformation`, die kein fester Schlüssel schon abdeckt. Sie haben
`group = 'CLINICAL'`, `source = 'AI'` und den Freitext als `label`.

**Qualitätstests (v1.4):** Bei Signalen der Quelle `QUALITY_TEST` gibt es keinen Patientenbezug. `PATIENT_IDENTIFIER`,
`IMPLANT_DATE`, `PATIENT_OUTCOME` und `CLINICAL_DOCUMENTATION` sind dort nicht anwendbar und erscheinen nur, wenn sie
angefordert oder mit `fulfillsItems` geliefert wurden.

### 3.3 `CaseDetail.sourceAssessment` (STABIL; Grundzuordnung VORLÄUFIG E6)

```ts
sourceAssessment: {
  reliability: 'CONFIRMED' | 'CREDIBLE' | 'UNVERIFIED' | 'VAGUE';
  sourceType: string;            // Signalquelle, z. B. HOSPITAL, SOCIAL_MEDIA, LITERATURE
  claims: string[];              // berichtete, nicht belegte Aussagen
  documentedFacts: string[];     // durch Dokumente/strukturierte Daten belegte Fakten
  rationale: string | null;
  origin: 'RULE' | 'AI' | 'RULE+AI';
}
```

Der Server nimmt die skeptischere Einstufung aus Regel-Grundwert (je Quellentyp) und KI. Die Verlässlichkeit lockert nie
eine Frist. `VAGUE` löst die Kenntnis-Klärung aus.

**Regel-Grundwert (v1.4, VORLÄUFIG E6):**

| Quelle | Grundwert |
|---|---|
| `QUALITY_TEST` | `CONFIRMED` |
| `HOSPITAL`, `LITERATURE`, `AUTHORITY`, `EUDAMED` | `CREDIBLE` |
| `PATIENT`, `SOCIAL_MEDIA` und unbekannte Quellen | `UNVERIFIED` |

`VAGUE` ist eine Laienquelle (Grundwert `UNVERIFIED`) ohne konkrete Produktidentifikation. Als Identifikation zählen
UDI-DI, Charge, Seriennummer oder Handelsname aus der Eingabe, eine extrahierte Charge, Handelsname oder UDI-DI des
zugeordneten Produkts im Meldetext oder eine Reviewer-Korrektur von UDI-DI oder Charge. Ein Produkt, das nur aus einem
Gattungsbegriff wie „Herzklappe“ abgeleitet wurde, zählt nicht.

### 3.4 Kenntnis-Klärung durch RA/PRRC (STABIL; Wirkung von `NOT_AWARE` VORLÄUFIG E3)

```ts
awarenessClarification: {
  required: boolean;
  status: 'NOT_REQUIRED' | 'PENDING' | 'RESOLVED';
  reasons: Message[];            // AWARENESS_CLARIFICATION_INSUFFICIENT_INFORMATION | AWARENESS_CLARIFICATION_VAGUE_SOURCE
  outcome: 'AWARE' | 'IN_DOUBT' | 'NOT_AWARE' | null;
  justification: string | null; decidedBy: string | null; decidedByName: string | null; decidedAt: string | null;
  history: Array<{ outcome: string; justification: string; decidedBy: string; decidedAt: string }>;
};
canResolveAwarenessClarification: boolean;   // CaseDetail, Top-Level
awarenessClarificationPending: boolean;      // CaseSummary
```

`POST /api/cases/{caseId}/awareness-clarification`

- Body: `{ outcome: 'AWARE' | 'IN_DOUBT' | 'NOT_AWARE', justification: string }`
- Rollen: RAReviewer oder PRRC (sonst 403 `ROLE_REQUIRED`).
- Erlaubte Status: `AI_FAILED`, `MEDICAL_REVIEW`, `INFO_REQUESTED`, `DEFERRED`, `RA_REVIEW` (sonst 409 `INVALID_STATUS_FOR_CLARIFICATION`).
- Begründung Pflicht (422 `JUSTIFICATION_REQUIRED`). Mehrfach entscheidbar, alle Entscheidungen bleiben in `history`.
- Antwort: `CaseDetail`. Ledger: `AWARENESS_CLARIFICATION_DECIDED` und `ReviewDecision` vom Typ `AWARENESS_CLARIFICATION`.
- Kein Statuswechsel. Die Klärung läuft parallel zu Medical Review und Nachforderung.

**Pflicht** ist die Klärung bei Kategorie `INSUFFICIENT_INFORMATION` oder bei Verlässlichkeit `VAGUE` (setzt der Server).

**Wirkung:** Die Frist ändert sich bei keinem Ergebnis.

| Ergebnis | Wirkung |
|---|---|
| `AWARE` | Regulärer Weg. Fristgerechte Meldung, wenn nötig unvollständig. |
| `IN_DOUBT` | `NOT_REPORTABLE` gesperrt (422 `AWARENESS_IN_DOUBT_REPORT_REQUIRED`). Erwartet wird eine unvollständige Erstmeldung (`REPORTABLE`/`MIR_INITIAL`), parallel Nachforderung, danach Folgemeldung. |
| `NOT_AWARE` | Storniert keine Frist. Gibt nur `NOT_REPORTABLE` frei (Vier-Augen, Begründung). **VORLÄUFIG E3** |
| offen (`PENDING`) | `NOT_REPORTABLE` → 422 `AWARENESS_CLARIFICATION_REQUIRED` |

**D – Abgelehnt:**

- ein neuer Status `CLARIFICATION_PENDING`;
- die RA-Entscheidung `NEEDS_CLARIFICATION`;
- `CONFIRMED_INCIDENT`/`NOT_AN_INCIDENT`/`STILL_INSUFFICIENT`.

Begründung: Die Klärung muss in jedem offenen Status möglich sein, und ihr Ergebnis darf keinen eigenen Weg zu „keine
Frist“ öffnen.

### 3.5 Unvollständige Erstmeldung (STABIL; Pflichtfeldliste VORLÄUFIG)

Neue Felder am Bericht:

- `reports[].completeness: { complete: boolean; missingFields: Array<{ key: string; label: string; section: string; sectionTitle: string }> } | null`
  - nur MIR-Typen, sonst `null`;
  - `key` ist der Feldpfad wie in `sections[].fields[].key`, etwa `device.lotNumber` oder `incident.patient.ageYears`;
  - `section` ist der Abschnittsschlüssel wie in `sections[].key`;
  - `label` ist in der Anfragesprache, ebenso `sectionTitle` (Abschnittstitel, v1.5).
- `reports[].incompleteAcknowledged: { by: string; byName: string | null; at: string; justification: string } | null`

`POST /api/cases/{caseId}/reports/{reportId}/approve` bekommt zwei optionale Felder: `acknowledgeIncomplete?: boolean`
und `incompleteJustification?: string`.

- Ist `completeness.complete = false` und keine Bestätigung angegeben: 422 `REPORT_INCOMPLETE_ACK_REQUIRED` (+ `missingFields`).
- Bestätigung ohne Begründung: 422 `JUSTIFICATION_REQUIRED`.
- Vier-Augen bleibt unverändert (403 `FOUR_EYES_VIOLATION`).

**E – Antwort:**

- Alle MIR-Typen dürfen unvollständig freigegeben werden. `MIR_FINAL` zeigt die Warnung `REPORT_FINAL_INCOMPLETE_WARNING`.
- Fehlende Werte bleiben im Payload `null` und werden aufgelistet. Sie werden nie erfunden.
- Nach dem ACK einer `MIR_INITIAL` legt der Server wie bisher eine `FOLLOW_UP`-Frist an.

**Pflichtfeldliste (VORLÄUFIG, v1.5):**

- alle MIR-Typen: `device.udiDi`, `device.tradeName`, `device.lotNumber`, `incident.awarenessDate`,
  `incident.incidentDate`, `incident.countryOfIncident`, `incident.eventDescription`, `incident.patientOutcome`,
  `incident.patient.ageYears`, `incident.patient.sex`, `incident.imdrfCodes.A`, `incident.imdrfCodes.E`,
  `investigation.preliminaryResults`;
- `MIR_FINAL` zusätzlich `investigation.causality` und `investigation.correctiveAction`. Dort zählt
  `causality = UNDER_INVESTIGATION` als fehlend.
- `null`, leere Texte und leere Listen zählen als fehlend.

### 3.6 Verknüpfte Folgemeldung (STABIL)

`POST /api/cases/{caseId}/reports/{reportId}/follow-up`

- Body: `{ reportType: 'MIR_FOLLOWUP' | 'MIR_FINAL', reason: string }` → 201 `RegulatoryReport` (neuer Entwurf).
- Rollen: RAReviewer oder PRRC (403).
- `reason` ist Pflicht (422 `JUSTIFICATION_REQUIRED`).
- Voraussetzungen, geprüft in fester Reihenfolge (v1.1). Der erste Treffer ist `followUpBlock` bzw. der Fehler:
  1. `NOT_MIR`: Bezugsbericht ist kein `MIR_INITIAL|MIR_FOLLOWUP|MIR_FINAL`.
  2. `CASE_CLOSED`: Fall ist `CLOSED` oder `CLOSED_NOT_REPORTABLE` (auch nach ACK einer `MIR_FINAL`).
  3. `FOLLOW_UP_ALREADY_OPEN`: Die Kette hat eine noch nicht bestätigte Folgemeldung → 409 `FOLLOW_UP_ALREADY_OPEN`.
  4. `NOT_LATEST_IN_CHAIN` (neu in v1.1, additiv): Die Kette enthält einen neueren Bericht (höhere `sequence`).
     Die Kette ist linear, Folgemeldungen gibt es nur am neuesten Bericht.
  5. `PARENT_NOT_ACKNOWLEDGED`: Bezugsbericht ist nicht bestätigt (ACK).
  6. `CASE_NOT_ACKNOWLEDGED`: Fall steht nicht auf `ACKNOWLEDGED`.
  - Bei 1., 2. und 4.–6.: 409 `FOLLOW_UP_NOT_ALLOWED` mit `reasonCode` = Schlüssel.
- Neuer Übergang `ACKNOWLEDGED → REPORT_DRAFTED` (nur RAReviewer oder PRRC). Danach der reguläre Weg: bearbeiten, Freigabe (Vier-Augen,
  Vollständigkeit), Übermittlung, ACK.
- Payload:
  - aktuelle Falldaten;
  - `previousReference` = EUDAMED-Referenz der Erstmeldung (Gateway-Feld `administrativeInformation/previousReference`);
  - `reportVersion` = `sequence + 1`.
- ACK einer Folgemeldung:
  - offene `FOLLOW_UP`-Frist → `MET`;
  - `MIR_FOLLOWUP` → neue `FOLLOW_UP`-Frist, Fall zurück auf `ACKNOWLEDGED`;
  - `MIR_FINAL` → `CLOSED`, analog zum bisherigen Abschluss nicht-initialer Berichte.
  - Je Berichtskette gibt es höchstens eine offene `FOLLOW_UP`-Frist (v1.5).

Neue Felder am Bericht:

```ts
parentReportId: string | null; initialReportId: string | null; sequence: number;   // 0 = Erstmeldung
initialEudamedReference: string | null; followUpReportIds: string[]; followUpReason: string | null;
canCreateFollowUp: boolean;
followUpBlock: null | 'NOT_MIR' | 'CASE_CLOSED' | 'FOLLOW_UP_ALREADY_OPEN' | 'NOT_LATEST_IN_CHAIN' |
               'PARENT_NOT_ACKNOWLEDGED' | 'CASE_NOT_ACKNOWLEDGED';   // v1.1
```

`followUpBlock` hängt nicht von der Rolle ab. `canCreateFollowUp` ist `true` genau dann, wenn `followUpBlock = null` ist
und die Person RAReviewer oder PRRC ist. Fehlt nur die Rolle, ist `followUpBlock = null` und `canCreateFollowUp = false`.

`followUpReportIds` enthält nur die direkten Folgeberichte (`parentReportId` = dieser Bericht). `initialEudamedReference`
ist die EUDAMED-Referenz der Erstmeldung der Kette und steht auch an der Erstmeldung selbst (v1.5).

**F – Antwort:** eigener Endpoint. Der Bezugsbericht kommt aus dem Pfad und ist damit Pflicht. Die
RA-Review-`reportType` `MIR_FOLLOWUP`/`MIR_FINAL` bleiben nur aus Kompatibilitätsgründen erhalten; neue Folgemeldungen
laufen ausschließlich über diesen Endpoint.

## 4. M4 SPHT (STABIL; Kriterienliste VORLÄUFIG E4)

`criticalityProposal.spht` (bool) bleibt und bedeutet: SPHT-Kategorie angewendet (Regel oder menschliche Bestätigung).
Neu hinzu kommt:

```ts
criticalityProposal.sphtCheck: {
  proposed: boolean; proposedBy: Array<'RULES' | 'MEDICAL_AGENT' | 'RISK_AGENT' | 'VERIFIER'>;
  status: 'NOT_PROPOSED' | 'CONFIRMED_BY_RULE' | 'REVIEW_REQUIRED' | 'CONFIRMED_BY_REVIEWER' | 'REJECTED_BY_REVIEWER';
  criteriaMet: Message[]; criteriaOpen: Message[];
  statisticsBasis: null | { window: 'CALENDAR_QUARTER'; sameLotClusterSize: number | null; clusterWindowDays: number | null;
                            ratePer1000: number | null; baselineRatePer1000: number | null; pValue: number | null;
                            source: 'SQL' | 'FABRIC' };   // v1.5: FABRIC
  decisionRequired: boolean;
  decision: 'CONFIRM' | 'REJECT' | null; decidedBy: string | null; decidedByName: string | null; decidedAt: string | null;
  justification: string | null;
}
CaseSummary.sphtReviewRequired: boolean
```

**Regeln:**

- Die Kategorie SPHT setzen nur die deterministischen Regelkriterien (`CONFIRMED_BY_RULE`).
- Schlägt nur ein Agent SPHT vor, gewinnt er nicht über „strengere Kategorie gewinnt“. Die Kategorie wird dann die
  strengste Nicht-SPHT-Kategorie. Zusätzlich:
  - `status = REVIEW_REQUIRED`;
  - 2-Tage-Schutzfrist (vorläufig);
  - `decisionRequired = true` und `CaseSummary.sphtReviewRequired = true`. `manualAssessmentRequired` bleibt
    unverändert (Korrektur v1.5, wie §2 in v1.3).
- Es gibt keine erfundene Mindestfallzahl. Ein schwerwiegender Einzelfall wird nicht still ausgeschlossen.
- Die Statistik ist dieselbe deterministische Backend-Berechnung, die der Risk-Agent erhält (Kalenderquartal wie
  bisher). `source` nennt ihre Herkunft: `FABRIC` = konsistenzgeprüfte Fabric-Sichten, `SQL` = Azure SQL, auch im
  SQL-Fallback (v1.5).

**Medical Review**, neue Felder `sphtDecision?: 'CONFIRM' | 'REJECT'` mit `justification`:

- Pflicht bei `ACCEPT`/`ACCEPT_WITH_CHANGES`, wenn `decisionRequired`. Sonst 422 `SPHT_DECISION_REQUIRED`.
- `CONFIRM` setzt die Kategorie SPHT. `changes.spht = true` wirkt weiterhin gleich. `CONFIRM` ist eine eigene
  Kategorieänderung; bei einem Verifier-Dissens passt dazu nur `dissentResolution = OWN_ASSESSMENT` (v1.5, §17).
- `REJECT` lässt die Kategorie unverändert. Die 2-Tage-Schutzfrist wird zur `pendingRelaxation` (Quelle `SPHT_REJECTED`).
- `sphtDecision` ist nur bei `decisionRequired = true` zulässig, sonst 422 `VALIDATION_ERROR` (v1.1). Eine regelbestätigte
  SPHT (`CONFIRMED_BY_RULE`) bewertet man wie bisher über `ACCEPT_WITH_CHANGES` abweichend (`changes.spht = false` oder
  eigene Kategorie). Auch das wird zur `pendingRelaxation`.

**Ziel der Lockerung nach `REJECT` (v1.1)**, also `pendingRelaxation.after`:

1. Mit eigener Kategorie (`ACCEPT_WITH_CHANGES` mit `changes.category` bzw. `deadlineDays`) gilt deren Frist.
2. Sonst gilt die Frist der Kategorie ohne SPHT. Bei reinem Agentenvorschlag ist das `criticalityProposal.category`, also
   die strengste Nicht-SPHT-Kategorie aus Regeln, Agenten und Verifier. Die weiter geltenden Schutzhinweise aus
   Abschnitt 1 (Tod/unerwartet, Therapieverlust, strengerer Verifier, Informationsmangel) sind die Untergrenze.
3. Ergibt 2. keine Meldefrist, gilt konservativ `DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION` mit 10 Tagen (nicht 15).
   `deadlineProtection.reasons` enthält dann `DEADLINE_RELAXATION_SPHT_REJECT_FALLBACK`. **VORLÄUFIG (E8)**. Weiter
   lockern lässt sich nur über eine eigene Kategorie (1.) mit RA-Bestätigung oder über RA `NOT_REPORTABLE`, jeweils im
   Vier-Augen-Prinzip.

Die 2-Tage-Frist läuft in allen Fällen bis zur RA-Entscheidung weiter.

## 5. M2 Literatur-Einzelfall (STABIL)

```ts
CaseDetail.alreadyReported: null | {
  status: 'CONFIRMED_DUPLICATE' | 'POSSIBLE_MATCH' | 'NO_MATCH' | 'UNKNOWN';
  matchedCaseId: string | null; matchedCaseNumber: string | null; matchedReportId: string | null;
  eudamedReference: string | null;
  basis: Message[];              // ALREADY_REPORTED_* (Abschnitt 9)
  publicationClaim: string | null; // Aussage der Publikation („bereits gemeldet“) – nie selbst Bestätigung
  followUpCheckRequired: boolean;  // bestätigte Dublette mit neuer Information → Folgemeldung am gemeldeten Fall prüfen
}
```

**Regeln:**

- Eine Publikation, die einen einzelnen Patienten beschreibt, wird auf Meldepflicht geprüft. Sie ist nicht pauschal
  `NO_INDIVIDUAL_INCIDENT`.
- `CONFIRMED_DUPLICATE` gibt es nur über einen bestehenden, menschlich bestätigten Dubletten-Link zu einem Fall mit
  Meldung. Dafür gibt es die bestehenden Endpoints `POST /api/cases/{id}/links` und `…/links/{linkId}/remove`.
- Es gibt keinen neuen Behördenkanal und keine automatische Übermittlung.

Umgesetzt mit v1.6. Statuswerte, `basis` und `followUpCheckRequired` stehen in Abschnitt 18 Nr. 2.

## 6. M5 Korrelation (STABIL; Schwellwert E5 am 23.11. entschieden)

Neue Felder:

- `correlations.similarityThreshold: number` (Standard 0,80, E5)
- `correlations.weakLinksFiltered: number`
- Einträge in `correlations.items[]` mit `kind = SIMILAR_CASE` und `similarity` unter dem Schwellwert erscheinen nicht mehr;
  sie zählen auch nicht in `similarIncidentsCount` der MIR.

`SAME_LOT`, `LITERATURE`, `AUTHORITY_NOTICE` und deterministische Dubletten-Links sind davon nicht betroffen. Medizinische Agenten erhalten über die
Ähnlichkeitssuche keine Entscheidungen oder Kategorien anderer Fälle. Präzedenzwissen kommt nur über den
QA-freigegebenen Präzedenzpfad nach der blinden Erstbewertung (`precedentReconciliation`, unverändert).

Umgesetzt mit v1.6. Der Schwellwert ist über `CORRELATION_SIMILARITY_THRESHOLD` konfigurierbar (Abschnitt 18 Nr. 3).

## 7. M6 Präzedenzfall-Kandidaten

Keine neuen Endpoints und keine neuen Felder. Die vier Kandidaten PC1–PC4 sind Mustersignale. Zum Präzedenzfall werden
sie erst nach Abschluss ihres Falls über den bestehenden QA-Präzedenzpfad (Lernkreislauf). v1.6 weicht hier von der
Planung ab: Die Kandidaten erscheinen nicht automatisch als `CANDIDATE`. Neu ist nur der 409 für Evaluationsdaten
(Abschnitt 18 Nr. 4).

## 8. Fehlercodes (neu)

| HTTP | `code` | Auslöser |
|---|---|---|
| 422 | `DISSENT_RESOLUTION_REQUIRED` | ACCEPT ohne `dissentResolution` bei `resolutionRequired` |
| 422 | `DISSENT_RESOLUTION_CONFLICT` | `ADOPT_VERIFIER`/`KEEP_PRIMARY` mit widersprechender Kategorieänderung; v1.5 auch `sphtDecision` gegen die Auflösung (§17) |
| 422 | `DISSENT_ADOPT_NOT_DERIVABLE` | Verifier-Bewertung ergibt keine Kategorie |
| 422 | `DISSENT_OWN_ASSESSMENT_CHANGES_REQUIRED` | `OWN_ASSESSMENT` ohne eigene Kategorie/Frist |
| 422 | `SPHT_DECISION_REQUIRED` | ACCEPT ohne `sphtDecision` bei `decisionRequired` |
| 422 | `DEADLINE_RELAXATION_NOT_PERMITTED` | Feldkorrektur würde eine laufende Frist verlängern (+ `deadlineImpact`) |
| 409 | `DEADLINE_CHANGE_CONFIRMATION_REQUIRED` | bestehend; neu auch RA `REPORTABLE` mit Lockerung (+ `deadlineImpact`) |
| 403 | `FOUR_EYES_VIOLATION` | bestehend; neu auch RA-Lockerung/`NOT_REPORTABLE` durch die medizinische Entscheiderin/den medizinischen Entscheider |
| 422 | `AWARENESS_CLARIFICATION_REQUIRED` | `NOT_REPORTABLE` bei offener Kenntnis-Klärung |
| 422 | `AWARENESS_IN_DOUBT_REPORT_REQUIRED` | `NOT_REPORTABLE` bei Ergebnis `IN_DOUBT` |
| 409 | `INVALID_STATUS_FOR_CLARIFICATION` | Kenntnis-Klärung im falschen Status |
| 422 | `REPORT_INCOMPLETE_ACK_REQUIRED` | Freigabe eines unvollständigen MIR ohne Bestätigung (+ `missingFields`) |
| 409 | `FOLLOW_UP_ALREADY_OPEN` | es gibt schon eine offene Folgemeldung |
| 409 | `FOLLOW_UP_NOT_ALLOWED` | Voraussetzungen fehlen (+ `reasonCode` wie `followUpBlock`; v1.1 auch `NOT_LATEST_IN_CHAIN`) |
| 409 | `CONFLICT` | bestehend (allgemein); v1.6 auch Vorschlag oder Freigabe eines Präzedenzfalls, dessen Quellfall als Evaluationsdaten markiert ist (§18 Nr. 4) |
| 422 | `VALIDATION_ERROR` | bestehend; Klarstellung v1.6: RA-Entscheidung gegen die KI-Tendenz ohne `reasonCode` (§18 Nr. 5) |

## 9. Textschlüssel (`messageCode`)

| messageCode | Parameter | de | en |
|---|---|---|---|
| `DEADLINE_PROTECTION_SPHT_PROPOSED` | `proposedBy` | SPHT vorgeschlagen ({proposedBy}) – 2-Tage-Schutzfrist läuft bis zur fachlichen Entscheidung. | SPHT proposed ({proposedBy}) – 2-day protective deadline runs until the expert decision. |
| `DEADLINE_PROTECTION_DEATH_OR_UNANTICIPATED` | – | Hinweis auf Tod oder unerwartete schwerwiegende Verschlechterung – 10-Tage-Schutzfrist. | Indication of death or unanticipated serious deterioration – 10-day protective deadline. |
| `DEADLINE_PROTECTION_THERAPY_LOSS` | – | Therapieverlust eines aktiven Implantats – 10-Tage-Schutzfrist. | Loss of therapy of an active implant – 10-day protective deadline. |
| `DEADLINE_PROTECTION_INSUFFICIENT_INFORMATION` | – | Unzureichende Angaben – die vorläufige 15-Tage-Frist läuft weiter; fehlende Angaben halten sie nicht an. | Insufficient information – the provisional 15-day deadline keeps running; missing information does not stop it. |
| `DEADLINE_PROTECTION_VERIFIER_STRICTER` | `days` | Verifier bewertet strenger ({days} Tage) – Schutzfrist bis zur Auflösung des Dissenses. | Verifier assesses more strictly ({days} days) – protective deadline until the dissent is resolved. |
| `DEADLINE_PROTECTION_FAILSAFE` | – | KI-Bewertung fehlgeschlagen – 10-Tage-Fail-safe-Frist. | AI assessment failed – 10-day fail-safe deadline. |
| `DEADLINE_RELAXATION_BLOCKED` | `source` | Automatische Fristlockerung verhindert ({source}) – die strengere Frist bleibt bestehen. | Automatic deadline relaxation prevented ({source}) – the stricter deadline remains. |
| `DEADLINE_RELAXATION_SPHT_REJECT_FALLBACK` (v1.1) | – | SPHT abgelehnt; ohne eigene Kategorie ist keine Meldefrist ableitbar – Ziel konservativ 10 Tage (Tod/unerwartete schwerwiegende Verschlechterung). Bis zur RA-Entscheidung läuft die 2-Tage-Frist. | SPHT rejected; no reporting deadline derivable without an own category – conservative target 10 days (death/unanticipated serious deterioration). The 2-day deadline runs until the RA decision. |
| `DEADLINE_RELAXATION_PENDING` | – | Fristlockerung vorgeschlagen – Bestätigung im RA Review (Vier-Augen) erforderlich; bis dahin gilt die strengere Frist. | Deadline relaxation proposed – confirmation in RA review (four-eyes) required; the stricter deadline applies until then. |
| `INFO_REQUEST_DEADLINE_RUNNING` | – | Angaben angefordert – die Meldefrist läuft unverändert weiter (Art. 87 Abs. 6/7 MDR). | Information requested – the reporting deadline keeps running (Art. 87(6)/(7) MDR). |
| `AWARENESS_BASIS_SIGNAL_DATE` | – | Kenntnisdatum aus der Signalerfassung. | Awareness date as recorded with the signal. |
| `AWARENESS_BASIS_RECEIPT` | – | Kein Kenntnisdatum angegeben – Eingangszeitpunkt verwendet. | No awareness date supplied – receipt time used. |
| `AWARENESS_BASIS_MANUAL_CORRECTION` | `by` | Kenntnisdatum korrigiert durch {by}. | Awareness date corrected by {by}. |
| `AWARENESS_CLARIFICATION_INSUFFICIENT_INFORMATION` | – | Unzureichende Angaben – RA/PRRC klärt, ob bereits Kenntnis eines möglicherweise meldepflichtigen Vorkommnisses besteht. | Insufficient information – RA/PRRC clarifies whether awareness of a potentially reportable incident already exists. |
| `AWARENESS_CLARIFICATION_VAGUE_SOURCE` | `sourceType` | Vage Mitteilung ({sourceType}) – Kenntnis-Klärung durch RA/PRRC erforderlich. | Vague notification ({sourceType}) – awareness clarification by RA/PRRC required. |
| `AWARENESS_IN_DOUBT_HINT` | – | Im Zweifel: fristgerechte, ggf. unvollständige Erstmeldung; parallel Angaben anfordern, später Folgemeldung. | When in doubt: timely, possibly incomplete initial report; request information in parallel, follow-up report later. |
| `SPHT_CRITERION_SAME_LOT_CLUSTER` | `clusterSize`, `windowDays` | Cluster gleicher Charge: {clusterSize} Fälle in {windowDays} Tagen (Regelkriterium). | Same-lot cluster: {clusterSize} cases in {windowDays} days (rule criterion). |
| `SPHT_CRITERION_INDICATOR` | `indicator` | Belegtes SPHT-Kriterium: {indicator}. | Evidenced SPHT criterion: {indicator}. |
| `SPHT_CRITERION_OPEN_RATE_SIGNAL` | `ratePer1000`, `pValue` | Ratenanstieg ({ratePer1000}/1 000, p = {pValue}) – SPHT-Relevanz fachlich zu bewerten. | Rate increase ({ratePer1000}/1,000, p = {pValue}) – SPHT relevance requires expert assessment. |
| `SPHT_CRITERION_OPEN_AGENT_ONLY` | `proposedBy` | SPHT nur von {proposedBy} vorgeschlagen – kein Regelkriterium erfüllt. | SPHT proposed only by {proposedBy} – no rule criterion met. |
| `ALREADY_REPORTED_DUPLICATE_LINK` | `caseNumber`, `eudamedReference` | Bestätigte Dublette von {caseNumber} (EUDAMED {eudamedReference}). | Confirmed duplicate of {caseNumber} (EUDAMED {eudamedReference}). |
| `ALREADY_REPORTED_POSSIBLE_MATCH` | `caseNumber` | Mögliche Übereinstimmung mit {caseNumber} – Abgleich bestätigen oder verwerfen. | Possible match with {caseNumber} – confirm or reject. |
| `ALREADY_REPORTED_PUBLICATION_CLAIM_UNVERIFIED` | – | Die Publikation gibt an, der Fall sei gemeldet – kein bestätigter Abgleich. | The publication states the case was reported – no confirmed match. |
| `ALREADY_REPORTED_NO_MATCH` | – | Kein gemeldeter Fall gefunden. | No reported case found. |
| `ALREADY_REPORTED_FOLLOW_UP_CHECK` | `caseNumber` | Neue Informationen zu {caseNumber} – Folgemeldung prüfen. | New information on {caseNumber} – check follow-up report. |
| `REPORT_INCOMPLETE_HINT` | `count` | {count} Pflichtangaben fehlen – Freigabe als unvollständige Meldung nur mit Bestätigung und Begründung. | {count} required fields missing – approval as incomplete report only with acknowledgement and justification. |
| `REPORT_FINAL_INCOMPLETE_WARNING` | – | Abschlussmeldung ist unvollständig. | Final report is incomplete. |

`messageParams.eudamedReference` von `ALREADY_REPORTED_DUPLICATE_LINK` kann `null` sein (Abschnitt 18 Nr. 2). Das UI
zeigt dann „Bestätigte Dublette von {caseNumber} (noch keine EUDAMED-Referenz).“ bzw. „Confirmed duplicate of
{caseNumber} (no EUDAMED reference yet).“

## 10. Fachentscheidungen (offen; E5 und E7 am 23.11. entschieden)

| Nr. | Frage | Zwischenregel bis zur Entscheidung bzw. getroffene Entscheidung |
|---|---|---|
| E1 | Darf RA im Vier-Augen-Prinzip eine Fristlockerung nach medizinischer Herabstufung bestätigen? | ja, mit Begründung, gekennzeichnet VORLÄUFIG |
| E2 | Darf eine Feldkorrektur eine laufende Frist verlängern (späteres Kenntnisdatum, z. B. Erfassungsfehler, oder Jurisdiktionskorrektur), und durch wen? | gesperrt (422) |
| E3 | Beendet `NOT_AWARE` den Fristenschutz? | nein; nur `NOT_REPORTABLE` wird freigegeben (Vier-Augen) |
| E4 | SPHT-Kriterien: Bestätigung der Regelwerkskriterien (Cluster gleicher Charge, belegte Indikatoren); ist ein reiner Ratenanstieg ein Kriterium? | Ratenanstieg (p < 0,05, Rate über Baseline, schwerwiegende Kategorie) → Fachklärung `REVIEW_REQUIRED` |
| E5 | Schwellwert für SIMILAR_CASE | **Entschieden am 23.11.:** 0,80 als Standard, weiter konfigurierbar über `CORRELATION_SIMILARITY_THRESHOLD`; gefiltert wird beim Lesen (Abschnitt 18 Nr. 3) |
| E6 | Grundzuordnung Quellentyp → Verlässlichkeit | Tabelle im Regelwerk, VORLÄUFIG |
| E7 | Freigabe der Präzedenzfall-Kandidaten (v1.6: vier, PC1–PC4) | **Entschieden am 23.11.:** nur durch QA im bestehenden Pfad (Vorschlag nach Fallabschluss, Freigabe im Vier-Augen-Prinzip); PC4 erst nach der Expertenentscheidung zur Therapieverlust-Schwelle (Eval2 P2 Nr. 5, weiter offen) |
| E8 | Ziel der Lockerung nach SPHT-Ablehnung, wenn ohne SPHT keine Meldefrist ableitbar ist (v1.1) | 10 Tage (`DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION`); weiter nur über eigene Kategorie mit RA-Bestätigung oder `NOT_REPORTABLE` (Vier-Augen) |

## 11. Lieferplan im Integrationsstand

Jeder Teilstand wird mit Commit-Hash gemeldet.

1. **So 22.11. abends, geliefert Mo 23.11. morgens:** Fristenschutz R1 (Abschnitt 1) mit Regressionstests
   (`backend/tests/test_deadline_guard.py`), einschließlich `deadlineProtection` und `Deadline.provisional`.
2. **Mo 23.11. vormittags (R2a):** M1 (`dissent.*`, `dissentResolution`, Quelle `DISSENT_RESOLUTION`), Abschnitt 15.
3. **Mo 23.11. mittags (R2b), geliefert Mo 23.11. nachmittags (Abschnitt 16):**
   - `awareness`, `missingInformationItems`/`informationRequests`, `sourceAssessment`;
   - `awarenessClarification` mit Endpoint und den Sperren bei `NOT_REPORTABLE`.
4. **Mo 23.11. abends, geliefert Mo 23.11. nachmittags (R3, Abschnitt 17):** `completeness`/Freigabe mit Bestätigung,
   Folgemeldung (Endpoint, Lineage, ACK), `sphtCheck`.
5. **Di 24.11. mittags, geliefert Mo 23.11. abends (R4, Abschnitt 18):** `alreadyReported`, Korrelationsschwelle,
   Präzedenzfall-Kandidaten, Dokumentation.

## 12. Klarstellungen (Rückfragen Frontend, 22.11.)

1. `sphtDecision` und `dissentResolution` nutzen die allgemeine `justification` des Medical Reviews. Es gibt kein eigenes
   Begründungsfeld.
2. `OWN_ASSESSMENT` nutzt die bestehenden `changes`-Felder `category`, `deadlineDays`, `serious` und `spht`.
3. Eine `pendingRelaxation` wird nur über RA `REPORTABLE` mit `confirmDeadlineChange` entschieden (`true` bestätigt, `false`
   behält die strengere Frist). `NOT_REPORTABLE` storniert wie bisher ohne `confirmDeadlineChange`. Es gelten aber
   Vier-Augen-Prinzip und die Sperren der Kenntnis-Klärung.
4. Fehler-Extras wie `missingFields`, `reasonCode` und `deadlineImpact` stehen auf oberster Ebene des Fehler-Bodys.
5. `informationStatus` und `informationRequests` stehen auf oberster Ebene von `CaseDetail`, `informationStatus` zusätzlich in
   `CaseSummary`. `medicalAssessment` hat heute kein `informationStatus`. `medicalAssessment.informationSufficient` und
   `missingInformation` bleiben unverändert.
6. Kategorie- und Fristtyp-Enums (v1.2). Es gibt zwei Wertebereiche, die nie gemischt werden:
   - **UI-Kategorie** `SPHT|DEATH_OR_SERIOUS_DETERIORATION|SERIOUS_INCIDENT|NON_SERIOUS|NOT_AN_INCIDENT`. Sie steht in
     `CaseSummary.criticality`, `criticalityProposal.category`, `reportability.proposal.category` und in den
     Request-Feldern `changes.category`. `INSUFFICIENT_INFORMATION`, `EXPECTED_SIDE_EFFECT` und `TREND` erscheinen dort als
     `NON_SERIOUS`, `NOT_DEVICE_RELATED` und `NO_INDIVIDUAL_INCIDENT` als `NOT_AN_INCIDENT` (Backend `schemas.RULE_TO_UI`).
   - **Regelwerk-Namen** (Regelkategorie bzw. `DeadlineType`) stehen in diesen Feldern:
     - `ruleCategory` (CaseSummary/CaseDetail, `criticalityProposal`, `reportability.proposal`);
     - `criticalityProposal.aiCategory`, `criticalityProposal.deadlineKey`, `criticalityProposal.resolution`;
     - `medicalAssessment.dissent.primary`/`.verifier` (`category`, `deadline`) und `dissent.protectiveDeadlineType`;
       `dissent.adoptVerifierCategory` ist dagegen UI-Kategorie (v1.3);
     - in allen Fristtyp-Feldern: `Deadline.deadlineType`, `Alert.deadlineType`, `DeadlineRef.deadlineType`,
       `deadlineImpact.deadlineType`, `deadlineImpact.items[].deadlineType`/`targetDeadlineType` und
       `deadlineProtection.protectiveDeadlineType`/`proposalDeadlineType`.
   - `DeadlineType` der Vorkommnis-Meldefristen ist `SPHT` (2 Tage), `DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION` (10)
     oder `OTHER_SERIOUS_INCIDENT` (15). `DEATH_OR_SERIOUS_DETERIORATION` ist nur UI-Kategorie, nie `DeadlineType`.
     Weitere Fristarten (z. B. Trend) behalten ihre bisherigen Werte.
   - Das E8-Rückfallziel ist eine Frist in `pendingRelaxation.after[]` mit `deadlineType` =
     `DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION` und `days` = 10. Bei `REJECT` ändert sich die Kategorie nicht, daher
     gibt es dafür kein UI-Kategoriefeld.
   - Für die Anzeige von Fristtypen `Deadline.label` bzw. `days` verwenden.

## 13. Änderungen v1.1 (22.11. abends, Rückfragen Frontend)

1. §4: Das Ziel der Lockerung nach SPHT-`REJECT` steht fest. Der Rückfall ist 10 Tage mit dem exakten `DeadlineType`
   `DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION`. Als `DeadlineType` gibt es den Mock-Namen
   `DEATH_OR_SERIOUS_DETERIORATION` nicht; er ist nur UI-Kategorie (präzisiert in v1.2, §12.6). Neu sind
   Zwischenregel E8 und der Textschlüssel `DEADLINE_RELAXATION_SPHT_REJECT_FALLBACK`. `sphtDecision` gilt nur bei
   `decisionRequired`.
2. §3.6: `followUpBlock` ist aufgenommen und bestätigt den Mock. Die Reihenfolge ist fest, `PARENT_NOT_ACKNOWLEDGED`
   kommt vor `CASE_NOT_ACKNOWLEDGED`. Neu ist `NOT_LATEST_IN_CHAIN`.
3. §3.2: Alle neun festen Schlüssel werden ab dem Teilstand vom 23.11. real geprüft. Zusätzlich zur Mock-Liste kommen
   `DEVICE_IDENTIFICATION`, `IMPLANT_DATE` und `AI_n` (Label aus `label`).

## 14. Änderungen v1.2 (23.11. morgens, Teilstand Fristenschutz R1)

1. Abschnitt 1 ist im Backend umgesetzt. Regressionstests: `backend/tests/test_deadline_guard.py`.
   - Automatische Pfade (KI-Lauf, Re-Run, Fail-safe, Trendfall) lockern und stornieren keine offene Frist.
   - Das Medical Review schlägt eine Lockerung nur vor (`pendingRelaxation`, Quelle `MEDICAL_REVIEW`).
   - RA entscheidet mit `confirmDeadlineChange` im Vier-Augen-Prinzip. `NOT_REPORTABLE` verlangt ebenfalls eine zweite
     Person.
   - Ein späteres Kenntnisdatum wird mit 422 abgelehnt, auch mit Bestätigung.
2. §1.1 präzisiert: Vergleich bei gleicher Fälligkeit, Quellen der 2- und 10-Tage-Hinweise, Hinweise nur bei vorhandener
   Fristgrundlage, Fail-safe.
3. §1.3: Belegung bei verhinderter Lockerung (`DEADLINE_RELAXATION_BLOCKED` in `reasons`, Typ und Tage der
   weiterlaufenden Frist).
4. §12.6 neu (UI-Kategorie vs. Regelwerk-Namen); §13.1 präzisiert.
5. Noch nicht in diesem Teilstand:
   - die Sperren der Kenntnis-Klärung bei `NOT_REPORTABLE` (`AWARENESS_CLARIFICATION_REQUIRED`,
     `AWARENESS_IN_DOUBT_REPORT_REQUIRED`), sie kommen mit §3.4;
   - die `pendingRelaxation`-Quellen `DISSENT_RESOLUTION` (M1) und `SPHT_REJECTED` (M4).

## 15. Änderungen v1.3 (23.11. vormittags, Teilstand M1 R2a)

1. Abschnitt 2 ist im Backend umgesetzt. Regressionstests: `backend/tests/test_dissent_resolution.py`.
2. Korrektur zu v1.2: Dissens setzt `manualAssessmentRequired` nicht. Das Flag bleibt Fail-safe („KI-Bewertung fehlt“).
   Neu ist `CaseSummary.dissentResolutionPending`. Die UI zeigt das Auswahlfeld, solange
   `resolutionRequired && !humanResolution`, unabhängig von `direction`.
3. Präzisiert: Regeln für `direction` (Entscheidungsfelder vor Kausalität, Rang von `category = null`) und
   `underReportingRisk` (nur handlungsauslösende Kategorien, Meldepflicht oder Frist).
4. Neu: `dissent.adoptVerifierCategory` (UI-Kategorie oder `null`) und `reviewDecisions[].dissentResolution`.
5. Die `pendingRelaxation`-Quelle `DISSENT_RESOLUTION` ist live. Lockert eine Auflösung die laufende Frist, gilt §1.2.
6. Beispiele aus dem Mock:
   - S12 wie ausgeliefert: `VERIFIER_STRICTER` mit `{category: STRICTER, causality: STRICTER}`, `underReportingRisk = false`,
     keine Schutzfrist, `adoptVerifierCategory = null`. Der Verifier hält einen Produktbezug für möglich, sieht aber
     keinen Schaden. Auflösung daher über `KEEP_PRIMARY` oder `OWN_ASSESSMENT`.
   - S12 mit Revisionsoperation (Testvariante): `underReportingRisk = true`, Schutzfrist `OTHER_SERIOUS_INCIDENT` 15 Tage,
     `adoptVerifierCategory = SERIOUS_INCIDENT`.
7. Agentenisolation (§2 „Unabhängigkeit“) ist umgesetzt, Regressionstests `backend/tests/test_agent_isolation.py`.
   Die Live-Foundry-Agenten folgen erst mit dem Deploy Di (Neuprovisionierung). Noch nicht in diesem Teilstand:
   Abschnitt 3 (R2b) und die Quelle `SPHT_REJECTED` (M4).

## 16. Änderungen v1.4 (23.11. nachmittags, Teilstand M3a R2b)

1. §3.1 bis §3.4 sind im Backend umgesetzt (`backend/app/services/infogaps.py`). Regressionstests:
   `backend/tests/test_info_gaps.py`. Noch nicht in diesem Teilstand: §3.5, §3.6 und M4 (`sphtCheck`, Quelle
   `SPHT_REJECTED`). Sie kommen mit R3.
2. §3.1 `awareness`:
   - Ohne Korrektur gilt `determinedBy = "signal_intake"`, `determinedByName = null` und `determinedAt` = Eingang des
     ersten Signals.
   - `SIGNAL_RECEIPT` gilt, wenn das erste Signal kein `awarenessDate` mitbringt (JSON oder Upload-Formular).
     Trendfälle haben kein Einzelsignal und haben deshalb immer `SIGNAL_RECEIPT`. Für sie ist `receivedAt` die Anlage
     des Trendfalls.
   - Die Begründung einer Korrektur steht nur in `history[].justification`, nicht auf oberster Ebene von `awareness`.
     Jeder `history`-Eintrag beschreibt den Stand vor der jeweiligen Korrektur.
3. §3.2:
   - Neue Regel für `PATIENT_IDENTIFIER` (Tabelle in §3.2).
   - Neu ist die Ausnahme für Qualitätstests (Absatz unter der Tabelle in §3.2).
   - Feste Schlüssel, die ein Reviewer per `PATCH /fields` nachgetragen hat, erscheinen als `RECEIVED` mit `receivedAt`
     = Korrekturzeitpunkt.
   - `AI_n` behält seine Nummer, sobald es angefordert oder geliefert wurde. Ein KI-Re-Run nummeriert nur neue Texte
     fortlaufend.
   - `requestedItems` und `fulfillsItems` akzeptieren die neun festen Schlüssel und alle bekannten `AI_n`.
     Groß- und Kleinschreibung spielen keine Rolle, Duplikate werden entfernt. `fulfillsItems` ist kommagetrennt.
   - Unbekannte Schlüssel führen zu 422 `VALIDATION_ERROR` mit den Extras `field` (`requestedItems` bzw.
     `fulfillsItems`) und `unknownKeys`.
   - Jedes Folgedokument (`POST /documents`, mit oder ohne `fulfillsItems`) setzt einen Fall in `INFO_REQUESTED` zurück
     auf `MEDICAL_REVIEW`. Die Fristen bleiben unverändert.
4. Trendfälle (`caseType = TREND`):

   | Feld | Wert |
   |---|---|
   | `missingInformationItems` | `[]` |
   | `informationRequests` | `[]` |
   | `informationStatus` | `COMPLETE` |
   | `sourceAssessment` | `null` |
   | `awarenessClarification.status` | `NOT_REQUIRED` |

5. §3.3:
   - Neu sind der Regel-Grundwert je Quelle und die präzisierte Definition von `VAGUE` (§3.3).
   - Bei `CONFIRMED` (eigener Qualitätstest) stehen die Sätze des Meldetexts in `documentedFacts`, sonst in `claims`.
   - `origin` ist derzeit immer `RULE`: Weder der Mock noch die Foundry-Agenten liefern bisher eine Verlässlichkeit.
     Das Backend wertet `source_reliability` bzw. `source_assessment` der medizinischen Bewertung schon aus. Liefert die
     KI einen Wert, gilt die skeptischere Einstufung, und `origin` ist `AI` (KI skeptischer), `RULE+AI` (gleich) oder
     `RULE` (Regel skeptischer).
6. §3.4:
   - `required` wird `false`, sobald eine `REPORTABLE`-Entscheidung vorliegt.
   - `status` ist `RESOLVED`, sobald mindestens eine Entscheidung vorliegt, sonst `PENDING` (wenn `required`) bzw.
     `NOT_REQUIRED`.
   - `canResolveAwarenessClarification` gilt für RAReviewer und PRRC in den Status `AI_FAILED`, `MEDICAL_REVIEW`,
     `INFO_REQUESTED`, `DEFERRED` und `RA_REVIEW`, wenn die Klärung Pflicht ist oder schon entschieden wurde. Eine
     Entscheidung kann jederzeit neu getroffen werden.
   - `CaseSummary.awarenessClarificationPending` ist nur in diesen Status `true`.
   - Fehlercodes des Endpoints: 403 `ROLE_REQUIRED`, 409 `INVALID_STATUS_FOR_CLARIFICATION` und 422
     `JUSTIFICATION_REQUIRED`. Ein unbekanntes `outcome` scheitert schon an der Schema-Validierung: 422 mit dem
     FastAPI-Standardbody (`detail` als Liste, ohne `code`), wie bei allen Schemafehlern der API.
   - Ledger: Die Entscheidung erscheint in `reviewDecisions[]` als `type = AWARENESS_CLARIFICATION` mit
     `action` = Ergebnis. Das Ereignis `AWARENESS_CLARIFICATION_DECIDED` enthält `outcome`, `previous_outcome`,
     `required`, `reasons` und `deadlines_changed = false`.
   - Die Sperren bei `NOT_REPORTABLE` greifen nach der Vier-Augen-Prüfung. `AWARENESS_CLARIFICATION_REQUIRED` hat das
     Extra `reasons` (`Message[]`). `AWARENESS_IN_DOUBT_REPORT_REQUIRED` hat das Extra `hint`
     (`AWARENESS_IN_DOUBT_HINT`).
7. `reviewDecisions[]` bekommt diese Felder:
   - `reasonCode`: Korrekturgrund der Kategorie, sonst der erste Korrekturgrund;
   - `reasonCodes`: Map Feld → Korrekturgrund;
   - `requestedItems` und `recipient` (bei `REQUEST_INFO`);
   - `changes[].reasonCode`.

   RA-Zeilen liefern `reasonCode = null` und `reasonCodes = {}`. Wandelt der Server `ACCEPT` mit `ADOPT_VERIFIER` in
   `ACCEPT_WITH_CHANGES` um, liefert er jetzt `reasonCode = CATEGORY_WRONG`. Vorher war das Feld leer (Befund Frontend
   zu R2a).
8. Beispiele aus den Mustersignalen:

   | Signal | `missingInformationItems` (alle `OPEN`) | `sourceAssessment.reliability` | Kenntnis-Klärung |
   |---|---|---|---|
   | S14 | `PATIENT_IDENTIFIER`, `LOT_NUMBER`, `EVENT_DATE`, `IMPLANT_DATE`, `PATIENT_OUTCOME`, `AI_1` | `CREDIBLE` | `NOT_REQUIRED` |
   | S04a | `EVENT_DATE` | `CONFIRMED` | `NOT_REQUIRED` |
   | S07 | – | `UNVERIFIED` | `NOT_REQUIRED` |
   | S08 | – | `VAGUE` | `PENDING`, Grund `AWARENESS_CLARIFICATION_VAGUE_SOURCE` |

## 17. Änderungen v1.5 (23.11. nachmittags, Teilstand R3)

1. §3.5, §3.6 und §4 sind im Backend umgesetzt (`backend/app/services/submissions.py`, `backend/app/services/spht.py`).
   Regressionstests: `backend/tests/test_follow_up.py` und `backend/tests/test_spht_check.py`, dazu Fälle in
   `test_deadline_guard.py` und `test_models_consensus.py`. Noch nicht in diesem Teilstand: §5 (M2), §6 (M5) und §7
   (M6). Sie kommen mit R4 (Di 24.11. mittags).
2. §3.5:
   - `completeness` ist für alle Nicht-MIR-Berichte `null`.
   - Das Extra `missingFields` von `REPORT_INCOMPLETE_ACK_REQUIRED` hat dieselbe Form wie `completeness.missingFields`.
   - Eine Begründung nur aus Leerzeichen gilt als fehlend (422 `JUSTIFICATION_REQUIRED`).
   - `REPORT_INCOMPLETE_HINT` (`count` = Anzahl `missingFields`) und `REPORT_FINAL_INCOMPLETE_WARNING` liefert der
     Server nicht als Message. Die UI bildet beide aus `completeness` und `reportType`.
   - Die Freigabe erscheint wie bisher in `reviewDecisions[]` als `type = REPORT_APPROVAL`, `action = APPROVE` mit
     `reportId`. `changes` bleibt leer, die Bestätigung steht in `reports[].incompleteAcknowledged`. Ohne Kommentar ist
     `justification` die Begründung der Bestätigung.
   - Ledger: Ereignis `REPORT_INCOMPLETE_ACKNOWLEDGED` (`report_type`, `missing_fields` als Schlüsselliste). Die
     `ReviewDecision` speichert `incompleteAcknowledged = {justification, missingFields}`.
3. §3.6:
   - `reviewDecisions[]` bekommt die Zeile `type = REPORT_FOLLOW_UP`, `action = CREATE_FOLLOW_UP`. `reportId` ist der neue
     Entwurf, `justification` ist `reason`, `changes` bleibt leer.
   - Ledger: Ereignis `FOLLOW_UP_REPORT_DRAFTED` mit `report_id`, `parent_report_id`, `initial_report_id`, `report_type`,
     `sequence` und `previous_reference`. Die `ReviewDecision` speichert `{reportType, parentReportId, sequence}`.
   - `previousReference` stammt bevorzugt aus der bestätigten (ACK) Übermittlung der Erstmeldung. Das Feld ist im
     Editor schreibgeschützt (wie `reportVersion`).
   - 409 `FOLLOW_UP_ALREADY_OPEN` hat wie `FOLLOW_UP_NOT_ALLOWED` das Extra `reasonCode`.
   - Das ACK eines verknüpften Folgeberichts setzt die offene `FOLLOW_UP`-Frist seiner Kette auf `MET`. Sind danach alle
     Berichte des Falls bestätigt, geht der Fall auf `ACKNOWLEDGED`. Jede Kette, deren neuester Bericht eine bestätigte
     `MIR_INITIAL` oder verknüpfte `MIR_FOLLOWUP` ist, bekommt eine `FOLLOW_UP`-Frist, sofern sie keine offene hat.
     Schuldet keine Kette mehr eine Folgemeldung, geht der Fall auf `CLOSED`. Eine unverknüpfte `MIR_FOLLOWUP` aus dem
     RA Review (Kompatibilität) schuldet keine Folgemeldung.
   - Datenbank: neue nullable Spalten in `pms.regulatory_report` (`parent_report_id`, `initial_report_id`,
     `chain_sequence`, `follow_up_reason`, `incomplete_ack`). Die Startup-Migration des Backends legt sie beim Deploy an.
4. §4, Kriterien (VORLÄUFIG E4):
   - Regelkriterien führen zu `CONFIRMED_BY_RULE`. Nur dieser Weg setzt die Kategorie SPHT. Dazu zählen positive
     SPHT-Indikatoren des Regelwerks, ein Cluster gleicher Charge ab `min_cluster_same_lot` (Regelwerk
     `seriousness.spht_triggers`) und gelernte Regeln (zählen als `RULES`).
   - Ein reiner Agentenvorschlag führt zu `REVIEW_REQUIRED`. Er ist eine eigene Fristbasis mit 2-Tage-Schutzfrist:
     - `MEDICAL_AGENT`: positive SPHT-Indikatoren der medizinischen Bewertung, nur auf einer Fristgrundlage nach §1.1
       Nr. 3 (Präzisierung v1.2); ohne Grundlage zählt der Hinweis nicht;
     - `RISK_AGENT`: Ratensignal (p < 0,05, Rate über Baseline), nur in den Kategorien `SPHT`,
       `DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION` und `OTHER_SERIOUS_INCIDENT`;
     - SPHT-Kategorie eines Agenten aus der Konsens-Auflösung;
     - `VERIFIER` ist reserviert. Der Pilot-Verifier leitet nie SPHT ab.
   - `proposedBy` ist geordnet: `RULES`, `MEDICAL_AGENT`, `RISK_AGENT`, `VERIFIER`. In `DEADLINE_PROTECTION_SPHT_PROPOSED`
     und `SPHT_CRITERION_OPEN_AGENT_ONLY` ist der Parameter `proposedBy` eine kommagetrennte Liste dieser Codes ohne
     `RULES`, etwa `MEDICAL_AGENT,RISK_AGENT`. Die UI trennt am Komma und übersetzt die Codes.
   - `statisticsBasis` ist bei `NOT_PROPOSED` `null`. `sameLotClusterSize` und `clusterWindowDays` sind ohne Clusterangabe
     `null`.
   - `decisionRequired` (= `CaseSummary.sphtReviewRequired`) gilt bei `REVIEW_REQUIRED` ohne Entscheidung in den Status
     `AI_ASSESSED`, `AI_FAILED`, `MEDICAL_REVIEW`, `DEFERRED` und `INFO_REQUESTED`.
   - Vor M4 bewertete Fälle haben keinen gespeicherten Check. KI-Kategorie SPHT ergibt `CONFIRMED_BY_RULE` mit
     `proposedBy = [RULES]`, sonst `NOT_PROPOSED`.
5. §4, Prüfung von `sphtDecision`:
   - `sphtDecision` verlangt eine nicht leere `justification` (422 `JUSTIFICATION_REQUIRED`).
   - Bei `DEFER`, `REQUEST_INFO` und `REACTIVATE` wird `sphtDecision` ignoriert.
   - Bei `REVIEW_REQUIRED` braucht auch `changes.spht = true` eine `sphtDecision` (sonst `SPHT_DECISION_REQUIRED`).
   - `SPHT_DECISION_REQUIRED` wird vor `DISSENT_RESOLUTION_REQUIRED` geprüft.
   - 422 `VALIDATION_ERROR` bei Widersprüchen: `REJECT` mit `changes.spht = true`, Kategorie SPHT oder `deadlineDays = 2`;
     `CONFIRM` mit `changes.spht = false`, `changes.serious = false`, einer anderen Kategorie oder anderen
     `deadlineDays`.
6. §4, Wirkung:
   - `CONFIRM` zählt als eigene Kategorieänderung: `reviewDecisions[].action = ACCEPT_WITH_CHANGES`, `reasonCode` ohne
     Angabe `NEW_INFORMATION`. Bei einem Verifier-Dissens passt nur `OWN_ASSESSMENT`. `KEEP_PRIMARY` oder
     `ADOPT_VERIFIER` zusammen mit `CONFIRM` ergibt 422 `DISSENT_RESOLUTION_CONFLICT`.
   - `REJECT` mit `ADOPT_VERIFIER`: Die übernommene Verifier-Kategorie gilt als eigene Kategorie (Ziel 1 der Lockerung).
     Bei einer Kategorie ohne Meldefrist ist `pendingRelaxation = {source: SPHT_REJECTED, after: []}`. `reasonCode` ist
     ohne Angabe wie bei jeder Übernahme des Verifiers `CATEGORY_WRONG`. `REJECT` mit `ADOPT_VERIFIER` auf eine
     SPHT-Kategorie ergibt `DISSENT_RESOLUTION_CONFLICT`.
   - Die Quelle `SPHT_REJECTED` gilt für jedes `REJECT`, auch das implizite. Wer eine regelbestätigte SPHT mit
     `changes.spht = false` abwählt, lehnt ab. Ziel ist dann die strengste schwerwiegende Nicht-SPHT-Kategorie (z. B.
     `DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION`, 10 Tage). `serious` bleibt `true`.
   - Manuelle SPHT bei `NOT_PROPOSED` (`changes.spht = true` oder Kategorie SPHT): `status = CONFIRMED_BY_REVIEWER`,
     `decision = CONFIRM`, `proposed` bleibt `false`.
   - RA `REPORTABLE` nach `REJECT` nutzt das Lockerungsziel aus §4, einschließlich des E8-Ziels (10 Tage,
     `DEADLINE_RELAXATION_SPHT_REJECT_FALLBACK`). `confirmDeadlineChange` gilt wie in §1.2. Weicht `REPORTABLE` von der
     KI-Tendenz ab, ist wie bisher ein `reasonCode` Pflicht.
   - Nach `REJECT` läuft die 2-Tage-Frist bis zur RA-Entscheidung weiter (§1.2). E8 bleibt VORLÄUFIG.
7. Ausgaben:
   - `reviewDecisions[].sphtDecision` ist die wirksame Entscheidung, ausdrücklich oder implizit.
   - Ledger-Ereignis `SPHT_DECISION` mit `decision`, `status`, `explicit`, `proposed_by`, `category_before`,
     `category_after`, `deadline_key` und `review_decision_id`.
8. Label-Map: neues Feld `reportField.previousReference` (de „EUDAMED-Referenz der Erstmeldung“, en „EUDAMED reference
   of the initial report“, nach `reportVersion`). `frontend/src/i18n/locales/{de,en}/labels.json` muss es übernehmen.
   Das prüft `backend/tests/test_report_labels.py::test_frontend_label_resources_in_sync`.

## 18. Änderungen v1.6 (23.11. abends, Teilstand R4)

1. §5, §6 und §7 sind im Backend umgesetzt. Es gibt keine Datenbankänderung: `alreadyReported` und die
   Schwellwertfilterung werden beim Lesen berechnet.
   - M2: `backend/app/services/already_reported.py`, Tests in `backend/tests/test_already_reported.py`.
   - M5: `backend/app/services/correlation_links.py`, Tests in `test_correlation_threshold.py`, `test_agent_isolation.py`
     und `test_eval_fixes.py`.
   - M6: Mustersignale `samples/precedent_candidates/` (PC1–PC4), Einspielen mit `python samples/inject.py --candidates`.
     Tests in `test_learning.py` und `test_samples.py`. Ablauf, Lernziele und A/B-Messung stehen in
     `docs/Lernkreislauf_Praezedenzfaelle.md` Abschnitt 10.
2. §5, `alreadyReported`:
   - Der Abgleich ist nur ein Hinweis. Er ändert weder Kategorie noch Frist oder Status und übermittelt nichts.
   - Abgeglichen wird nur mit den eigenen übermittelten MIR des Herstellers (Berichtsstatus `SUBMITTED` oder
     `ACKNOWLEDGED`). EUDAMED-Vigilanzdaten sind nicht öffentlich und werden nicht abgefragt.
   - `null` bei Trendfällen. Ohne aktiven `DUPLICATE_OF`-Link ist der Wert auch `null`, wenn der Fall keine Literatur ist
     oder kein Einzelvorkommnis beschreibt. Kein Einzelvorkommnis heißt: Kategorie `NO_INDIVIDUAL_INCIDENT` oder
     `individual_incident = false` aus der medizinischen Bewertung, solange kein Mensch die Kategorie geändert hat.
   - `CONFIRMED_DUPLICATE`: aktiver `DUPLICATE_OF`-Link (Ziel `CASE`) zu einem Fall mit übermitteltem MIR.
     - `matchedReportId` ist dessen zuletzt übermittelter MIR.
     - `eudamedReference` ist die EUDAMED-Referenz der Erstmeldung seiner Kette. Sie ist `null`, solange keine
       Übermittlung eine Referenz trägt. Dann ist auch `messageParams.eudamedReference` von
       `ALREADY_REPORTED_DUPLICATE_LINK` `null`.
   - `followUpCheckRequired = true`, wenn dieser Fall nicht abgeschlossen ist und die letzte Übermittlung des gemeldeten
     Falls vor dem Link liegt. `basis` enthält dann zusätzlich `ALREADY_REPORTED_FOLLOW_UP_CHECK`. Die Folgemeldung
     selbst entsteht am gemeldeten Fall (§3.6).
   - `POSSIBLE_MATCH`: `SIMILAR_CASE`-Korrelation mit `similarity` ab dem Schwellwert (§6) zu einem Fall mit
     übermitteltem MIR.
     - Höchstens drei Kandidaten, je einer mit `ALREADY_REPORTED_POSSIBLE_MATCH`. Die `matched*`-Felder zeigen den
       ähnlichsten.
     - Bestätigen: `POST /api/cases/{id}/links` mit `linkType = DUPLICATE_OF` und `targetType = CASE`.
     - Verwerfen: `linkType = RELATED` zwischen den Fällen (eine Richtung genügt) oder zu einem Signal des
       Kandidatenfalls (`targetType = SIGNAL`). Verworfene Fälle sind kein Kandidat mehr.
     - Links ohne Score (`similarity = null`) und als Evaluationsdaten markierte Links sind nie Kandidat.
   - `NO_MATCH`: kein Kandidat, keine Publikationsangabe, Produkt identifiziert.
   - `UNKNOWN`: Publikationsangabe ohne Treffer, Produkt nicht identifiziert oder bestätigte Dublette eines Falls ohne
     übermittelten MIR. Im letzten Fall sind `matchedCaseId` und `matchedCaseNumber` gesetzt, `matchedReportId` und
     `eudamedReference` sind `null`. Über die Meldung wird am verknüpften Fall entschieden.
   - `basis` enthält bei `NO_MATCH` und `UNKNOWN` den Code `ALREADY_REPORTED_NO_MATCH`. Ausnahme (Nachtrag 23.11.
     abends): Bei der bestätigten Dublette eines Falls ohne übermittelten MIR enthält `basis` stattdessen
     `ALREADY_REPORTED_DUPLICATE_LINK` mit `caseNumber` des verknüpften Falls und `eudamedReference = null`. Bei mehreren
     solchen Links gilt der älteste.
   - `publicationClaim` (nur Literatur):
     - Der erste Satz, der angibt, dass genau dieses Ereignis an Hersteller, Behörde oder EUDAMED gemeldet wurde.
       Höchstens 300 Zeichen, längere Sätze werden mit „…“ gekürzt.
     - Verneinte, einschränkende oder modale Aussagen („should be reported“, „unklar, ob …“) und Aussagen über andere
       Ereignisse („similar cases were reported“) zählen nicht.
     - Eine Angabe ergibt zusätzlich `ALREADY_REPORTED_PUBLICATION_CLAIM_UNVERIFIED`, auch neben `POSSIBLE_MATCH`, aber
       nie bei `CONFIRMED_DUPLICATE`.
   - Literatur-Einzelfall: Eine Publikation über einen einzelnen Patienten (Fallbericht) ist ein Einzelvorkommnis.
     `NO_INDIVIDUAL_INCIDENT` gilt nur für aggregierte Literatur, Behördenhinweise und interne Tests ohne Patient. Die
     Regel steht im Mock-Agenten, im Regelwerk (`backend/app/rules/packs/EU.yaml`) und in den Prompts
     `medical_assessment` 1.5.0 und `medical_verifier` 1.3.0.
3. §6, Schwellwert (E5, am 23.11. entschieden):
   - Backend-Umgebungsvariable `CORRELATION_SIMILARITY_THRESHOLD`, Standard 0.80. `correlations.similarityThreshold`
     liefert den wirksamen Wert.
   - Verglichen wird auf drei Nachkommastellen, wie die Ähnlichkeitssuche bewertet. Ein Link genau auf dem Schwellwert
     bleibt sichtbar.
   - Gefiltert wird beim Lesen. Die gespeicherte Agentenausgabe bleibt unverändert, ein geänderter Schwellwert gilt ohne
     Neulauf für alle Fälle.
   - `weakLinksFiltered` zählt verschiedene schwache Signale. Ein schwaches Signal, das als `SAME_LOT` erscheint, zählt
     nicht.
   - `SIMILAR_CASE`-Links ohne Score (`similarity = null`) bleiben sichtbar.
   - `similarIncidentsCount` der MIR zählt nur starke Links ohne Evaluationsdaten. Der Wert entsteht beim Erstellen des
     Entwurfs (Erst- und Folgemeldung); bestehende Berichte behalten ihren Wert.
   - Medizinische Agenten: `find_similar_signals` liefert weder `is_serious` noch `imdrf_code` anderer Fälle und keine
     Signale von Quellfällen eines Präzedenzfalls (`CANDIDATE` oder `APPROVED`).
   - Foundry `pms-medical-assessment` 1.5.0 hat keinen gehosteten Index `historical-signals` und keine
     Foundry-IQ-Wissensbasis per MCP mehr (die Wissensbasen `kb-pms-*` umfassen `ks-historical-signals`). Gehostet
     ist wie beim Verifier nur `product-knowledge` (ein Index pro Agent). `regulatory-corpus` ist nur über
     `search_knowledge_base` bei `FOUNDRY_IQ_TOOLS_ENABLED` erreichbar; das ersetzt dann die Index-Tools.
   - `foundry/scripts/create_or_update_agents.py` bricht bei einer Verletzung der Isolation ab (`isolation_violations`):
     Funktionstools außerhalb der Allowlist; bei blinden Agenten jedes gehostete Tool außer den normativen Indizes; bei
     medizinischen Agenten `foundry_iq_knowledge_base` und der historische Index.
   - Live wirksam erst nach der Neuprovisionierung der Agenten beim Deploy am Dienstag.
4. §7, Präzedenzfall-Kandidaten:
   - Keine neuen Endpoints oder Felder. Die Kandidaten sind Mustersignale ohne Gold und laufen als normale Fälle durch
     die Pipeline. Ein Präzedenzfall übernimmt die finale menschliche Entscheidung seines Falls, deshalb erscheinen die
     Kandidaten nicht automatisch als `CANDIDATE`.
   - Vorschlagen nach Abschluss des Falls: `POST /api/learning/cases/{caseId}/precedent` (Rollen QA, MedicalReviewer,
     RAReviewer) ergibt Status `CANDIDATE`.
   - Freigeben: `POST /api/learning/precedents/{precedentId}/decision` mit `action = APPROVE`, nur QA und nicht die
     vorschlagende Person (Vier-Augen).
   - Neu: Ist der Quellfall als Evaluationsdaten markiert, liefern Vorschlag und Freigabe 409 `CONFLICT`:
     - `detailDe` „Evaluationsdaten (Held-out-/Eval-Lauf) können kein Präzedenzfall werden.“
     - `detailEn` „Evaluation data (held-out/eval run) cannot become a precedent.“
     - `message` und `lang` folgen `Accept-Language`.
     - Die Freigabe prüft die Markierung erneut.
   - Wird der Quellfall eines freigegebenen Präzedenzfalls nachträglich markiert, fällt der Präzedenzfall sofort aus
     dem Retrieval. Wird die Markierung aufgehoben, ist er wieder dabei.
   - E7 ist am 23.11. entschieden: Die vier Kandidaten gibt nur QA im bestehenden Pfad frei (Vorschlag nach
     Fallabschluss, Vier-Augen). PC4 erst nach der Expertenentscheidung zur Therapieverlust-Schwelle freigeben
     (Eval2 P2 Nr. 5, weiter offen).
5. Klarstellungen aus dem Frontend-Test von R3:
   1. RA-Entscheidung gegen die KI-Tendenz. Das Verhalten besteht seit dem Lernkreislauf und ist jetzt Vertrag:
      - `reasonCode` ist Pflicht, wenn `decision` von `reportability.proposal.reportable` abweicht (`null` gilt als nicht
        meldepflichtig). Ebenso, wenn `REPORTABLE` einen anderen `reportType` als `reportability.proposal.reportType`
        angibt.
      - Codes kommen aus dem Korrekturgrund-Katalog (`GET /api/learning/reasons`). Für Meldepflicht und Berichtstyp passt
        in der Regel `REPORTABILITY_WRONG`.
      - Fehlt der Code: 422 `VALIDATION_ERROR` „Korrekturgrund erforderlich für: Meldepflicht (Pflichtangabe aus dem
        Korrekturgrund-Katalog).“ Bei abweichendem Berichtstyp steht dort „Berichtstyp“.
      - Ein unbekannter Code ergibt 422 „Unbekannter Korrekturgrund …“.
      - `OTHER` verlangt zusätzlich `reasonText`, sonst 422 „Für den Korrekturgrund 'Sonstiges' ist ein Freitext
        erforderlich.“
   2. `missingFields[].sectionTitle` folgt der Sprache der Anfrage (`Accept-Language` oder `?lang=`). Ohne Angabe ist
      die Sprache Englisch.
   3. ACK vom Gateway:
      - Der Callback braucht `BACKEND_URL` am Gateway. Gesetzt ist sie in `docker-compose.yml` und auf Azure
        (`infra/main.bicep`).
      - Ohne Callback holt das Backend den Status selbst ab. Lokal (`APP_ENV=local`, auch ohne docker-compose) läuft das
        alle 60 s im Scheduler (`DEADLINE_SCHEDULER_ENABLED`, `DEADLINE_SCHEDULER_INTERVAL`). Das Backend erreicht das
                Gateway dabei über `EUDAMED_GATEWAY_URL`, Standard `http://localhost:8100`.
      - Auf Azure ist der Scheduler aus, dort kommt das ACK per Callback.
      - Manuell geht es mit `POST /api/integration/eudamed/poll` (Rollen RAReviewer, PRRC, Admin). Antwort:
        `{updated: number}`.
6. Versionen: Prompt und Agent `medical_assessment` 1.5.0, `medical_verifier` 1.3.0. Keine Datenbankänderung, keine
   Migration.
