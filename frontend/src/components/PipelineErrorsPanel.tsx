import { currentLang } from '../i18n';
import type { ReactNode } from 'react';
import {
  Badge,
  Card,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  Text,
  makeStyles,
  tokens,
  type BadgeProps,
} from '@fluentui/react-components';
import { useTranslation } from 'react-i18next';
import type { PipelineError, PipelineRun, SignalProcessingError } from '../api/types';
import { extractionMethodLabel, fmtDateTime, pipelineErrorTypeLabel, pipelineStatusLabel, pipelineStepLabel } from '../labels';
import { useUi } from './ui';

const useStyles = makeStyles({
  error: { borderLeft: `4px solid ${tokens.colorPaletteRedBorder2}` },
  recommendation: {
    fontWeight: tokens.fontWeightSemibold,
    color: tokens.colorPaletteDarkOrangeForeground1,
  },
  errorBox: { display: 'flex', flexDirection: 'column', gap: '4px', marginTop: '4px' },
  tech: {
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    whiteSpace: 'pre-wrap',
    wordBreak: 'break-word',
    background: tokens.colorNeutralBackground3,
    padding: '8px',
    borderRadius: tokens.borderRadiusMedium,
    margin: '4px 0 0',
    maxHeight: '240px',
    overflow: 'auto',
  },
});

/** Einheitliche Zeile für Pipeline-Läufe (Fall) und Verarbeitungsfehler (Signal). */
export interface PipelineRow {
  step: string;
  label?: string | null;
  status: string;
  at?: string | null;
  model?: string | null;
  reasoningEffort?: string | null;
  method?: string | null;
  runVersion?: number | null;
  error?: PipelineError | null;
}

const STATUS_COLOR: Record<string, BadgeProps['color']> = {
  OK: 'success',
  FAILED: 'danger',
  SKIPPED: 'subtle',
  NOT_RUN: 'informative',
  RUNNING: 'brand',
  MANUAL: 'warning',
};

export const isErrorRow = (r: Pick<PipelineRow, 'status' | 'error'>) => r.status === 'FAILED' || r.status === 'MANUAL';

export function rowsFromRuns(runs: PipelineRun[] | null | undefined): PipelineRow[] {
  return (runs ?? []).filter(Boolean).map((r) => ({
    step: String(r.step ?? ''),
    label: r.label,
    status: String(r.status ?? 'NOT_RUN'),
    at: r.at,
    model: r.model,
    reasoningEffort: r.reasoningEffort,
    method: r.method,
    runVersion: r.runVersion,
    error: r.error ?? null,
  }));
}

export function rowsFromSignalErrors(errors: SignalProcessingError[] | null | undefined): PipelineRow[] {
  return (errors ?? []).filter(Boolean).map((e) => {
    const { step, at, status, runVersion, ...error } = e;
    return {
      step: String(step ?? ''),
      status: String(status ?? (e.type === 'NO_TEXT_LAYER' ? 'MANUAL' : 'FAILED')),
      at,
      runVersion,
      error: error as PipelineError,
    };
  });
}

export function PipelineStatusBadge({ status }: { status: string }) {
  return (
    <Badge appearance="tint" color={STATUS_COLOR[status] ?? 'informative'} title={status}>
      {pipelineStatusLabel[status] ?? status}
    </Badge>
  );
}

function ErrorDetails({ e }: { e: PipelineError }) {
  const s = useUi();
  const st = useStyles();
  const { t } = useTranslation('case');
  const en = currentLang() === 'en';
  const typeLabel = pipelineErrorTypeLabel[e.type] || (en ? e.typeLabelEn : e.typeLabel) || e.typeLabel || e.type;
  const message = (en ? e.messageEn : e.messageDe) || e.messageDe;
  const recommendation = (en ? e.recommendationEn : e.recommendationDe) || e.recommendationDe;
  return (
    <div className={st.errorBox} data-testid="pipeline-error">
      <Text weight="semibold">
        {typeLabel}
        {e.field ? ` · ${t('pipeline.missingField', { field: e.field })}` : ''}
      </Text>
      {message && <Text>{message}</Text>}
      {recommendation && (
        <Text className={st.recommendation}>
          <strong>{t('pipeline.recommendation')}</strong> {recommendation}
        </Text>
      )}
      {e.technical && (
        <details>
          <summary>
            <Text size={200} className={s.muted}>
              {t('pipeline.technical')}
            </Text>
          </summary>
          <pre className={st.tech}>{e.technical}</pre>
        </details>
      )}
    </div>
  );
}

function RowsTable({ rows, showMeta }: { rows: PipelineRow[]; showMeta: boolean }) {
  const s = useUi();
  const { t } = useTranslation('case');
  return (
    <Table size="small" aria-label={t('pipeline.aria')}>
      <TableHeader>
        <TableRow>
          <TableHeaderCell style={{ width: '20%' }}>{t('pipeline.step')}</TableHeaderCell>
          <TableHeaderCell style={{ width: 130 }}>{t('pipeline.status')}</TableHeaderCell>
          <TableHeaderCell style={{ width: 150 }}>{t('pipeline.at')}</TableHeaderCell>
          {showMeta && <TableHeaderCell>{t('pipeline.modelMethod')}</TableHeaderCell>}
          <TableHeaderCell style={{ width: 70 }}>{t('pipeline.run')}</TableHeaderCell>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((r, i) => {
          const model = [r.model, r.reasoningEffort ? t('pipeline.reasoning', { effort: r.reasoningEffort }) : null].filter(Boolean).join(' · ');
          const method = r.method ? t('pipeline.extraction', { method: extractionMethodLabel[r.method] ?? r.method }) : '';
          return (
            <TableRow key={`${r.step}-${i}`} data-status={r.status}>
              <TableCell>
                <Text weight="semibold">{r.label || pipelineStepLabel[r.step] || r.step || '–'}</Text>
                {isErrorRow(r) && r.error && <ErrorDetails e={r.error} />}
              </TableCell>
              <TableCell>
                <PipelineStatusBadge status={r.status} />
              </TableCell>
              <TableCell>{fmtDateTime(r.at)}</TableCell>
              {showMeta && (
                <TableCell>
                  <Text size={200}>{[model, method].filter(Boolean).join(' · ') || '–'}</Text>
                </TableCell>
              )}
              <TableCell>
                <Text size={200} className={s.muted}>
                  {r.runVersion ? `v${r.runVersion}` : '–'}
                </Text>
              </TableCell>
            </TableRow>
          );
        })}
      </TableBody>
    </Table>
  );
}

/**
 * „Fehlerdetails“: je Pipeline-Schritt Status, Zeitpunkt, Modell, Methode und Run-Version.
 * Immer sichtbar (kompakt); bei Fehlern aufgeklappt und hervorgehoben.
 */
export function PipelineErrorsPanel({
  rows,
  title: titleProp,
  actions,
  emptyText: emptyTextProp,
  showMeta = true,
}: {
  rows: PipelineRow[];
  title?: string;
  actions?: ReactNode;
  emptyText?: string;
  showMeta?: boolean;
}) {
  const s = useUi();
  const st = useStyles();
  const { t } = useTranslation('case');
  const title = titleProp ?? t('pipeline.title');
  const emptyText = emptyTextProp ?? t('pipeline.empty');
  const errors = rows.filter(isErrorRow);
  const hasError = errors.length > 0;
  const okCount = rows.filter((r) => r.status === 'OK').length;
  return (
    <Card
      className={hasError ? st.error : undefined}
      role="region"
      aria-label={title}
      data-has-error={hasError ? 'true' : 'false'}
    >
      <div className={s.row} style={{ justifyContent: 'space-between' }}>
        <span className={s.row}>
          <Text as="h2" className={s.cardTitle}>
            {title}
          </Text>
          {hasError ? (
            <Badge appearance="filled" color="danger">
              {t('pipeline.problems', { count: errors.length })}
            </Badge>
          ) : rows.length > 0 ? (
            <Badge appearance="tint" color="success">
              {t('pipeline.noErrors')}
            </Badge>
          ) : null}
        </span>
      </div>
      {rows.length === 0 ? (
        <Text size={200} className={s.muted}>
          {emptyText}
        </Text>
      ) : hasError ? (
        <RowsTable rows={rows} showMeta={showMeta} />
      ) : (
        <details>
          <summary>
            <Text size={200} className={s.muted}>
              {t('pipeline.okSummary', { ok: okCount, total: rows.length })}
            </Text>
          </summary>
          <RowsTable rows={rows} showMeta={showMeta} />
        </details>
      )}
      {actions}
    </Card>
  );
}
