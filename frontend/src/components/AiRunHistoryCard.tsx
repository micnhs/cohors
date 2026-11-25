import { Badge, Card, Text, makeStyles, tokens } from '@fluentui/react-components';
import { useTranslation } from 'react-i18next';
import { tr } from '../i18n';
import type { AiRunVersion, CaseDetail, CriticalityCategory, HarmSeverity } from '../api/types';
import {
  aiRunKindLabel,
  aiRunStatusLabel,
  criticalityLabel,
  fmtDateTime,
  fmtValue,
  harmLabel,
  pipelineStepLabel,
  ruleCategoryLabel,
} from '../labels';
import { Section, useUi } from './ui';

const useStyles = makeStyles({
  current: { borderLeft: `4px solid ${tokens.colorBrandStroke1}` },
  before: { textDecoration: 'line-through', color: tokens.colorPaletteRedForeground1 },
  after: { color: tokens.colorPaletteGreenForeground1, fontWeight: tokens.fontWeightSemibold },
  diffList: { margin: '4px 0 0', paddingLeft: '1.2em' },
});

function resultSummary(v: AiRunVersion): string | null {
  const r = v.result;
  if (!r) return null;
  const parts: string[] = [];
  if (r.category) parts.push(tr('case:runs.category', { value: criticalityLabel[r.category as CriticalityCategory] ?? ruleCategoryLabel[r.category] ?? r.category }));
  else parts.push(tr('case:runs.category', { value: tr('case:runs.noAiCategory') }));
  if (r.deadlineDays !== undefined && r.deadlineDays !== null) parts.push(tr('case:runs.deadline', { days: r.deadlineDays }));
  if (r.severity) parts.push(tr('case:runs.severity', { value: harmLabel[r.severity as HarmSeverity] ?? r.severity }));
  if (r.failedAgents?.length) parts.push(tr('case:runs.failed', { agents: r.failedAgents.join(', ') }));
  return parts.join(' · ');
}

function statusColor(s: string) {
  return s === 'COMPLETED' ? 'success' : s === 'FAILED' ? 'danger' : 'brand';
}

/** „KI-Läufe (Versionen)“: Historie der KI-/Extraktionsläufe mit Diff gegenüber der Vorversion. */
export function AiRunHistoryCard({ c }: { c: CaseDetail }) {
  const s = useUi();
  const st = useStyles();
  const { t } = useTranslation('case');
  const history = (c.aiRunHistory ?? []).filter(Boolean);
  if (history.length === 0) return null;
  const currentVersion = history.some((v) => v.current) ? undefined : history[history.length - 1].version;
  const fieldLabel = (f: string) => c.caseFields?.[f]?.label || f;
  return (
    <Section title={t('runs.title')}>
      {[...history].reverse().map((v) => {
        const isCurrent = v.current ?? v.version === currentVersion;
        const summary = resultSummary(v);
        const diff = v.diff ?? [];
        return (
          <Card
            key={v.version}
            appearance="outline"
            className={isCurrent ? st.current : undefined}
            aria-label={t('runs.versionAria', { version: v.version })}
            data-current={isCurrent ? 'true' : 'false'}
          >
            <div className={s.row}>
              <Text weight="semibold">v{v.version}</Text>
              <Badge appearance="tint" color="informative">
                {aiRunKindLabel[v.kind] ?? v.kind}
              </Badge>
              {isCurrent && (
                <Badge appearance="filled" color="brand">
                  {t('runs.current')}
                </Badge>
              )}
              <Badge appearance="tint" color={statusColor(v.status)}>
                {aiRunStatusLabel[v.status] ?? v.status}
              </Badge>
              {v.reviewReset && (
                <Badge appearance="tint" color="warning">
                  {t('runs.reviewReset')}
                </Badge>
              )}
            </div>
            <Text size={200} className={s.muted}>
              {fmtDateTime(v.requestedAt)}
              {v.requestedBy ? ` · ${v.requestedBy}` : ''}
              {' · '}
              {v.fromStep ? t('runs.fromStep', { step: pipelineStepLabel[v.fromStep] ?? v.fromStep }) : t('runs.complete')}
            </Text>
            {v.justification && <Text>„{v.justification}“</Text>}
            {(v.humanAuthoritative?.length ?? 0) > 0 && (
              <Text size={200}>{t('runs.humanAuthoritative', { fields: v.humanAuthoritative!.map(fieldLabel).join(', ') })}</Text>
            )}
            {summary && <Text size={200}>{summary}</Text>}
            {diff.length > 0 && (
              <details>
                <summary>
                  <Text size={200}>{t('runs.diffSummary', { n: diff.length })}</Text>
                </summary>
                <ul className={st.diffList} aria-label={t('runs.diffAria', { version: v.version })}>
                  {diff.map((d) => (
                    <li key={d.field}>
                      <Text size={200}>
                        {d.label || d.field}: <span className={st.before}>{fmtValue(d.before)}</span> →{' '}
                        <span className={st.after}>{fmtValue(d.after)}</span>
                      </Text>
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </Card>
        );
      })}
    </Section>
  );
}
