/**
 * Mock: ausführliche medizinisch-technische Begründung des Medical Assessment Agent (Markdown, abschnittsweise mit Zitaten).
 * Inhalte sind fiktiv und dienen nur der Demonstration.
 */
import type { Causality, Citation, DeviceRecord, HarmSeverity, ImdrfCode, RationaleSection, SignalCreate } from '../api/types';
import { sectionsToMarkdown } from '../review';
import type { Features } from './mockAgents';

type Scenario =
  | 'social'
  | 'authority'
  | 'literature'
  | 'qsTest'
  | 'death'
  | 'battery'
  | 'fracture'
  | 'thrombosis'
  | 'dissection'
  | 'migration'
  | 'minor'
  | 'unclassified';

export function scenarioOf(f: Features): Scenario {
  if (f.social) return 'social';
  if (f.authority) return 'authority';
  if (f.literature) return 'literature';
  if (f.qsTest) return 'qsTest';
  if (f.death) return 'death';
  if (f.battery) return 'battery';
  if (f.fracture) return 'fracture';
  if (f.thrombosis) return 'thrombosis';
  if (f.dissection) return 'dissection';
  if (f.migration) return 'migration';
  if (f.loosening || f.pain || f.patient) return 'minor';
  return 'unclassified';
}

interface Criteria {
  temporal: string;
  plausibility: string;
  alternatives: string;
  knownRisk: string;
  evidence: string;
}

interface ScenarioText {
  clinical: string;
  technical: string;
  criteria: Criteria;
  recommendation: string;
  clinicalCites?: Citation[];
  technicalCites?: Citation[];
}

const MDR_SERIOUS: Citation = { source: 'EU MDR 2017/745', reference: 'Art. 2 Nr. 58, 64, 65 – Begriffsbestimmungen Vorkommnis / schwerwiegendes Vorkommnis / SPHT' };
const MDR_87: Citation = { source: 'EU MDR 2017/745', reference: 'Art. 87 Abs. 3–5 – Meldefristen 2/10/15 Tage' };
const MDCG: Citation = { source: 'MDCG 2023-3 rev.2', reference: 'Q7–Q12 – Kausalitätskategorien und Kriterien' };
// Die deutschen Bezeichnungen der IMDRF-Anhänge (hier und in den Szenariotexten) sind eigene, inoffizielle
// Übersetzungen; maßgeblich ist der englische IMDRF-Begriff aus Release 2026.
const IMDRF_AET: Citation = { source: 'IMDRF AET', reference: 'Annex A (Produktproblem), E (klinisch), F (Gesundheitsfolge)' };
const MDCG_88: Citation = { source: 'EU MDR 2017/745', reference: 'Art. 88 – Trendmeldung' };

const SCENARIOS: Record<Scenario, ScenarioText> = {
  thrombosis: {
    clinical:
      'Die geschilderte **Klappenthrombose** mit Gradientenanstieg und Dyspnoe (NYHA III) entspricht dem Bild einer klinisch manifesten *Leaflet Thrombosis* nach TAVI. ' +
      'Pathophysiologisch begünstigen Neosinus-Stase, eine unvollständige Endothelialisierung des Perikardgewebes und eine unzureichende Antikoagulation die Thrombusbildung. ' +
      'Die **Re-Operation** stellt einen chirurgischen Eingriff zur Vermeidung eines lebensbedrohlichen Zustands dar.\n\n' +
      '| Kriterium (Art. 2 Nr. 58 MDR) | Bewertung |\n|---|---|\n| Lebensbedrohlicher Zustand | möglich (Klappenobstruktion) |\n| Stationäre Behandlung / Eingriff | **ja** – Re-Operation |\n| Bleibende Beeinträchtigung | nicht auszuschließen |\n\n' +
      'Ergebnis: **schwerwiegende Verschlechterung des Gesundheitszustands** → schwerwiegendes Vorkommnis.',
    technical:
      'Kein Hinweis auf Herstellungsfehler; die Thrombogenität ist ein in der Risikomanagementakte erfasstes Restrisiko (RMF-AV H-12, Auftretenswahrscheinlichkeit „gelegentlich“, 0,5–1,2 %). ' +
      'Relevant ist daher, ob die **beobachtete Häufigkeit** die in der Risikobewertung angenommene Rate überschreitet (siehe Statistik-Agent). Explantanalyse (Thrombusorganisation, Leaflet-Integrität) steht aus.',
    criteria: {
      temporal: '6 Monate post-implantationem – typisches Zeitfenster für Leaflet Thrombosis.',
      plausibility: 'Hoch – bekannter Mechanismus bei biologischen Transkatheterklappen.',
      alternatives: 'Unzureichende Antikoagulation, Vorhofflimmern, Hyperkoagulabilität – nicht ausgeschlossen.',
      knownRisk: 'Ja – IFU Abschnitt 7 und RMF-AV H-12.',
      evidence: 'Klinische Bildgebung (TEE/CT) laut Bericht; kein Explantbefund.',
    },
    recommendation:
      'Als **schwerwiegendes Vorkommnis** mit 15-Tage-Frist vorschlagen. Parallel Häufigkeit gegen RMF-Baseline prüfen (Art. 88 Trendmeldung, falls signifikant). Explant anfordern.',
    clinicalCites: [
      { source: 'Literatur (fiktiv)', reference: 'Leaflet thrombosis after TAVR – meta-analysis 2025', excerpt: 'klinische Inzidenz 0,5–1,2 %' },
    ],
    technicalCites: [{ source: 'Risikomanagementakte', reference: 'RMF-AV H-12 Klappenthrombose' }],
  },
  death: {
    clinical:
      'Akute/subakute **Stent-Thrombose (ARC-Definition „definitiv“, Tag 9)** mit Myokardinfarkt und **Tod** des Patienten. ' +
      'Stent-Thrombosen in den ersten 30 Tagen sind typischerweise multifaktoriell: Stent-Unterexpansion/Malapposition, Randdissektion, DAPT-Unterbrechung, Clopidogrel-Low-Response, prothrombotisches Polymer.\n\n' +
      'Der Tod ist nach Art. 2 Nr. 65 MDR ein **schwerwiegendes Vorkommnis**, sofern ein Zusammenhang mit dem Produkt nicht ausgeschlossen werden kann. Gemäß Art. 87 Abs. 4 gilt die **10-Tage-Frist** (Tod oder unerwartete schwerwiegende Verschlechterung).',
    technical:
      'Mögliche produktseitige Faktoren: Polymerablösung, Strut-Fraktur, Beschichtungsdefekt. Eine Behörden-Notice zu einem Wettbewerber-DES betrifft ein **anderes Polymer** (keine direkte Übertragbarkeit). ' +
      'Lot-Historie: keine Auffälligkeiten in der Endprüfung; Rückstellmuster stehen für eine Prüfung zur Verfügung.',
    criteria: {
      temporal: '9 Tage nach Implantation – plausibel für subakute Stent-Thrombose.',
      plausibility: 'Hoch – bekannter Schadensmechanismus bei Koronarstents.',
      alternatives: 'DAPT-Non-Compliance (laut Angaben nicht gegeben), prozedurale Faktoren, Patientenrisiko (Diabetes) – nicht ausgeschlossen.',
      knownRisk: 'Ja – IFU nennt Stent-Thrombose (< 1 %).',
      evidence: 'Klinischer Befund; Autopsie/Angiographie fehlen.',
    },
    recommendation:
      'Als **Tod – schwerwiegendes Vorkommnis (10 Tage)** vorschlagen. Autopsiebefund, Angiographie und DAPT-Nachweis nachfordern; Rückstellmuster des Lots prüfen. Duplikatprüfung (Klinik + Behörde) beachten.',
    clinicalCites: [{ source: 'ARC-2 Konsens', reference: 'Definition Stent-Thrombose (definitiv/wahrscheinlich/möglich)' }],
    technicalCites: [{ source: 'BfArM (fiktiv)', reference: 'FSN-BfArM-2026-118 Wettbewerber-DES' }],
  },
  battery: {
    clinical:
      'Vorzeitige **Batterieerschöpfung (ERI)** eines ICD führt zum Verlust der Schockfunktion bei Patienten mit hohem Risiko für plötzlichen Herztod. ' +
      'Der ungeplante **Aggregatwechsel** ist ein Eingriff zur Vermeidung eines lebensbedrohlichen Zustands. Bei Häufung im gleichen Lot besteht ein Risiko für eine Vielzahl von Patienten.',
    technical:
      'Wahrscheinlichster Mechanismus: erhöhter Ruhestrom durch Kondensator-/Hybridschaltungsdefekt oder Lithium-Cluster-Bildung. ' +
      'Die Häufung von Ereignissen im gleichen Lot innerhalb kurzer Zeit spricht für eine **systematische Ursache** statt eines Zufallsbefunds. ' +
      'Prüfung, ob ein **SPHT** (Art. 2 Nr. 65 MDR – schwerwiegende Gefahr für die öffentliche Gesundheit) vorliegt: Mehrere Patienten potenziell betroffen, Ausfall lebenserhaltender Funktion → **ja**, 2-Tage-Frist (Art. 87 Abs. 3).',
    criteria: {
      temporal: 'Erschöpfung deutlich vor erwarteter Lebensdauer (Spezifikation ≥ 8 Jahre).',
      plausibility: 'Sehr hoch – direkter technischer Mangel.',
      alternatives: 'Ungewöhnlich hohe Therapieabgabe (Schockzahl) – laut Auslesedaten zu prüfen.',
      knownRisk: 'Teilweise – vorzeitige Erschöpfung als Restrisiko, aber nicht in dieser Häufigkeit.',
      evidence: 'Klinischer Befund und Abfragedaten; Rücksendung des Aggregats steht aus.',
    },
    recommendation:
      '**SPHT (2 Tage)** vorschlagen; FSCA (Sicherheitsanweisung, verstärkte Nachsorge/Fernabfrage) prüfen. Rückläufer-Analyse priorisieren, betroffene Lots eingrenzen.',
    technicalCites: [{ source: 'Produktspezifikation (fiktiv)', reference: 'Dunvoral ICD – Lebensdauer ≥ 8 Jahre' }],
  },
  fracture: {
    clinical:
      'Atraumatischer **Schaftbruch** einer Hüftendoprothese mit Belastungsunfähigkeit und **Revisionsoperation**. ' +
      'Die Revision stellt einen chirurgischen Eingriff dar → schwerwiegende Verschlechterung des Gesundheitszustands (Art. 2 Nr. 58 MDR).',
    technical:
      'Ein unabhängiger **QS-Laborbefund** (Ermüdungsprüfung ISO 7206-4) zeigt für dasselbe Lot einen Bruch unterhalb der Lastzyklen-Spezifikation. ' +
      'Damit ist ein **Produktfehler** naheliegend (Werkstoffgefüge/Wärmebehandlung). Feldkorrelation mit weiteren Implantaten des Lots erforderlich.',
    criteria: {
      temporal: 'Bruch innerhalb der erwarteten Standzeit.',
      plausibility: 'Hoch – Laborbefund stützt Ermüdungsversagen.',
      alternatives: 'Trauma, Übergewicht, Malposition – laut Bericht kein Trauma.',
      knownRisk: 'Bruch als seltenes Restrisiko; Häufung im Lot nicht erwartet.',
      evidence: 'Laborbefund gleiches Lot; Explantanalyse ausstehend.',
    },
    recommendation:
      'Als **schwerwiegendes Vorkommnis (15 Tage)** vorschlagen; **FSCA** für das Lot prüfen (Rückruf/Sperre). Explant und Röntgenbilder anfordern.',
    technicalCites: [{ source: 'ISO 7206-4', reference: 'Dauerschwingprüfung von Hüftschäften' }],
  },
  qsTest: {
    clinical: 'Kein Patientenschaden berichtet. Bewertet wird das **potenzielle Schadenspotenzial**: Ein Ermüdungsbruch im Feld würde zu Revision führen.',
    technical:
      'Der Labortest weist ein Versagen unterhalb der Spezifikation nach – ein **nachgewiesener Produktfehler** mit möglicher systematischer Ursache (Lot). ' +
      'Nach MDCG 2023-3 ist ein Fehler ohne Patientenschaden meldepflichtig, wenn er bei Wiederholung zu schwerwiegendem Schaden führen *könnte*.',
    criteria: {
      temporal: 'n/a (Laborbefund).',
      plausibility: 'Hoch – Ermüdungsversagen reproduziert.',
      alternatives: 'Prüffehler – Wiederholungsprüfung empfohlen.',
      knownRisk: 'Nein in dieser Ausprägung.',
      evidence: 'Laborprotokoll.',
    },
    recommendation: 'Mit Feldmeldungen des Lots korrelieren; **FSCA-Bewertung** einleiten. Wiederholungsprüfung und Ursachenanalyse (CAPA).',
  },
  literature: {
    clinical:
      'Die Publikation zeigt eine erhöhte **Revisionsrate** einer Bauform auf **Populationsebene** (Registerdaten). Es handelt sich nicht um eine individuelle Vorkommnismeldung, sondern um Evidenz zur Nutzen-Risiko-Bewertung.',
    technical: 'Prüfung, ob die betroffene Bauform/Größe den eigenen Produkten entspricht und ob die Revisionsursachen (aseptische Lockerung, Instabilität) produktbezogen sind.',
    criteria: {
      temporal: 'n/a (Kohortendaten).',
      plausibility: 'Mittel.',
      alternatives: 'Patientenselektion, Operateur-Lernkurve, Registereffekte.',
      knownRisk: 'Ja – Revision als bekanntes Risiko.',
      evidence: 'Peer-Review-Publikation.',
    },
    recommendation: 'Kein Einzelvorkommnis; Eingang in **Trendanalyse (Art. 88)** und **PSUR (Art. 86)**, ggf. Aktualisierung der klinischen Bewertung.',
    clinicalCites: [{ source: 'Literatur (fiktiv)', reference: 'Registerstudie Lorvinta – Revisionsraten 10 Jahre' }],
  },
  social: {
    clinical: 'Unverifizierte Social-Media-Äußerung ohne identifizierbaren Patienten, Ereignisdatum oder klinischen Befund.',
    technical: 'Kein identifizierbares Produkt, keine UDI/Lot – technische Bewertung nicht möglich.',
    criteria: {
      temporal: 'nicht bestimmbar.',
      plausibility: 'nicht bewertbar.',
      alternatives: 'nicht bewertbar.',
      knownRisk: 'n/a.',
      evidence: 'keine.',
    },
    recommendation: 'Kein meldefähiges Vorkommnis (Mindestangaben fehlen). Dokumentieren, Monitoring fortsetzen, ggf. Kontaktaufnahme zur Verifizierung.',
  },
  authority: {
    clinical: 'Behördliche Mitteilung zu einem Wettbewerberprodukt; kein eigenes Patientenereignis.',
    technical: 'Prüfung gemeinsamer Lieferanten, Werkstoffe oder Fertigungsverfahren mit eigenen Produkten.',
    criteria: {
      temporal: 'n/a.',
      plausibility: 'gering für eigene Produkte.',
      alternatives: 'n/a.',
      knownRisk: 'n/a.',
      evidence: 'Behörden-Notice.',
    },
    recommendation: 'Kein eigenes Vorkommnis; als Kontext für Korrelation und Lieferantenbewertung dokumentieren.',
  },
  dissection: {
    clinical: 'Ballonruptur mit **Koronardissektion** und Notfall-Bypass-Operation – lebensbedrohlicher Zustand mit chirurgischem Eingriff.',
    technical: 'Ruptur unterhalb des Nennberstdrucks (RBP) wäre ein Produktmangel; Inflationsprotokoll anfordern.',
    criteria: {
      temporal: 'Unmittelbar während der Anwendung.',
      plausibility: 'Hoch.',
      alternatives: 'Überschreitung RBP, kalzifizierte Läsion.',
      knownRisk: 'Ja – IFU.',
      evidence: 'Prozedurbericht.',
    },
    recommendation: 'Schwerwiegendes Vorkommnis vorschlagen; Produkt zur Analyse anfordern.',
  },
  migration: {
    clinical: 'Implantatmigration; klinische Folgen abhängig von Lokalisation und Symptomatik.',
    technical: 'Ursachen: Größenauswahl, Verankerungsdesign, Knochenqualität bzw. Annulusgeometrie.',
    criteria: {
      temporal: 'Plausibel.',
      plausibility: 'Mittel bis hoch.',
      alternatives: 'Implantationstechnik, Patientenanatomie.',
      knownRisk: 'Ja – IFU.',
      evidence: 'Bildgebung.',
    },
    recommendation: 'Bei fehlenden Angaben konservativ als schwerwiegend vorschlagen (Kausalität nicht ausgeschlossen) und Informationen nachfordern.',
  },
  minor: {
    clinical: 'Nicht schwerwiegende Symptomatik ohne Eingriff oder Krankenhausaufenthalt.',
    technical: 'Kein Hinweis auf Produktfehler; Beobachtung im Rahmen der Trendanalyse.',
    criteria: {
      temporal: 'Plausibel.',
      plausibility: 'Mittel.',
      alternatives: 'Patientenbezogene Faktoren.',
      knownRisk: 'Ja – erwartete Nebenwirkung.',
      evidence: 'Eigenangaben/klinischer Befund.',
    },
    recommendation: 'Nicht einzeln meldepflichtig; **Trend-Input (Art. 88)**.',
  },
  unclassified: {
    clinical: 'Ereignis ohne eindeutige klinische Zuordnung.',
    technical: 'Keine ausreichenden Produktangaben.',
    criteria: { temporal: 'unklar.', plausibility: 'unklar.', alternatives: 'unklar.', knownRisk: 'unklar.', evidence: 'unzureichend.' },
    recommendation: 'Manuelle Bewertung und Nachforderung von Informationen.',
  },
};

const harmText: Record<HarmSeverity, string> = {
  DEATH: 'Tod',
  SERIOUS_DETERIORATION: 'schwerwiegende Verschlechterung des Gesundheitszustands',
  INTERVENTION_REQUIRED: 'Eingriff zur Vermeidung eines schwerwiegenden Schadens erforderlich',
  NON_SERIOUS: 'nicht schwerwiegender Schaden',
  NONE: 'kein Gesundheitsschaden',
  UNKNOWN: 'unbekannt',
};

const causalityText: Record<Causality, string> = {
  CAUSAL_RELATIONSHIP: 'kausaler Zusammenhang',
  PROBABLE: 'wahrscheinlich',
  POSSIBLE: 'möglich',
  NOT_RELATED: 'kein Zusammenhang',
};

export interface RationaleInput {
  input: SignalCreate;
  device?: DeviceRecord;
  f: Features;
  harmSeverity: HarmSeverity;
  causality: Causality;
  causalityRationale: string;
  codes: ImdrfCode[];
  missing: string[];
  summary: string;
  confidence: number;
  clusterSize: number;
}

export function buildRationale(r: RationaleInput): { rationale: string; rationaleSections: RationaleSection[] } {
  const sc = SCENARIOS[scenarioOf(r.f)];
  const d = r.device;
  const i = r.input;
  const facts = [
    `- **Quelle:** ${i.sourceType}${i.reporter ? ` (${i.reporter})` : ''}, Jurisdiktion ${i.jurisdiction}, Kenntnisnahme ${i.awarenessDate.slice(0, 10)}`,
    i.eventDate ? `- **Ereignisdatum:** ${i.eventDate.slice(0, 10)}` : null,
    i.patient ? `- **Patient:** ${i.patient.ageYears ?? '?'} J., ${i.patient.sex ?? 'U'} (pseudonymisiert)` : null,
    i.outcome ? `- **Outcome laut Meldung:** ${i.outcome}` : null,
    r.clusterSize > 1 ? `- **Häufung:** ${r.clusterSize} gleichartige Ereignisse im selben Produkt/Lot` : null,
  ]
    .filter(Boolean)
    .join('\n');
  const narrative = (i.narrative ?? '').trim();
  const quote = narrative ? `\n\n> ${narrative.length > 600 ? `${narrative.slice(0, 600)} …` : narrative}` : '';

  const sections: RationaleSection[] = [
    {
      title: 'Sachverhalt und Datenlage',
      content: `${facts}${quote}`,
      citations: [
        {
          source: 'Eingangssignal',
          reference: i.title,
          ...(narrative ? { excerpt: (narrative.split(/(?<=[.!?])\s/)[0] ?? narrative).slice(0, 160) } : {}),
        },
      ],
    },
    {
      title: 'Produkt und Zweckbestimmung',
      content: d
        ? `**${d.tradeName}** (Basic UDI-DI ${d.basicUdiDi}, UDI-DI ${d.udiDi}), Risikoklasse ${d.riskClass}${d.legacy ? ', Legacy-Produkt (MDD)' : ''}. ` +
          `${i.device?.lot ? `Betroffenes Lot: **${i.device.lot}**. ` : ''}Die Anwendung erfolgte laut Meldung im Rahmen der Zweckbestimmung.`
        : 'Produkt nicht eindeutig identifizierbar (UDI/Handelsname fehlt).',
      citations: d ? [{ source: `IFU ${d.tradeName}`, reference: 'Abschnitt 7 – Warnhinweise, Nebenwirkungen' }] : [],
    },
    {
      title: 'Klinische Bewertung und Schweregrad',
      content: `${sc.clinical}\n\n**Einstufung Schweregrad:** ${harmText[r.harmSeverity]}.`,
      citations: [MDR_SERIOUS, ...(sc.clinicalCites ?? [])],
    },
    {
      title: 'Technische Bewertung / Fehlermechanismus',
      content: sc.technical,
      citations: sc.technicalCites ?? [],
    },
    {
      title: 'IMDRF-Kodierung',
      content:
        '| Annex | Code | Begriff |\n|---|---|---|\n' +
        r.codes.map((c) => `| ${c.annex} | \`${c.code}\` | ${c.term} |`).join('\n') +
        '\n\nKodierung nach dem wahrscheinlichsten Produktproblem (Annex A), der klinischen Manifestation (Annex E) und der Gesundheitsfolge (Annex F).',
      citations: [IMDRF_AET],
    },
    {
      title: 'Kausalitätsbewertung (MDCG 2023-3)',
      content:
        '| Kriterium | Befund |\n|---|---|\n' +
        `| Zeitlicher Zusammenhang | ${sc.criteria.temporal} |\n` +
        `| Biologische / technische Plausibilität | ${sc.criteria.plausibility} |\n` +
        `| Alternative Ursachen | ${sc.criteria.alternatives} |\n` +
        `| Bekanntes Risiko (IFU / RMF) | ${sc.criteria.knownRisk} |\n` +
        `| Evidenzqualität | ${sc.criteria.evidence} |\n\n` +
        `**Ergebnis:** ${causalityText[r.causality]}. ${r.causalityRationale}`,
      citations: [MDCG],
    },
    {
      title: 'Offene Punkte und Unsicherheiten',
      content:
        (r.missing.length ? r.missing.map((m) => `- ${m}`).join('\n') : '- Keine wesentlichen Informationslücken.') +
        `\n\nModellkonfidenz: **${Math.round(r.confidence * 100)} %**. Fehlende Angaben schließen eine Kausalität nicht aus; im Zweifel wird konservativ bewertet.`,
    },
    {
      title: 'Fazit und Empfehlung an den Medical Reviewer',
      content: `${r.summary}\n\n**Empfehlung:** ${sc.recommendation}\n\n_Hinweis: KI-generierter Entwurf zur Entscheidungsunterstützung – die Bewertung erfolgt durch den Medical Reviewer._`,
      citations: [MDR_87, MDCG_88],
    },
  ];
  return { rationaleSections: sections, rationale: sectionsToMarkdown(sections) };
}
