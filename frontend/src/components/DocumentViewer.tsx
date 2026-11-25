import { useEffect, useMemo, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Badge,
  Button,
  MessageBar,
  MessageBarBody,
  Select,
  Tab,
  TabList,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  Text,
  tokens,
} from '@fluentui/react-components';
import { useTranslation } from 'react-i18next';
import { api } from '../api';
import { errorMessage, isApiError } from '../api/errors';
import { currentLang, tr } from '../i18n';
import type { CaseDetail, SignalSource } from '../api/types';
import { extractionMethodName, fmtBytes, highlightSegments, saveBlob } from '../docUtils';
import { fmtValue, sourceLabel } from '../labels';
import { ConfidenceBar, ErrorBar, useUi } from './ui';

/** Anforderung, eine Textstelle im extrahierten Text hervorzuheben (nonce erzwingt erneutes Scrollen). */
export interface HighlightRequest {
  term: string;
  signalId?: string | null;
  nonce: number;
}

export function documentError(err: unknown): string {
  const de = currentLang() === 'de';
  if (isApiError(err, 403)) return (de && err.detailDe) || tr('case:docs.forbidden');
  if (isApiError(err, 404)) return (de && err.detailDe) || tr('case:docs.notFound');
  return errorMessage(err);
}

async function blobText(b: Blob): Promise<string> {
  if (typeof b.text === 'function') return b.text();
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result ?? ''));
    r.onerror = () => reject(r.error);
    r.readAsText(b);
  });
}

function useObjectUrl(blob: Blob | undefined): string | null {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!blob || typeof URL.createObjectURL !== 'function') {
      setUrl(null);
      return;
    }
    const u = URL.createObjectURL(blob);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [blob]);
  return url;
}

function OriginalView({ src }: { src: SignalSource }) {
  const s = useUi();
  const { t } = useTranslation('case');
  const needsBlob = src.hasDocument && src.viewerKind !== 'none';
  const doc = useQuery({
    queryKey: ['signal-document', src.signalId],
    queryFn: () => api.getSignalDocument(src.signalId),
    enabled: needsBlob,
    staleTime: 5 * 60_000,
    retry: false,
  });
  const isText = src.viewerKind === 'text' || src.viewerKind === 'email';
  const text = useQuery({
    queryKey: ['signal-document-text', src.signalId],
    queryFn: () => blobText(doc.data!.blob),
    enabled: isText && !!doc.data,
  });
  const url = useObjectUrl(src.viewerKind === 'pdf' || src.viewerKind === 'image' ? doc.data?.blob : undefined);

  if (!needsBlob) {
    return (
      <div className={s.sectionGap}>
        <Text size={200} className={s.muted}>
          {t('docs.noOriginal')}
        </Text>
        <pre className={s.pre} aria-label={t('docs.rawSignal')}>
          {JSON.stringify(src.rawSignal ?? {}, null, 2)}
        </pre>
      </div>
    );
  }
  if (doc.isLoading) return <Text className={s.muted}>{t('docs.loadingOriginal')}</Text>;
  if (doc.error)
    return (
      <MessageBar intent="error">
        <MessageBarBody>{documentError(doc.error)}</MessageBarBody>
      </MessageBar>
    );
  if (src.viewerKind === 'pdf')
    return url ? (
      <iframe title={t('docs.original', { name: src.fileName ?? '' })} src={url} style={{ width: '100%', height: 560, border: `1px solid ${tokens.colorNeutralStroke2}`, borderRadius: 4 }} />
    ) : (
      <Text className={s.muted}>{t('docs.pdfUnavailable')}</Text>
    );
  if (src.viewerKind === 'image')
    return url ? <img src={url} alt={t('docs.original', { name: src.fileName ?? '' })} style={{ maxWidth: '100%', border: `1px solid ${tokens.colorNeutralStroke2}` }} /> : null;
  return (
    <pre className={s.pre} aria-label={t('docs.originalText')}>
      {text.data ?? (text.isLoading ? '…' : '')}
    </pre>
  );
}

/** Originaldokument eines Signals mit extrahiertem Text, Extraktionsfeldern und Zitat-Hervorhebung. */
export function SignalDocumentViewer({ signalId, highlight }: { signalId: string; highlight?: HighlightRequest | null }) {
  const s = useUi();
  const { t } = useTranslation('case');
  const q = useQuery({ queryKey: ['signal-source', signalId], queryFn: () => api.getSignalSource(signalId), retry: false });
  const [view, setView] = useState<'original' | 'text'>('original');
  const [local, setLocal] = useState<HighlightRequest | null>(null);
  const [dlError, setDlError] = useState<unknown>(null);
  const [dlBusy, setDlBusy] = useState(false);
  const markRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (highlight?.term) {
      setLocal(null);
      setView('text');
    }
  }, [highlight?.nonce, highlight?.term]);

  const active = local ?? (highlight && (!highlight.signalId || highlight.signalId === signalId) ? highlight : null);
  const text = q.data?.extractedText ?? '';
  const segments = useMemo(() => highlightSegments(text, active?.term), [text, active?.term]);
  const found = segments.some((x) => x.match);

  useEffect(() => {
    if (view === 'text' && found) markRef.current?.scrollIntoView?.({ block: 'center', behavior: 'smooth' });
  }, [view, found, active?.nonce, active?.term]);

  if (q.isLoading) return <Text className={s.muted}>{t('docs.loadingSource')}</Text>;
  if (q.error || !q.data)
    return (
      <MessageBar intent="error">
        <MessageBarBody>{documentError(q.error ?? new Error(t('docs.sourceNotFound')))}</MessageBarBody>
      </MessageBar>
    );
  const src = q.data;
  const method = src.extractionMethod ?? undefined;

  const download = async () => {
    setDlError(null);
    setDlBusy(true);
    try {
      saveBlob(await api.getSignalDocument(signalId, true));
    } catch (e) {
      setDlError(new Error(documentError(e)));
    } finally {
      setDlBusy(false);
    }
  };

  return (
    <div className={s.sectionGap} aria-label={t('docs.sourceDocument', { id: signalId })}>
      <div className={s.row} style={{ justifyContent: 'space-between' }}>
        <div className={s.row}>
          <Text weight="semibold">{src.hasDocument ? `📄 ${src.fileName ?? t('docs.document')}` : t('docs.structuredSignal')}</Text>
          {src.contentType && <Text size={200} className={s.muted}>{src.contentType}</Text>}
          {src.sizeBytes ? <Text size={200} className={s.muted}>{fmtBytes(src.sizeBytes)}</Text> : null}
          {method && (
            <Badge appearance="tint" color="brand" title={extractionMethodName(method)}>
              {t('pipeline.extraction', { method })}
            </Badge>
          )}
        </div>
        {src.hasDocument && (
          <Button size="small" onClick={download} disabled={dlBusy}>
            {t('docs.downloadOriginal')}
          </Button>
        )}
      </div>
      {src.sha256 && (
        <Text size={100} className={s.mono} title={t('docs.sha256Title')}>
          SHA-256 {src.sha256}
        </Text>
      )}
      <ErrorBar error={dlError} title={t('docs.downloadFailed')} />
      <TabList size="small" selectedValue={view} onTabSelect={(_, d) => setView(d.value as 'original' | 'text')} aria-label={t('docs.viewAria')}>
        <Tab value="original">{t('docs.tabOriginal')}</Tab>
        <Tab value="text">{t('docs.tabText')}</Tab>
      </TabList>
      {view === 'original' ? (
        <OriginalView src={src} />
      ) : (
        <div className={s.sectionGap}>
          {active?.term && !found && (
            <MessageBar intent="warning">
              <MessageBarBody>{t('docs.passageNotFound', { term: active.term.slice(0, 80) })}</MessageBarBody>
            </MessageBar>
          )}
          {text ? (
            <pre className={s.pre} aria-label={t('docs.extractedText')} data-testid="extracted-text">
              {segments.map((seg, i) =>
                seg.match ? (
                  <mark key={i} ref={markRef} style={{ background: '#FBD9C4', color: 'inherit', padding: '0 1px' }}>
                    {seg.text}
                  </mark>
                ) : (
                  <span key={i}>{seg.text}</span>
                ),
              )}
            </pre>
          ) : (
            <Text className={s.muted}>{t('docs.noExtractedText')}</Text>
          )}
          {(src.extractedFields?.length ?? 0) > 0 && (
            <Table size="small" aria-label={t('docs.fieldsAria')}>
              <TableHeader>
                <TableRow>
                  <TableHeaderCell>{t('docs.field')}</TableHeaderCell>
                  <TableHeaderCell>{t('docs.value')}</TableHeaderCell>
                  <TableHeaderCell>{t('docs.confidence')}</TableHeaderCell>
                  <TableHeaderCell>{t('docs.evidence')}</TableHeaderCell>
                </TableRow>
              </TableHeader>
              <TableBody>
                {src.extractedFields!.map((f) => (
                  <TableRow key={f.field}>
                    <TableCell>{f.field}</TableCell>
                    <TableCell>{fmtValue(f.value)}</TableCell>
                    <TableCell>{typeof f.confidence === 'number' ? <ConfidenceBar value={f.confidence} /> : '–'}</TableCell>
                    <TableCell>
                      {f.quote ? (
                        <Button
                          size="small"
                          appearance="transparent"
                          title={t('docs.highlight')}
                          onClick={() => setLocal({ term: f.quote!, signalId, nonce: Date.now() })}
                          style={{ textAlign: 'left', fontStyle: 'italic', minWidth: 0 }}
                        >
                          „{f.quote}“
                        </Button>
                      ) : (
                        '–'
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </div>
      )}
    </div>
  );
}

/** Quelldokument(e) eines Falls mit Signal-Auswahl. */
export function CaseSourceViewer({ c, highlight }: { c: Pick<CaseDetail, 'signals'>; highlight?: HighlightRequest | null }) {
  const s = useUi();
  const { t } = useTranslation('case');
  const signals = c.signals ?? [];
  const [sel, setSel] = useState<string>(signals[0]?.id ?? '');
  useEffect(() => {
    if (highlight?.signalId && signals.some((x) => x.id === highlight.signalId)) setSel(highlight.signalId);
  }, [highlight?.signalId, highlight?.nonce, signals]);
  if (!signals.length) return <Text className={s.muted}>{t('docs.noSignals')}</Text>;
  const current = signals.find((x) => x.id === sel) ?? signals[0];
  return (
    <div className={s.sectionGap}>
      {signals.length > 1 && (
        <Select aria-label={t('docs.selectSignal')} value={current.id} onChange={(_, d) => setSel(d.value)}>
          {signals.map((x) => (
            <option key={x.id} value={x.id}>
              {x.id} · {sourceLabel[x.sourceType] ?? x.sourceType} · {x.title}
            </option>
          ))}
        </Select>
      )}
      <SignalDocumentViewer key={current.id} signalId={current.id} highlight={highlight} />
    </div>
  );
}
