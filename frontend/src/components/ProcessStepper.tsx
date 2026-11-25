import type { CSSProperties } from 'react';
import { Text, Tooltip, makeStyles, tokens } from '@fluentui/react-components';
import { useTranslation } from 'react-i18next';
import type { ProcessStep, ProcessStepStatus } from '../api/types';
import { fmtDateTime } from '../labels';

const useStyles = makeStyles({
  list: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: '6px 4px',
    listStyle: 'none',
    margin: 0,
    padding: '10px 12px',
    background: tokens.colorNeutralBackground1,
    border: `1px solid ${tokens.colorNeutralStroke2}`,
    borderRadius: tokens.borderRadiusLarge,
  },
  item: { display: 'flex', alignItems: 'center', gap: '6px', minWidth: 0 },
  dot: {
    width: '24px',
    height: '24px',
    borderRadius: '50%',
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontSize: '12px',
    fontWeight: 700,
    flexShrink: 0,
  },
  sep: { color: tokens.colorNeutralForeground4, margin: '0 4px' },
  text: { display: 'flex', flexDirection: 'column', lineHeight: '1.15' },
});

function dotStyle(st: ProcessStepStatus): CSSProperties {
  switch (st) {
    case 'done':
      return { background: tokens.colorPaletteGreenBackground3, color: '#fff' };
    case 'active':
      return { background: 'var(--cohors-accent, #C0612E)', color: '#fff', boxShadow: '0 0 0 3px rgba(192,97,46,0.25)' };
    case 'error':
      return { background: tokens.colorPaletteRedBackground3, color: '#fff' };
    case 'skipped':
      return { background: tokens.colorNeutralBackground5, color: tokens.colorNeutralForeground4 };
    default:
      return { background: tokens.colorNeutralBackground1, color: tokens.colorNeutralForeground3, border: `2px solid ${tokens.colorNeutralStroke1}` };
  }
}

const symbol = (st: ProcessStepStatus, i: number) => (st === 'done' ? '✓' : st === 'error' ? '!' : st === 'skipped' ? '–' : String(i + 1));

/** Horizontaler Prozess-Stepper (bricht auf kleinen Bildschirmen um). */
export function ProcessStepper({ steps }: { steps?: ProcessStep[] | null }) {
  const s = useStyles();
  const { t, i18n } = useTranslation('case');
  if (!steps?.length) return null;
  const en = !i18n.language?.startsWith('de');
  const loc = steps.map((st) => (en ? { ...st, label: st.labelEn || st.label, detail: st.detailEn ?? st.detail } : st));
  const statusText = (st: ProcessStepStatus) => t(`stepper.status.${st}`);
  return (
    <ol className={s.list} aria-label={t('stepper.aria')}>
      {loc.map((st, i) => {
        const sub = st.status === 'done' && (st.at || st.actor) ? [st.at ? fmtDateTime(st.at) : null, st.actor].filter(Boolean).join(' · ') : st.detail ?? null;
        const tip = [st.label, statusText(st.status), st.at ? fmtDateTime(st.at) : null, st.actor, st.detail].filter(Boolean).join(' · ');
        return (
          <li key={st.key} className={s.item} data-status={st.status} aria-current={st.status === 'active' ? 'step' : undefined}>
            {i > 0 && (
              <span className={s.sep} aria-hidden>
                ›
              </span>
            )}
            <Tooltip content={tip} relationship="description">
              <span className={s.dot} style={dotStyle(st.status)} aria-label={`${st.label}: ${statusText(st.status)}`}>
                {symbol(st.status, i)}
              </span>
            </Tooltip>
            <span className={s.text} style={st.status === 'skipped' ? { opacity: 0.55 } : undefined}>
              <Text
                size={200}
                weight={st.status === 'active' ? 'semibold' : 'regular'}
                style={{
                  color: st.status === 'error' ? tokens.colorPaletteRedForeground1 : st.status === 'open' || st.status === 'skipped' ? tokens.colorNeutralForeground3 : undefined,
                  textDecoration: st.status === 'skipped' ? 'line-through' : undefined,
                }}
              >
                {st.label}
              </Text>
              {sub && (
                <Text size={100} style={{ color: tokens.colorNeutralForeground3 }}>
                  {sub}
                </Text>
              )}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
