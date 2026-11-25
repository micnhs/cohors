import { useMutation, useQuery } from '@tanstack/react-query';
import { Badge, Button, MessageBar, MessageBarBody, MessageBarTitle, Text, mergeClasses, tokens } from '@fluentui/react-components';
import { ShieldCheckmark20Regular } from '@fluentui/react-icons';
import { useTranslation } from 'react-i18next';
import { api } from '../api';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { fmtDateTime, fmtValue, roleLabel } from '../labels';
import { changeFieldLabel } from '../review';
import { DiffTable, ErrorBar, Loading, useUi } from './ui';

const actorColor = { AGENT: 'brand', HUMAN: 'success', SYSTEM: 'informative' } as const;

export function LedgerVerifyButton() {
  const { me } = useAuth();
  const s = useUi();
  const { t } = useTranslation('case');
  const m = useMutation({ mutationFn: () => api.verifyLedger() });
  if (!hasRole(me, 'Auditor', 'Admin')) return null;
  return (
    <div className={s.sectionGap}>
      <div className={s.row}>
        <Button icon={<ShieldCheckmark20Regular />} onClick={() => m.mutate()} disabled={m.isPending}>
          {t('audit.verify')}
        </Button>
      </div>
      <ErrorBar error={m.error} />
      {m.data && (
        <MessageBar intent={m.data.verified ? 'success' : 'error'}>
          <MessageBarBody>
            <MessageBarTitle>{m.data.verified ? t('audit.verified') : t('audit.violation')}</MessageBarTitle>
            {m.data.message} · {t('audit.method', { method: m.data.method })}
            {m.data.checkedEvents !== undefined && ` · ${t('audit.entries', { count: m.data.checkedEvents })}`} · {fmtDateTime(m.data.verifiedAt)}
          </MessageBarBody>
        </MessageBar>
      )}
    </div>
  );
}

/** Audit-Timeline je Fall: Ledger-Einträge, menschliche Diffs, KI vs. Mensch. */
export function AuditTimeline({ caseId }: { caseId: string }) {
  const s = useUi();
  const { t } = useTranslation('case');
  const q = useQuery({ queryKey: ['audit', caseId], queryFn: () => api.getCaseAudit(caseId) });
  return (
    <div className={s.sectionGap}>
      <LedgerVerifyButton />
      <ErrorBar error={q.error} />
      {q.isLoading && <Loading />}
      <ol aria-label={t('audit.timeline')} style={{ listStyle: 'none', padding: 0, margin: 0 }}>
        {(q.data ?? []).map((e) => (
          <li
            key={e.id}
            style={{
              borderLeft: `3px solid ${e.actorType === 'HUMAN' ? tokens.colorPaletteGreenBorder2 : e.actorType === 'AGENT' ? tokens.colorBrandStroke1 : tokens.colorNeutralStroke1}`,
              padding: '6px 12px',
              marginBottom: 8,
            }}
          >
            <div className={s.row}>
              <Text size={200} className={s.mono}>
                #{e.seq}
              </Text>
              <Text size={200}>{fmtDateTime(e.timestamp)}</Text>
              <Badge appearance="tint" color={actorColor[e.actorType]}>
                {t(`audit.actor.${e.actorType}`)}
              </Badge>
              <Text weight="semibold">{e.eventType}</Text>
              <Text>
                {e.actor}
                {e.role ? ` (${roleLabel[e.role]})` : ''}
              </Text>
            </div>
            {e.summary && <Text block>{e.summary}</Text>}
            {e.diff && e.diff.length > 0 && <DiffTable changes={e.diff} fieldLabel={changeFieldLabel} />}
            {e.aiVsHuman && e.aiVsHuman.length > 0 && (
              <Text size={200} className={s.muted} block>
                {t('audit.aiVsHuman')}: {e.aiVsHuman.map((x) => `${changeFieldLabel(x.field)}: ${fmtValue(x.ai)} → ${fmtValue(x.human)}`).join(' · ')}
              </Text>
            )}
            <Text size={100} className={mergeClasses(s.muted, s.mono)} block>
              hash {e.payloadHash.slice(0, 16)}… · prev {e.prevHash.slice(0, 16)}…
            </Text>
          </li>
        ))}
      </ol>
    </div>
  );
}
