import type {
  ActorRecord,
  AddCaseDocumentMeta,
  AddCaseDocumentResponse,
  Alert,
  AuditEvent,
  BlobDownload,
  CaseDetail,
  CaseFieldsUpdateRequest,
  CaseFieldsUpdateResponse,
  CaseFilters,
  CaseLink,
  CaseLinkCreate,
  CaseSummary,
  CertificateRecord,
  DashboardKpis,
  Deadline,
  DeviceRecord,
  GatewaySubmissionStatus,
  KnowledgeItem,
  LedgerVerification,
  LotRecord,
  MasterSyncRequest,
  MasterSyncResult,
  Me,
  MedicalReviewRequest,
  PeriodicReport,
  PeriodicReportRequest,
  PeriodicReportType,
  RaReviewRequest,
  RerunAiOptions,
  RerunExtractionOptions,
  RegulatoryReport,
  ReportUpdate,
  SearchKind,
  SearchParams,
  SearchResult,
  Signal,
  SignalCreate,
  SignalSource,
  SignalUploadMeta,
  SimFaults,
  SimMessage,
  SimStatus,
  Submission,
} from './types';
import type {
  ApproveReportRequest,
  AwarenessClarificationRequest,
  FollowUpReportCreate,
} from './eval2Types';

/**
 * Vollständiger Client-Vertrag – Abbild von Konzept Abschnitt 11.1 (Backend /api) und 11.2 (Gateway /gateway, /sim).
 * Zwei Implementierungen: HTTP (src/api/http.ts) und In-Memory-Mock (src/mock/mockApi.ts).
 */
export interface PmsApi {
  // Benutzer & Dashboard
  getMe(): Promise<Me>;
  /** user id -> display name (demo users and signed-in Entra users), for decisions, reports and approvals. */
  getUserDirectory(): Promise<Record<string, string>>;
  getKpis(): Promise<DashboardKpis>;

  // Signale
  listSignals(): Promise<Signal[]>;
  getSignal(id: string): Promise<Signal>;
  createSignal(body: SignalCreate): Promise<Signal>;
  uploadSignal(file: File, meta: SignalUploadMeta): Promise<Signal>;

  // Fälle
  listCases(filters?: CaseFilters): Promise<CaseSummary[]>;
  getCase(id: string): Promise<CaseDetail>;
  medicalReview(caseId: string, body: MedicalReviewRequest): Promise<CaseDetail>;
  raReview(caseId: string, body: RaReviewRequest): Promise<CaseDetail>;

  // Regulatorische Reports
  getReport(caseId: string, reportId: string): Promise<RegulatoryReport>;
  updateReport(caseId: string, reportId: string, body: ReportUpdate): Promise<RegulatoryReport>;
  approveReport(caseId: string, reportId: string, body: ApproveReportRequest): Promise<RegulatoryReport>;
  submitReport(caseId: string, reportId: string): Promise<RegulatoryReport>;

  // Audit
  getCaseAudit(caseId: string): Promise<AuditEvent[]>;
  verifyLedger(): Promise<LedgerVerification>;

  // Fristen
  listDeadlines(): Promise<Deadline[]>;
  listAlerts(): Promise<Alert[]>;

  // Periodische Reports
  listPeriodicReports(type: PeriodicReportType): Promise<PeriodicReport[]>;
  generatePeriodicReport(type: PeriodicReportType, body: PeriodicReportRequest): Promise<PeriodicReport>;

  // Stammdaten
  listActors(): Promise<ActorRecord[]>;
  listDevices(): Promise<DeviceRecord[]>;
  listCertificates(): Promise<CertificateRecord[]>;
  syncMasterData(body: MasterSyncRequest): Promise<MasterSyncResult>;

  // Gateway (11.2)
  getGatewaySubmission(submissionId: string): Promise<GatewaySubmissionStatus>;

  // Simulator-Admin (11.2 /sim/admin/*)
  getSimStatus(): Promise<SimStatus>;
  listSimMessages(): Promise<SimMessage[]>;
  setSimFaults(faults: SimFaults): Promise<SimFaults>;
  resetSim(): Promise<void>;

  // ---- API-Vertrag v2 ----
  rerunAi(caseId: string, justification: string, options?: RerunAiOptions): Promise<CaseDetail>;
  // ---- §9 Paket K ----
  rerunExtraction(caseId: string, justification: string, options?: RerunExtractionOptions): Promise<CaseDetail>;
  addCaseDocument(caseId: string, file: File, meta: AddCaseDocumentMeta): Promise<AddCaseDocumentResponse>;
  manualAssessment(caseId: string, justification: string): Promise<CaseDetail>;
  updateCaseFields(caseId: string, body: CaseFieldsUpdateRequest): Promise<CaseFieldsUpdateResponse>;
  listLots(udiDi?: string): Promise<LotRecord[]>;
  getSignalSource(signalId: string): Promise<SignalSource>;
  getSignalDocument(signalId: string, download?: boolean): Promise<BlobDownload>;
  listCaseLinks(caseId: string): Promise<CaseLink[]>;
  createCaseLink(caseId: string, body: CaseLinkCreate): Promise<CaseLink>;
  removeCaseLink(caseId: string, linkId: string, justification: string): Promise<CaseLink>;
  searchKnowledge(params: SearchParams): Promise<SearchResult>;
  getKnowledgeItem(kind: SearchKind, id: string): Promise<KnowledgeItem>;
  getCaseReportPdf(caseId: string, reportId: string): Promise<BlobDownload>;
  getPeriodicReportPdf(type: PeriodicReportType, reportId: string): Promise<BlobDownload>;

  // ---- Eval2/MDR (Vertrag docs/api-contract-eval2-mdr87.md v1) ----
  /** POST /cases/{id}/awareness-clarification – RA/PRRC; kein Status-/Fristwechsel */
  resolveAwarenessClarification(caseId: string, body: AwarenessClarificationRequest): Promise<CaseDetail>;
  /** POST /cases/{id}/reports/{reportId}/follow-up → 201 neuer Entwurf */
  createFollowUpReport(caseId: string, reportId: string, body: FollowUpReportCreate): Promise<RegulatoryReport>;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public detail?: unknown,
    /** deutsche Fehlermeldung des Backends (falls geliefert) */
    public detailDe?: string,
    /** maschinenlesbarer Fehlercode, z. B. DEADLINE_CHANGE_CONFIRMATION_REQUIRED */
    public code?: string,
    /** vollständiger (camelCase-)Fehler-Body, z. B. mit deadlineImpact */
    public body?: Record<string, unknown>,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

export type { Submission };
