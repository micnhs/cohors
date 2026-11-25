import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import {
  Badge,
  Button,
  Checkbox,
  Field,
  Input,
  MessageBar,
  MessageBarBody,
  Select,
  Text,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { api } from '../api';
import type { LinkType, SearchHit, SearchKind, SearchParams } from '../api/types';
import { JURISDICTIONS, SEARCH_KINDS, SEARCH_SOURCES } from '../api/types';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { LinkTypeSelect, searchKindLabel } from '../components/CaseLinksCard';
import { SignalDocumentViewer } from '../components/DocumentViewer';
import { JustificationDialog } from '../components/JustificationDialog';
import { PiiText } from '../components/PiiText';
import { AppLink, ErrorBar, KeyValues, Loading, PageHeader, Section, useUi } from '../components/ui';
import { linkTargetFor } from '../docUtils';
import { familyLabel, fmtDate, jurisdictionLabel, sourceLabel } from '../labels';
import { tr } from '../i18n';

const useStyles = makeStyles({
  layout: {
    display: 'grid',
    gridTemplateColumns: 'minmax(320px, 2fr) minmax(360px, 3fr)',
    gap: '16px',
    alignItems: 'start',
    '@media (max-width: 1100px)': { gridTemplateColumns: '1fr' },
  },
  filters: { display: 'flex', flexWrap: 'wrap', gap: '12px', alignItems: 'flex-end' },
  filterField: { minWidth: '160px' },
  hit: {
    display: 'flex',
    flexDirection: 'column',
    gap: '4px',
    textAlign: 'left',
    width: '100%',
    padding: '10px 12px',
    border: `1px solid ${tokens.colorNeutralStroke2}`,
    borderRadius: tokens.borderRadiusMedium,
    background: tokens.colorNeutralBackground1,
    cursor: 'pointer',
    font: 'inherit',
    color: 'inherit',
    ':hover': { background: tokens.colorNeutralBackground1Hover },
  },
  hitActive: { border: `2px solid ${tokens.colorBrandStroke1}` },
  hitHead: { display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' },
  list: { display: 'flex', flexDirection: 'column', gap: '8px', listStyle: 'none', margin: 0, padding: 0 },
});

const sourceText = (src?: string | null) =>
  !src
    ? '–'
    : (sourceLabel as Record<string, string>)[src] ??
      ({ KB_LITERATURE: tr('pages:knowledge.kbLiterature'), KB_REGULATORY: tr('pages:knowledge.kbRegulatory'), KB_PRODUCT: tr('pages:knowledge.kbProduct') } as Record<string, string>)[src] ??
      src;

const kindColor: Record<string, 'brand' | 'informative' | 'success' | 'warning'> = {
  SIGNAL: 'informative',
  CASE: 'brand',
  DOCUMENT: 'success',
  KB: 'warning',
};

export function KindBadge({ kind }: { kind: string }) {
  return (
    <Badge appearance="tint" color={kindColor[kind] ?? 'informative'}>
      {searchKindLabel[kind] ?? kind}
    </Badge>
  );
}

function hitMeta(h: SearchHit): string {
  return [
    h.deviceFamily ? ((familyLabel as Record<string, string>)[h.deviceFamily] ?? h.deviceFamily) : null,
    h.lot ? tr('pages:knowledge.lotValue', { lot: h.lot }) : null,
    h.source ? sourceText(h.source) : null,
    h.jurisdiction,
    h.date ? fmtDate(h.date) : null,
    h.caseReference,
    h.reference,
  ]
    .filter(Boolean)
    .join(' · ');
}

function LinkToCaseButton({ hit }: { hit: SearchHit }) {
  const { t } = useTranslation('pages');
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [caseId, setCaseId] = useState('');
  const [linkType, setLinkType] = useState<LinkType>(hit.kind === 'KB' || hit.kind === 'DOCUMENT' ? 'LITERATURE_FSN' : 'RELATED');
  const [done, setDone] = useState<string | null>(null);
  const cases = useQuery({ queryKey: ['cases', 'picker'], queryFn: () => api.listCases(), enabled: open });
  const target = linkTargetFor(hit);
  const options = (cases.data ?? []).filter((c) => !(target.targetType === 'CASE' && c.id === target.targetId));
  const m = useMutation({
    mutationFn: (justification: string) => api.createCaseLink(caseId, { ...target, linkType, justification }),
    onSuccess: () => {
      const ref = cases.data?.find((c) => c.id === caseId)?.reference ?? caseId;
      setDone(ref);
      setOpen(false);
      qc.invalidateQueries({ queryKey: ['case', caseId] });
      qc.invalidateQueries({ queryKey: ['case-links', caseId] });
    },
  });
  return (
    <>
      <Button appearance="primary" onClick={() => { setDone(null); m.reset(); setOpen(true); }}>
        {t('knowledge.linkToCase')}
      </Button>
      {done && (
        <MessageBar intent="success">
          <MessageBarBody>{t('knowledge.linkCreated', { ref: done })}</MessageBarBody>
        </MessageBar>
      )}
      <JustificationDialog
        open={open}
        title={t('knowledge.linkToCase')}
        description={<>{t('knowledge.linkDialogDesc', { title: hit.title })}</>}
        confirmLabel={t('knowledge.linkConfirm')}
        busy={m.isPending}
        error={m.error}
        extraValid={!!caseId}
        onClose={() => setOpen(false)}
        onConfirm={(j) => m.mutate(j)}
      >
        <Field label={t('shared.case')} required>
          <Select aria-label={t('knowledge.selectCaseAria')} value={caseId} onChange={(_, d) => setCaseId(d.value)}>
            <option value="">{cases.isLoading ? t('knowledge.casesLoading') : t('knowledge.chooseCase')}</option>
            {options.map((c) => (
              <option key={c.id} value={c.id}>
                {c.reference} – {c.title}
              </option>
            ))}
          </Select>
        </Field>
        <LinkTypeSelect value={linkType} onChange={setLinkType} />
      </JustificationDialog>
    </>
  );
}

function HitDetail({ hit }: { hit: SearchHit }) {
  const ui = useUi();
  const { t } = useTranslation('pages');
  const { me } = useAuth();
  const canLink = (['MedicalReviewer', 'RAReviewer', 'PRRC', 'Admin'] as const).some((r) => hasRole(me, r));
  const q = useQuery({ queryKey: ['knowledge-item', hit.kind, hit.id], queryFn: () => api.getKnowledgeItem(hit.kind, hit.id) });
  const item = q.data;
  const signalId = hit.kind === 'SIGNAL' ? (hit.signalId ?? hit.id) : hit.signalId;
  const meta = Object.entries(item?.metadata ?? {}).filter(([, v]) => v != null && v !== '');
  return (
    <Section
      title={
        <span style={{ display: 'inline-flex', gap: 8, alignItems: 'center' }}>
          <KindBadge kind={hit.kind} /> {hit.title}
        </span>
      }
      actions={canLink ? <LinkToCaseButton hit={hit} /> : undefined}
    >
      {q.isLoading && <Loading />}
      {q.error && <ErrorBar error={q.error} title={t('knowledge.loadError')} />}
      {item && (
        <>
          <KeyValues
            items={[
              [t('shared.source'), sourceText(item.source)],
              [t('knowledge.docType'), item.documentType ?? '–'],
              [t('shared.productFamily'), item.deviceFamily ? ((familyLabel as Record<string, string>)[item.deviceFamily] ?? item.deviceFamily) : '–'],
              [t('knowledge.udiLot'), [item.udiDi, item.lot].filter(Boolean).join(' / ') || '–'],
              [t('shared.jurisdiction'), item.jurisdiction ?? '–'],
              [t('knowledge.date'), item.date ? fmtDate(item.date) : '–'],
              [t('shared.reference'), item.reference ?? '–'],
              [t('shared.case'), item.caseId ? <AppLink to={`/cases/${item.caseId}`}>{item.caseReference ?? item.caseId}</AppLink> : '–'],
              [t('knowledge.pseudonymised'), item.piiMasked ? t('knowledge.yes') : t('knowledge.no')],
            ]}
          />
          <pre className={ui.pre} aria-label={t('knowledge.contentAria')}>
            <PiiText text={item.content || item.snippet} />
          </pre>
          {meta.length > 0 && (
            <KeyValues items={meta.map(([k, v]) => [k, typeof v === 'object' ? JSON.stringify(v) : String(v)])} />
          )}
        </>
      )}
      {signalId && (hit.hasDocument || item?.hasDocument || hit.kind === 'SIGNAL') && <SignalDocumentViewer signalId={signalId} />}
    </Section>
  );
}

export function KnowledgePage() {
  const s = useStyles();
  const ui = useUi();
  const { t } = useTranslation('pages');
  const [draft, setDraft] = useState<SearchParams>({ q: '', kinds: [...SEARCH_KINDS] });
  const [params, setParams] = useState<SearchParams>({ q: '', kinds: [...SEARCH_KINDS], limit: 50 });
  const [selected, setSelected] = useState<SearchHit | null>(null);
  const set = (patch: Partial<SearchParams>) => setDraft((d) => ({ ...d, ...patch }));
  const toggleKind = (k: SearchKind, on: boolean) =>
    set({ kinds: on ? [...(draft.kinds ?? []), k] : (draft.kinds ?? []).filter((x) => x !== k) });

  const clean = (p: SearchParams): SearchParams =>
    Object.fromEntries(Object.entries(p).filter(([, v]) => v !== '' && v != null)) as SearchParams;
  const q = useQuery({ queryKey: ['knowledge-search', params], queryFn: () => api.searchKnowledge(clean(params)) });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    setSelected(null);
    setParams({ ...draft, limit: 50 });
  };

  return (
    <div className={ui.page}>
      <PageHeader
        title={t('knowledge.title')}
        subtitle={t('knowledge.subtitle')}
        actions={
          q.data && (
            <Badge appearance="outline" color={q.data.semantic ? 'success' : 'informative'} title={t('knowledge.engineTitle', { engine: q.data.engine })}>
              {q.data.semantic ? t('knowledge.semantic') : t('knowledge.keyword')} · {q.data.engine}
            </Badge>
          )
        }
      />
      <Section title={t('knowledge.search')}>
        <form onSubmit={submit} className={ui.sectionGap} role="search">
          <div className={s.filters}>
            <Field label={t('knowledge.searchTerm')} style={{ flexGrow: 1, minWidth: 260 }}>
              <Input
                value={draft.q ?? ''}
                onChange={(_, d) => set({ q: d.value })}
                placeholder={t('knowledge.searchPlaceholder')}
                aria-label={t('knowledge.searchTerm')}
              />
            </Field>
            <Button type="submit" appearance="primary">
              {t('knowledge.submit')}
            </Button>
          </div>
          <div className={s.filters} role="group" aria-label={t('knowledge.kindsAria')}>
            {SEARCH_KINDS.map((k) => (
              <Checkbox
                key={k}
                label={searchKindLabel[k]}
                checked={(draft.kinds ?? []).includes(k)}
                onChange={(_, d) => toggleKind(k, !!d.checked)}
              />
            ))}
          </div>
          <div className={s.filters}>
            <Field label={t('shared.productFamily')} className={s.filterField}>
              <Select value={draft.deviceFamily ?? ''} onChange={(_, d) => set({ deviceFamily: d.value })}>
                <option value="">{t('shared.all')}</option>
                {Object.entries(familyLabel).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label={t('knowledge.lot')} className={s.filterField}>
              <Input value={draft.lot ?? ''} onChange={(_, d) => set({ lot: d.value })} />
            </Field>
            <Field label={t('shared.source')} className={s.filterField}>
              <Select value={draft.source ?? ''} onChange={(_, d) => set({ source: d.value })}>
                <option value="">{t('shared.all')}</option>
                {SEARCH_SOURCES.map((src) => (
                  <option key={src} value={src}>
                    {sourceText(src)}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label={t('shared.jurisdiction')} className={s.filterField}>
              <Select value={draft.jurisdiction ?? ''} onChange={(_, d) => set({ jurisdiction: d.value })}>
                <option value="">{t('shared.all')}</option>
                {JURISDICTIONS.map((j) => (
                  <option key={j} value={j}>
                    {jurisdictionLabel[j]}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label={t('knowledge.dateFrom')} className={s.filterField}>
              <Input type="date" value={draft.dateFrom ?? ''} onChange={(_, d) => set({ dateFrom: d.value })} />
            </Field>
            <Field label={t('knowledge.dateTo')} className={s.filterField}>
              <Input type="date" value={draft.dateTo ?? ''} onChange={(_, d) => set({ dateTo: d.value })} />
            </Field>
          </div>
        </form>
      </Section>
      <div className={s.layout}>
        <Section title={q.data ? t('knowledge.hitsCount', { n: q.data.total }) : t('knowledge.hits')}>
          {q.isLoading && <Loading label={t('knowledge.searching')} />}
          {q.error && <ErrorBar error={q.error} title={t('knowledge.searchFailed')} />}
          {q.data && q.data.items.length === 0 && <Text className={ui.muted}>{t('knowledge.noHits')}</Text>}
          <ul className={s.list} aria-label={t('knowledge.hitsAria')}>
            {q.data?.items.map((h) => (
              <li key={`${h.kind}:${h.id}`}>
                <button
                  type="button"
                  className={mergeClasses(s.hit, selected?.kind === h.kind && selected.id === h.id && s.hitActive)}
                  onClick={() => setSelected(h)}
                  aria-pressed={selected?.kind === h.kind && selected.id === h.id}
                >
                  <span className={s.hitHead}>
                    <KindBadge kind={h.kind} />
                    <Text weight="semibold">{h.title}</Text>
                    {h.hasDocument && <Badge appearance="outline">{t('knowledge.document')}</Badge>}
                  </span>
                  <Text size={200}>
                    <PiiText text={h.snippet} />
                  </Text>
                  <Text size={200} className={ui.muted}>
                    {hitMeta(h)}
                  </Text>
                </button>
              </li>
            ))}
          </ul>
        </Section>
        {selected ? (
          <HitDetail key={`${selected.kind}:${selected.id}`} hit={selected} />
        ) : (
          <Section title={t('knowledge.detail')}>
            <Text className={ui.muted}>{t('knowledge.detailHint')}</Text>
          </Section>
        )}
      </div>
    </div>
  );
}
