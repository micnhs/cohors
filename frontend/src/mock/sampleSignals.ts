import type { SignalCreate } from '../api/types';

/**
 * Muster-Eingangssignale (Konzept Abschnitt 12) – fiktiv, ohne echte Personendaten.
 * Werden in der Ansicht „Signal-Eingang" als Vorlagen angeboten (auch gegen das echte Backend)
 * und im Mock-Modus als Seed eingespielt.
 */
export interface SampleSignal {
  key: string;
  label: string;
  signal: Omit<SignalCreate, 'awarenessDate'>;
}

export const SAMPLE_SIGNALS: SampleSignal[] = [
  {
    key: 'S01-aortavalve-thrombosis',
    label: '01 · Arztbrief: Klappenthrombose nach TAVI (AortaValve TX)',
    signal: {
      sourceType: 'HOSPITAL',
      jurisdiction: 'IE',
      title: 'Arztbrief: Klappenthrombose 6 Monate nach TAVI, Re-Operation',
      narrative:
        'Patientin (Pseudonym PAT-7F3A), 78 J., TAVI mit AortaValve TX 26 mm am 12.04.2026. Sechs Monate post-OP Dyspnoe NYHA III, TEE: Klappenthrombose mit erhöhtem Gradienten (mittl. 38 mmHg). Antikoagulation erfolglos, chirurgischer Klappenersatz (Re-Operation) am 02.11.2026. Patientin stabil.',
      reporter: "St. Example's University Hospital, Kardiologie",
      device: { udiDi: '04260123450012', tradeName: 'AortaValve TX', lot: 'AV-2403-117' },
      patient: { ageYears: 78, sex: 'F' },
      eventDate: '2026-10-28',
      outcome: 'Re-Operation, stabil',
    },
  },
  {
    key: 'S02-jelmoran-death',
    label: '02 · Klinikmeldung: Tod nach Stent-Thrombose (Jelmoran DES)',
    signal: {
      sourceType: 'HOSPITAL',
      jurisdiction: 'EU',
      title: 'Klinikmeldung: Tod nach akuter Stent-Thrombose',
      narrative:
        'Patient (PAT-21C9), 64 J., Implantation Jelmoran DES 3,0 x 18 mm in RIVA. 9 Tage später akute Stent-Thrombose mit STEMI, Reanimation erfolglos, Patient verstorben. Duale Plättchenhemmung laut Angehörigen eingenommen. Explant nicht verfügbar.',
      reporter: 'Klinikum Beispielhausen, Herzkatheterlabor',
      device: { udiDi: '04260123450029', tradeName: 'Jelmoran DES', lot: 'CF-2405-088' },
      patient: { ageYears: 64, sex: 'M' },
      eventDate: '2026-11-10',
      outcome: 'Tod',
    },
  },
  {
    key: 'S03a-dunvoral-battery',
    label: '03a · ICD-Batterie-Frühentladung #1 (Dunvoral ICD, Lot CP-2402-031)',
    signal: {
      sourceType: 'HOSPITAL',
      jurisdiction: 'EU',
      title: 'ICD Batterie-Frühentladung (ERI nach 14 Monaten)',
      narrative:
        'Dunvoral ICD, Implantation vor 14 Monaten. Routinekontrolle: Batterie hat Elective Replacement Indicator (ERI) erreicht, erwartete Laufzeit > 8 Jahre. Vorzeitiger Aggregatwechsel geplant. Kein Schock-Ereignis.',
      reporter: 'Herzzentrum Musterau, Device-Ambulanz',
      device: { udiDi: '04260123450067', tradeName: 'Dunvoral ICD', lot: 'CP-2402-031' },
      patient: { ageYears: 58, sex: 'M' },
      eventDate: '2026-11-14',
      outcome: 'Aggregatwechsel geplant',
    },
  },
  {
    key: 'S03b-dunvoral-battery',
    label: '03b · ICD-Batterie-Frühentladung #2 (gleiches Lot)',
    signal: {
      sourceType: 'HOSPITAL',
      jurisdiction: 'IE',
      title: 'ICD: plötzliche Batterieerschöpfung, Notfall-Aggregatwechsel',
      narrative:
        'Dunvoral ICD, 11 Monate nach Implantation plötzlicher Spannungsabfall der Batterie, Device im Safety-Mode. Notfall-Aggregatwechsel. Patient während Überbrückung ohne Defibrillationsschutz.',
      reporter: 'Cork Example Cardiac Centre',
      device: { udiDi: '04260123450067', tradeName: 'Dunvoral ICD', lot: 'CP-2402-031' },
      patient: { ageYears: 71, sex: 'F' },
      eventDate: '2026-11-15',
      outcome: 'Notfall-Aggregatwechsel',
    },
  },
  {
    key: 'S03c-dunvoral-battery',
    label: '03c · ICD-Batterie-Frühentladung #3 (Häufung → SPHT)',
    signal: {
      sourceType: 'HOSPITAL',
      jurisdiction: 'NI',
      title: 'ICD Batterie-Frühentladung – drittes Ereignis Lot CP-2402-031',
      narrative:
        'Remote-Monitoring-Alarm: Dunvoral ICD Batteriespannung unter ERI nach 12 Monaten. Patient mit Sekundärprophylaxe, hohes Risiko bei Therapieausfall. Wechsel innerhalb 48 h.',
      reporter: 'Belfast Heart Unit',
      device: { udiDi: '04260123450067', tradeName: 'Dunvoral ICD', lot: 'CP-2402-031' },
      patient: { ageYears: 66, sex: 'M' },
      eventDate: '2026-11-16',
      outcome: 'Wechsel innerhalb 48 h',
    },
  },
  {
    key: 'S04-gelvaro-qs',
    label: '04 · Interner QS-Test: Ermüdungsbruch Hüftschaft (Gelvaro Pro)',
    signal: {
      sourceType: 'QUALITY_TEST',
      jurisdiction: 'EU',
      title: 'QS-Labortest: Ermüdungsbruch Hüftschaft Lot OH-2311-204',
      narrative:
        'Dauerschwingversuch ISO 7206-4 an Rückstellmuster Lot OH-2311-204: Ermüdungsbruch im Halsbereich nach 3,1 Mio. Zyklen (Anforderung 5 Mio.). Abweichung Wärmebehandlung vermutet.',
      reporter: 'Interne Qualitätssicherung, Werk Galway',
      device: { udiDi: '04260123450036', tradeName: 'Gelvaro Pro', lot: 'OH-2311-204' },
      eventDate: '2026-11-05',
    },
  },
  {
    key: 'S04b-gelvaro-field',
    label: '04b · Feldmeldung: Schaftbruch Gelvaro Pro (gleiches Lot)',
    signal: {
      sourceType: 'HOSPITAL',
      jurisdiction: 'EU',
      title: 'Schaftbruch Gelvaro Pro 2 Jahre post-OP, Revision',
      narrative:
        'Patient (PAT-90B2), 69 J., Sturzfreier Bruch des Hüftschafts Gelvaro Pro 2 Jahre nach Implantation. Revision mit Schaftwechsel erforderlich, Explant zur Analyse verfügbar.',
      reporter: 'Orthopädische Klinik Beispielheim',
      device: { udiDi: '04260123450036', tradeName: 'Gelvaro Pro', lot: 'OH-2311-204' },
      patient: { ageYears: 69, sex: 'M' },
      eventDate: '2026-11-08',
      outcome: 'Revision',
    },
  },
  {
    key: 'S05-lorvinta-literature',
    label: '05 · Literatur: erhöhte Revisionsrate Knie-Bauform (Lorvinta)',
    signal: {
      sourceType: 'LITERATURE',
      jurisdiction: 'EU',
      title: 'Abstract: Erhöhte Revisionsrate bei posterior-stabilisierten Knieimplantaten',
      narrative:
        'Registerbasierte Kohortenstudie (n=12.400): posterior-stabilisierte Bauform mit 5-J-Revisionsrate 4,8 % vs. 3,1 % (HR 1,52; 95-%-KI 1,21–1,90). Lorvinta PS in Subgruppe enthalten. Hauptursache aseptische Lockerung.',
      reporter: 'J Arthroplasty Reg (fiktiv) 2026;14:233',
      device: { tradeName: 'Lorvinta', udiDi: '04260123450043' },
    },
  },
  {
    key: 'S06-authority-fsn',
    label: '06 · Behörden-Notice: FSN eines Wettbewerbers (ähnliches Material)',
    signal: {
      sourceType: 'AUTHORITY',
      jurisdiction: 'GB',
      title: 'MHRA FSN: Wettbewerber-Hüftschaft – Ermüdungsbrüche bei CoCrMo-Legierung',
      narrative:
        'Field Safety Notice eines Wettbewerbers (fiktiv: Ortho Competitor plc) zu Ermüdungsbrüchen von Hüftschäften aus CoCrMo-Legierung nach geänderter Wärmebehandlung. Gleicher Legierungslieferant wie Gelvaro Pro möglich.',
      reporter: 'MHRA Field Safety Notices (fiktiv)',
      device: { tradeName: 'Gelvaro Pro' },
    },
  },
  {
    key: 'S07-patient-pain',
    label: '07 · Patientenmeldung: unspezifische Schmerzen (Gelvaro Pro)',
    signal: {
      sourceType: 'PATIENT',
      jurisdiction: 'IE',
      title: 'Patientenmeldung: Leistenschmerzen nach Hüft-TEP',
      narrative:
        'Patient meldet über Kontaktformular leichte, belastungsabhängige Leistenschmerzen 8 Monate nach Hüft-TEP (Gelvaro Pro). Keine Behandlung, kein Arztkontakt bisher.',
      reporter: 'Patient (Kontaktformular)',
      device: { tradeName: 'Gelvaro Pro', udiDi: '04260123450036' },
    },
  },
  {
    key: 'S08-social-rumour',
    label: '08 · Social-Media-Post: Gerücht ohne Gerätedaten',
    signal: {
      sourceType: 'SOCIAL_MEDIA',
      jurisdiction: 'EU',
      title: 'Forumspost: „Herzklappen von Example Implant Devices gehen alle kaputt"',
      narrative:
        'Anonymer Forumsbeitrag: „Hab gehört, die neuen Herzklappen von Example Implant Devices gehen alle nach einem Jahr kaputt, kennt jemand das?" Keine Patientendaten, kein Produkt-/Lotbezug, keine Quelle.',
      reporter: 'Social Listening (manuell)',
    },
  },
  {
    key: 'S09-hip-loosening-trend',
    label: '09 · Häufung nicht-schwerwiegender Hüft-Lockerungen (Trend/MTR)',
    signal: {
      sourceType: 'HOSPITAL',
      jurisdiction: 'EU',
      title: 'Sammelmeldung Q4: 7 radiologische Lockerungssäume Gelvaro Pro',
      narrative:
        'Quartalsrückmeldung Endoprothetikzentrum: 7 Fälle radiologischer Lockerungssäume ohne klinische Symptomatik, keine Revision. Nicht schwerwiegend, Anstieg ggü. Vorquartalen (1–2 Fälle).',
      reporter: 'Zentrum für Gelenkersatz Beispielsee',
      device: { tradeName: 'Gelvaro Pro', udiDi: '04260123450036' },
    },
  },
  {
    key: 'S10a-gb-jelmoran',
    label: '10a · GB-Fall: Stent-Dissektion (MHRA MORE, GB-Formular)',
    signal: {
      sourceType: 'HOSPITAL',
      jurisdiction: 'GB',
      title: 'GB: Koronardissektion bei Stent-Freisetzung, Notfall-Bypass',
      narrative:
        'Bei Freisetzung Jelmoran DES Ballonruptur mit Koronardissektion, Notfall-Bypass-OP erforderlich. Patient (PAT-55E1) überlebt, ITS-Aufenthalt.',
      reporter: 'Royal Midlands Hospital',
      device: { udiDi: '04260123450029', tradeName: 'Jelmoran DES', lot: 'CF-2406-012' },
      eventDate: '2026-10-30',
      outcome: 'Notfall-OP',
    },
  },
  {
    key: 'S10b-ni-aortavalve',
    label: '10b · NI-Fall: Klappenmigration (MORE, EU-Formular)',
    signal: {
      sourceType: 'HOSPITAL',
      jurisdiction: 'NI',
      title: 'NI: Klappenmigration während TAVI, Valve-in-Valve',
      narrative:
        'AortaValve TX migrierte nach Freisetzung in den Ventrikel, Bergung und Valve-in-Valve-Implantation. Patient stabil, verlängerter Aufenthalt.',
      reporter: 'Belfast Example Hospital',
      device: { udiDi: '04260123450012', tradeName: 'AortaValve TX', lot: 'AV-2405-033' },
      eventDate: '2026-10-25',
      outcome: 'Valve-in-Valve',
    },
  },
  {
    key: 'S11-duplicate-jelmoran',
    label: '11 · Duplikat zu Signal 02 aus anderer Quelle (EUDAMED/Behörde)',
    signal: {
      sourceType: 'EUDAMED',
      jurisdiction: 'EU',
      title: 'Behördenweiterleitung: Todesfall nach Stent-Thrombose (Jelmoran DES)',
      narrative:
        'Zuständige Behörde leitet Meldung des Klinikum Beispielhausen weiter: Tod nach Stent-Thrombose 9 Tage nach Implantation Jelmoran DES, Lot CF-2405-088.',
      reporter: 'Zuständige Behörde (fiktiv)',
      device: { udiDi: '04260123450029', tradeName: 'Jelmoran DES', lot: 'CF-2405-088' },
      eventDate: '2026-11-10',
      outcome: 'Tod',
    },
  },
  {
    key: 'S12-spinadisc-migration',
    label: '12 · SpinaDisc C: Migration, Angaben unvollständig',
    signal: {
      sourceType: 'HOSPITAL',
      jurisdiction: 'EU',
      title: 'Bandscheibenprothese HWS: Migration im Kontroll-CT',
      narrative:
        'Kontroll-CT 4 Monate post-OP zeigt Migration der SpinaDisc C um 3 mm nach ventral. Neurologischer Status und weitere Therapie nicht angegeben.',
      reporter: 'Wirbelsäulenzentrum Beispielwald',
      device: { tradeName: 'SpinaDisc C', udiDi: '04260123450050', lot: 'SD-2404-009' },
    },
  },
];
