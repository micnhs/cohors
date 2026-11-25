import { config } from '../config';
import { ApiError } from '../api/client';
import { getAuthHeaders } from '../api/http';
import { tr } from '../i18n';
import { SEED_DEVICES } from '../mock/masterData';
import fixture from './mockTechnical.json';
import type { LotQa, ProductSummary, ProductTechnical, TechnicalCorrelation } from './types';

/**
 * Read-only Client der Produktdatenbank (backend/app/technical/api.py).
 * Mock-Modus: Fixture aus samples/documents/technical-docs/export_frontend_fixture.py (gleiche Daten wie das Backend).
 */
interface Fixture {
  products: ProductSummary[];
  technical: Record<string, ProductTechnical>;
  lotQa: Record<string, LotQa>;
  correlations: Record<string, Record<string, TechnicalCorrelation>>;
}
const mock = fixture as unknown as Fixture;

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${config.apiBaseUrl}${path}`, { headers: { Accept: 'application/json', ...(await getAuthHeaders()) } });
  const data = (await res.json().catch(() => undefined)) as T & { detail?: string };
  if (!res.ok) throw new ApiError(res.status, typeof data?.detail === 'string' ? data.detail : `HTTP ${res.status}`, data);
  return data;
}

const norm = (v?: string | null) => (v ?? '').toLowerCase().replace(/[^a-z0-9]/g, '');

function mockProduct(id: string): ProductTechnical {
  const key = id.toLowerCase();
  // Die In-Memory-Stammdaten des Frontend-Mocks nutzen eigene UDI-DIs → Auflösung zusätzlich über den Handelsnamen.
  const tradeName = SEED_DEVICES.find((d) => d.udiDi === id || d.basicUdiDi === id)?.tradeName;
  const p = Object.values(mock.technical).find(
    (t) =>
      [t.deviceId, t.productCode, t.slug, t.udiDi, t.tradeName].some((v) => v?.toLowerCase() === key) ||
      t.variants.some((v) => v.deviceId === id || v.udiDi === id) ||
      (!!tradeName && norm(t.tradeName) === norm(tradeName)),
  );
  if (!p) throw new ApiError(404, tr('technical:api.noTechDocs'));
  return p;
}

export const technicalApi = {
  listProducts: (): Promise<ProductSummary[]> => (config.useMock ? Promise.resolve(mock.products) : get('/products')),
  getProductTechnical: (id: string): Promise<ProductTechnical> =>
    config.useMock ? Promise.resolve().then(() => mockProduct(id)) : get(`/products/${encodeURIComponent(id)}/technical`),
  getLotQa: (lot: string): Promise<LotQa> =>
    config.useMock
      ? Promise.resolve().then(() => {
          const q = mock.lotQa[lot];
          if (!q) throw new ApiError(404, tr('technical:api.noBatchRecord'));
          return q;
        })
      : get(`/lots/${encodeURIComponent(lot)}/qa`),
  documentUrl: (docNo: string): string | null => (config.useMock ? null : `${config.apiBaseUrl}/technical-docs/${encodeURIComponent(docNo)}/file`),
  /** Öffnet das PDF mit Auth-Headern (Blob-URL), da ein einfacher Link keine Header sendet. */
  openDocument: async (docNo: string): Promise<void> => {
    const url = technicalApi.documentUrl(docNo);
    if (!url) return;
    const res = await fetch(url, { headers: await getAuthHeaders() });
    if (!res.ok) throw new ApiError(res.status, res.status === 404 ? tr('technical:api.pdfUnavailable') : `HTTP ${res.status}`);
    const blobUrl = URL.createObjectURL(await res.blob());
    window.open(blobUrl, '_blank', 'noopener');
    setTimeout(() => URL.revokeObjectURL(blobUrl), 60_000);
  },
};

/** Vorberechnete Technische Korrelation für den In-Memory-Mock (gleiches Ergebnis wie Backend-Mock-Agent). */
export function mockTechnicalCorrelation(lot: string | undefined, sourceType?: string): TechnicalCorrelation | null {
  const byLot = lot ? mock.correlations[lot] : undefined;
  if (!byLot) return null;
  return (sourceType && byLot[sourceType]) || Object.values(byLot)[0] || null;
}
