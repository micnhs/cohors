import { useEffect, useState, type ReactNode } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import {
  Badge,
  Card,
  MessageBar,
  MessageBarBody,
  MessageBarTitle,
  ProgressBar,
  Spinner,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  Text,
  Title3,
  makeStyles,
  tokens,
  type BadgeProps,
} from '@fluentui/react-components';
import type { AckCode, AgentProvenance, CaseStatus, CriticalityCategory, Deadline, FieldChange } from '../api/types';
import { useTranslation } from 'react-i18next';
import { errorMessage } from '../api/errors';
import { tr } from '../i18n';
import { criticalityShort, deadlineTypeLabel, fmtDateTime, fmtDiffValue, label, statusLabel } from '../labels';

export const useUi = makeStyles({
  page: { display: 'flex', flexDirection: 'column', gap: '16px', maxWidth: '1500px' },
  row: { display: 'flex', gap: '12px', alignItems: 'center', flexWrap: 'wrap' },
  grid2: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(420px, 1fr))', gap: '16px' },
  grid4: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '12px' },
  kv: { display: 'grid', gridTemplateColumns: 'max-content 1fr', columnGap: '16px', rowGap: '6px' },
  muted: { color: tokens.colorNeutralForeground3 },
  citeList: { margin: '4px 0 0', paddingLeft: '1.2em' },
  mono: { fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase200, wordBreak: 'break-all' },
  pre: {
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    whiteSpace: 'pre-wrap',
    background: tokens.colorNeutralBackground3,
    padding: '12px',
    borderRadius: tokens.borderRadiusMedium,
    maxHeight: '480px',
    overflow: 'auto',
    margin: 0,
  },
  link: { color: tokens.colorBrandForeground1, textDecoration: 'none', ':hover': { textDecoration: 'underline' } },
  cardTitle: { fontWeight: tokens.fontWeightSemibold, fontSize: tokens.fontSizeBase400 },
  sectionGap: { display: 'flex', flexDirection: 'column', gap: '10px' },
});

export function AppLink({ to, children }: { to: string; children: ReactNode }) {
  const s = useUi();
  return (
    <RouterLink className={s.link} to={to}>
      {children}
    </RouterLink>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  const s = useUi();
  return (
    <div className={s.row} style={{ justifyContent: 'space-between' }}>
      <div>
        <Title3 as="h1">{title}</Title3>
        {subtitle && (
          <div>
            <Text className={s.muted}>{subtitle}</Text>
          </div>
        )}
      </div>
      {actions && <div className={s.row}>{actions}</div>}
    </div>
  );
}

export function Section({ title, children, actions }: { title: ReactNode; children: ReactNode; actions?: ReactNode }) {
  const s = useUi();
  return (
    <Card>
      <div className={s.row} style={{ justifyContent: 'space-between' }}>
        <Text as="h2" className={s.cardTitle}>
          {title}
        </Text>
        {actions}
      </div>
      <div className={s.sectionGap}>{children}</div>
    </Card>
  );
}

export function KeyValues({ items }: { items: [ReactNode, ReactNode][] }) {
  const s = useUi();
  return (
    <div className={s.kv}>
      {items.map(([k, v], i) => (
        <div key={i} style={{ display: 'contents' }}>
          <Text className={s.muted}>{k}</Text>
          <Text>{v}</Text>
        </div>
      ))}
    </div>
  );
}

export function Loading({ label: l }: { label?: string }) {
  const { t } = useTranslation('case');
  return <Spinner size="small" label={l ?? t('ui.loading')} />;
}

export function ErrorBar({ error, title }: { error: unknown; title?: string }) {
  const { t } = useTranslation('case');
  if (!error) return null;
  const msg = errorMessage(error);
  return (
    <MessageBar intent="error">
      <MessageBarBody>
        <MessageBarTitle>{title ?? t('ui.error')}</MessageBarTitle>
        {msg}
      </MessageBarBody>
    </MessageBar>
  );
}

const statusColor: Record<CaseStatus, BadgeProps['color']> = {
  RECEIVED: 'informative',
  TRIAGED: 'informative',
  AI_ASSESSED: 'informative',
  AI_FAILED: 'danger',
  MEDICAL_REVIEW: 'brand',
  DEFERRED: 'subtle',
  INFO_REQUESTED: 'warning',
  RA_REVIEW: 'brand',
  CLOSED_NOT_REPORTABLE: 'subtle',
  REPORT_DRAFTED: 'important',
  SUBMISSION_APPROVED: 'important',
  SUBMITTED: 'warning',
  ACKNOWLEDGED: 'success',
  SUBMISSION_FAILED: 'danger',
  CLOSED: 'success',
};

export function StatusBadge({ status }: { status: CaseStatus }) {
  return (
    <Badge appearance="tint" color={statusColor[status] ?? 'informative'}>
      {label(statusLabel, status)}
    </Badge>
  );
}

const critColor: Record<CriticalityCategory, BadgeProps['color']> = {
  SPHT: 'danger',
  DEATH_OR_SERIOUS_DETERIORATION: 'severe',
  SERIOUS_INCIDENT: 'warning',
  NON_SERIOUS: 'informative',
  NOT_AN_INCIDENT: 'subtle',
};

export function CriticalityBadge({ category }: { category?: CriticalityCategory | null }) {
  if (!category) return <Text>–</Text>;
  return (
    <Badge appearance="filled" color={critColor[category]}>
      {criticalityShort[category]}
    </Badge>
  );
}

export function AckBadge({ code }: { code?: AckCode | null }) {
  const { t } = useTranslation('case');
  if (!code) return <Badge appearance="outline">{t('ui.ackPending')}</Badge>;
  const c: BadgeProps['color'] = code === 'SUCCESS' ? 'success' : code === 'WARNING' ? 'warning' : 'danger';
  return (
    <Badge appearance="filled" color={c}>
      {code}
    </Badge>
  );
}

/** Aktualisiert die Anzeige jede Minute (Countdown). */
export function useNow(intervalMs = 60_000) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), intervalMs);
    return () => clearInterval(t);
  }, [intervalMs]);
  return now;
}

export function formatRemaining(ms: number): string {
  const neg = ms < 0;
  const abs = Math.abs(ms);
  const d = Math.floor(abs / 86_400_000);
  const h = Math.floor((abs % 86_400_000) / 3_600_000);
  const m = Math.floor((abs % 3_600_000) / 60_000);
  const txt = d > 0 ? tr('case:ui.remaining.days', { d, h }) : h > 0 ? tr('case:ui.remaining.hours', { h, m }) : tr('case:ui.remaining.minutes', { m });
  return neg ? tr('case:ui.remaining.overdue', { txt }) : tr('case:ui.remaining.left', { txt });
}

export function deadlineConsumedPct(d: Pick<Deadline, 'startDate' | 'dueDate'>, now = Date.now()): number {
  const s = new Date(d.startDate).getTime();
  const e = new Date(d.dueDate).getTime();
  return Math.max(0, Math.round(((now - s) / Math.max(1, e - s)) * 100));
}

export function escalationFor(pct: number): 0 | 1 | 2 | 3 {
  return pct >= 90 ? 3 : pct >= 75 ? 2 : pct >= 50 ? 1 : 0;
}

export function DeadlineBadge({ deadline, showType }: { deadline?: Deadline | null; showType?: boolean }) {
  const now = useNow();
  const { t } = useTranslation('case');
  if (!deadline) return <Text>–</Text>;
  if (deadline.status === 'MET') return <Badge appearance="tint" color="success">{t('ui.deadlineMet')}</Badge>;
  const remaining = new Date(deadline.dueDate).getTime() - now;
  const pct = deadlineConsumedPct(deadline, now);
  const color: BadgeProps['color'] = remaining < 0 ? 'danger' : pct >= 90 ? 'danger' : pct >= 75 ? 'severe' : pct >= 50 ? 'warning' : 'success';
  return (
    <Badge appearance="filled" color={color} title={t('ui.deadlineTitle', { due: fmtDateTime(deadline.dueDate), pct })}>
      {showType ? `${deadlineTypeLabel[deadline.type] ?? deadline.type}: ` : ''}
      {formatRemaining(remaining)}
    </Badge>
  );
}

export function ConfidenceBar({ value }: { value: number }) {
  const { t } = useTranslation('case');
  const pct = Math.round(value * 100);
  const color = value >= 0.85 ? 'success' : value >= 0.6 ? 'warning' : 'error';
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 140 }}>
      <ProgressBar value={value} max={1} color={color} thickness="large" style={{ width: 90 }} aria-label={t('ui.confidence', { pct })} />
      <Text size={200}>{pct} %</Text>
    </div>
  );
}

export function ProvenanceCard({ p, title }: { p?: AgentProvenance | null; title?: string }) {
  const s = useUi();
  const { t } = useTranslation('case');
  if (!p) return null;
  return (
    <Card appearance="outline">
      <Text weight="semibold">{title ?? p.agentName}</Text>
      <KeyValues
        items={[
          [t('ui.prov.agent'), `${p.agentName} v${p.agentVersion}`],
          [t('ui.prov.model'), `${p.model}${p.modelVersion ? ` (${p.modelVersion})` : ''}`],
          [t('ui.prov.promptHash'), <span className={s.mono}>{p.promptHash}</span>],
          ...(p.rulesetVersion ? ([[t('ui.prov.ruleset'), p.rulesetVersion]] as [string, string][]) : []),
          ...(p.kbSnapshot ? ([[t('ui.prov.kb'), p.kbSnapshot]] as [string, string][]) : []),
          ...(p.outputLanguage ? ([[t('ui.prov.outputLanguage'), p.outputLanguage.toUpperCase()]] as [string, string][]) : []),
          [t('ui.prov.traceId'), <span className={s.mono}>{p.traceId}</span>],
          [t('ui.prov.runAt'), fmtDateTime(p.runAt)],
        ]}
      />
      {p.citations && p.citations.length > 0 && (
        <div>
          <Text weight="semibold" size={200}>
            {t('ui.prov.citations')}
          </Text>
          <ul style={{ margin: '4px 0 0 0', paddingLeft: 18 }}>
            {p.citations.map((c, i) => (
              <li key={i}>
                <Text size={200}>
                  <b>{c.source}</b> – {c.reference}
                  {c.excerpt ? ` „${c.excerpt}“` : ''}
                </Text>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}

/** Zeilen-Diff (LCS) für lange Texte wie die medizinisch-technische Begründung. */
export function lineDiff(before: string, after: string): { op: ' ' | '-' | '+'; line: string }[] {
  const a = before.split('\n');
  const b = after.split('\n');
  const n = a.length;
  const m = b.length;
  const dp: number[][] = Array.from({ length: n + 1 }, () => new Array<number>(m + 1).fill(0));
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
  const out: { op: ' ' | '-' | '+'; line: string }[] = [];
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) {
      out.push({ op: ' ', line: a[i] });
      i++;
      j++;
    } else if (dp[i + 1][j] >= dp[i][j + 1]) out.push({ op: '-', line: a[i++] });
    else out.push({ op: '+', line: b[j++] });
  }
  while (i < n) out.push({ op: '-', line: a[i++] });
  while (j < m) out.push({ op: '+', line: b[j++] });
  return out;
}

const isLongText = (v: unknown) => typeof v === 'string' && (v.includes('\n') || v.length > 160);

export function TextDiff({ before, after }: { before: string; after: string }) {
  const { t } = useTranslation('case');
  const lines = lineDiff(before, after);
  return (
    <div
      aria-label={t('ui.textChanges')}
      style={{ fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase200, whiteSpace: 'pre-wrap', maxHeight: 360, overflow: 'auto' }}
    >
      {lines.map((l, k) => (
        <div
          key={k}
          data-op={l.op}
          style={
            l.op === '-'
              ? { background: tokens.colorPaletteRedBackground1, color: tokens.colorPaletteRedForeground1, textDecoration: 'line-through' }
              : l.op === '+'
                ? { background: tokens.colorPaletteGreenBackground1, color: tokens.colorPaletteGreenForeground1, fontWeight: 600 }
                : { color: tokens.colorNeutralForeground3 }
          }
        >
          {l.op === ' ' ? '  ' : `${l.op} `}
          {l.line || ' '}
        </div>
      ))}
    </div>
  );
}

export function DiffTable({ changes, fieldLabel }: { changes: FieldChange[]; fieldLabel?: (f: string) => string }) {
  const { t } = useTranslation('case');
  if (!changes.length) return null;
  return (
    <Table size="small" aria-label={t('ui.diff.aria')}>
      <TableHeader>
        <TableRow>
          <TableHeaderCell>{t('ui.diff.field')}</TableHeaderCell>
          <TableHeaderCell>{t('ui.diff.before')}</TableHeaderCell>
          <TableHeaderCell>{t('ui.diff.after')}</TableHeaderCell>
        </TableRow>
      </TableHeader>
      <TableBody>
        {changes.map((c) => (
          <TableRow key={c.field}>
            <TableCell>{fieldLabel ? fieldLabel(c.field) : c.field}</TableCell>
            {isLongText(c.before) || isLongText(c.after) ? (
              <TableCell colSpan={2}>
                <TextDiff before={String(c.before ?? '')} after={String(c.after ?? '')} />
              </TableCell>
            ) : (
              <>
                <TableCell>
                  <span style={{ textDecoration: 'line-through', color: tokens.colorPaletteRedForeground1 }}>{fmtDiffValue(c.before)}</span>
                </TableCell>
                <TableCell>
                  <span style={{ color: tokens.colorPaletteGreenForeground1, fontWeight: 600 }}>{fmtDiffValue(c.after)}</span>
                </TableCell>
              </>
            )}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

export function KpiCard({ label: l, value, hint, intent }: { label: string; value: ReactNode; hint?: ReactNode; intent?: 'danger' | 'warning' | 'ok' }) {
  const s = useUi();
  const color =
    intent === 'danger' ? tokens.colorPaletteRedForeground1 : intent === 'warning' ? tokens.colorPaletteDarkOrangeForeground1 : tokens.colorNeutralForeground1;
  return (
    <Card>
      <Text className={s.muted} size={200}>
        {l}
      </Text>
      <Text size={800} weight="semibold" style={{ color }}>
        {value}
      </Text>
      {hint && (
        <Text size={200} className={s.muted}>
          {hint}
        </Text>
      )}
    </Card>
  );
}
