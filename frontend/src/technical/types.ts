/** Produktdatenbank (technische Dokumentation) – Typen für /api/products, /api/lots/{lot}/qa und die Technische Korrelation. */

export interface ProductSummary {
  productCode: string;
  slug: string;
  deviceId: string;
  tradeName: string;
  model: string;
  udiDi: string;
  deviceFamily: string;
  componentCount: number;
  documentCount: number;
}

export interface ProductSpec {
  attribute: string;
  value: string;
  unit?: string | null;
  tolerance?: string | null;
  sourceDoc?: string | null;
}

export interface DesignComponent {
  componentId: string;
  parentId: string | null;
  item: string;
  name: string;
  material?: string | null;
  standard?: string | null;
  dimensions?: string | null;
  supplier?: string | null;
  process?: string | null;
  hazardIds?: string[];
  testRefs?: string[];
  sourceDoc?: string | null;
}

export interface VerificationTest {
  testId: string;
  title: string;
  standard?: string | null;
  n?: number | null;
  nText?: string | null;
  feature?: string | null;
  criterion?: string | null;
  measured?: string | null;
  min?: number | null;
  mean?: number | null;
  max?: number | null;
  sd?: number | null;
  result?: string | null;
  conclusion?: string | null;
  reportRef?: string | null;
}

export interface RiskHazard {
  hazardId: string;
  hazard: string;
  harm?: string | null;
  imdrfCodes?: string[];
  severity?: number | null;
  probabilityBefore?: number | null;
  probabilityAfter?: number | null;
  expectedSideEffect?: boolean;
  ratePer1000Quarter?: number | null;
  sequence?: string | null;
  controls?: string | null;
  verification?: string | null;
  residualRisk?: string | null;
  componentItems?: string[];
  reportRef?: string | null;
}

export interface TechnicalDocument {
  docNo: string;
  docType: string;
  title: string;
  path?: string | null;
  lotNumber?: string | null;
}

export interface LotSummary {
  lotNumber: string;
  model?: string | null;
  recordRef?: string | null;
  legacy?: boolean | null;
  releaseDate?: string | null;
  quantity?: number | null;
  anomalyCount: number;
  deviationRefs: string[];
}

export interface QaResult {
  testKey: string;
  test: string;
  method?: string | null;
  n?: string | null;
  value?: number | null;
  textValue?: string | null;
  lower?: number | null;
  upper?: number | null;
  nominal?: number | null;
  unit?: string | null;
  status: 'PASS' | 'NEAR_LIMIT' | 'OOS' | string;
  marginPct?: number | null;
  recordRef?: string | null;
}

export interface LotComponent {
  entry: string;
  componentLot?: string | null;
  supplier?: string | null;
  item?: string | null;
  component?: string | null;
}

export interface LotQa {
  lotNumber: string;
  tradeName: string;
  model?: string | null;
  productCode: string;
  manufacturingDate?: string | null;
  releaseDate?: string | null;
  quantity?: number | null;
  recordRef?: string | null;
  legacy?: boolean | null;
  remarks: string[];
  deviationRefs: string[];
  results: QaResult[];
  anomalies: QaResult[];
  components: LotComponent[];
  disclaimer?: string;
}

export interface KeyValueRow {
  [k: string]: string | number | null | undefined;
}

export interface ProductTechnical {
  productCode: string;
  slug: string;
  deviceId: string;
  tradeName: string;
  model: string;
  udiDi: string;
  basicUdiDi?: string | null;
  deviceFamily: string;
  riskClass?: string | null;
  legacy?: boolean | null;
  variants: { deviceId: string; model: string; udiDi: string; legacy: boolean; regulation?: string | null }[];
  summary?: string | null;
  constructionRef?: string | null;
  assembly: KeyValueRow[];
  interfaces: KeyValueRow[];
  clinical: KeyValueRow[];
  specs: ProductSpec[];
  components: DesignComponent[];
  verificationTests: VerificationTest[];
  hazards: RiskHazard[];
  lots: LotSummary[];
  documents: TechnicalDocument[];
  disclaimer?: string;
  lotQa?: LotQa | null;
}

export interface TechnicalCitation {
  docNo: string;
  title: string;
  docType?: string;
  path?: string | null;
  detail?: string | null;
}

export type TechnicalAttribution = 'DESIGN' | 'LOT' | 'USE' | 'UNDETERMINED';

/** Ergebnis der Technischen Korrelation (Correlation Agent, Produktdatenbank). */
export interface TechnicalCorrelation {
  productCode: string;
  tradeName: string;
  lotNumber?: string | null;
  attribution: TechnicalAttribution;
  attributionLabel: string;
  attributionBasis?: string | null;
  summary: string;
  llmAssessment?: string | null;
  hazards: { hazardId: string; hazard: string; imdrf: string[]; matchedBy: string[]; reportRef?: string | null }[];
  components: { item: string; name: string; material?: string | null; supplier?: string | null; componentLot?: string | null }[];
  findings: { type: string; ref?: string | null; docNo?: string | null; text: string; matchedBy?: string[] }[];
  lotAnomalies: QaResult[];
  deviationRefs: string[];
  citations: TechnicalCitation[];
  disclaimer?: string | null;
}
