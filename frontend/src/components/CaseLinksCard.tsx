import { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import {
  Badge,
  Button,
  Field,
  Input,
  Radio,
  RadioGroup,
  Select,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  Text,
  Tooltip,
} from '@fluentui/react-components';
import { useTranslation } from 'react-i18next';
import { api } from '../api';
import { tr } from '../i18n';
import type { CaseDetail, CaseLink, LinkType, SearchHit } from '../api/types';
import { LINK_TYPES } from '../api/types';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { linkTargetFor } from '../docUtils';
import { fmtDateTime } from '../labels';
import { useInvalidateCase } from './AiStatusBanner';
import { JustificationDialog } from './JustificationDialog';
import { PiiText } from './PiiText';
import { AppLink, Section, useUi } from './ui';
import { useUserName } from './UserName';

/** Label-Map mit Übersetzung beim Zugriff (folgt der aktuellen UI-Sprache). */
function trMap<K extends string>(prefix: string, keys: readonly K[]): Record<K, string> {
  const o = {} as Record<K, string>;
  for (const k of keys) Object.defineProperty(o, k, { enumerable: true, get: () => tr(`${prefix}.${k}`) });
  return o;
}

export const linkTypeLabel: Record<LinkType, string> = trMap('case:links.type', ['DUPLICATE_OF', 'RELATED', 'SAME_LOT_TREND', 'LITERATURE_FSN']);

export const searchKindLabel: Record<string, string> = trMap('case:links.kind', ['SIGNAL', 'CASE', 'DOCUMENT', 'KB']);

export function LinkTypeSelect({ value, onChange }: { value: LinkType; onChange: (v: LinkType) => void }) {
  const { t: tt } = useTranslation('case');
  return (
    <Field label={tt('links.linkType')} required>
      <Select value={value} onChange={(_, d) => onChange(d.value as LinkType)} aria-label={tt('links.linkType')}>
        {LINK_TYPES.map((t) => (
          <option key={t} value={t}>
            {linkTypeLabel[t]}
          </option>
        ))}
      </Select>
    </Field>
  );
}

function LinkTarget({ l }: { l: CaseLink }) {
  const s = useUi();
  const { t } = useTranslation('case');
  const caseId = l.targetType === 'CASE' ? l.targetCaseId ?? l.targetId : l.targetCaseId;
  return (
    <span>
      <Badge appearance="outline" size="small" style={{ marginRight: 6 }}>
        {t(`links.kind.${l.targetType === 'CASE' ? 'CASE' : l.targetType === 'SIGNAL' ? 'SIGNAL' : 'DOCUMENT'}`)}
      </Badge>
      {caseId ? <AppLink to={`/cases/${caseId}`}>{l.targetLabel || l.targetId}</AppLink> : <span>{l.targetLabel || l.targetId}</span>}
      <Text size={100} className={s.muted}>
        {' '}
        ({l.targetId})
      </Text>
    </span>
  );
}

export function CaseLinksCard({ c }: { c: CaseDetail }) {
  const un = useUserName();
  const s = useUi();
  const { t } = useTranslation('case');
  const { me } = useAuth();
  const invalidate = useInvalidateCase(c.id);
  const canEdit = hasRole(me, 'MedicalReviewer') || hasRole(me, 'RAReviewer') || hasRole(me, 'PRRC') || hasRole(me, 'Admin');
  const links = c.links ?? [];
  const [addOpen, setAddOpen] = useState(false);
  const [search, setSearch] = useState('');
  const [picked, setPicked] = useState<SearchHit | null>(null);
  const [linkType, setLinkType] = useState<LinkType>('RELATED');
  const [toRemove, setToRemove] = useState<CaseLink | null>(null);

  const hits = useQuery({
    queryKey: ['knowledge-search', 'link-picker', search],
    queryFn: () => api.searchKnowledge({ q: search, limit: 15 }),
    enabled: addOpen && search.trim().length >= 2,
  });

  const add = useMutation({
    mutationFn: (justification: string) => api.createCaseLink(c.id, { ...linkTargetFor(picked!), linkType, justification }),
    onSuccess: () => {
      setAddOpen(false);
      setPicked(null);
      setSearch('');
      invalidate();
    },
  });
  const remove = useMutation({
    mutationFn: (justification: string) => api.removeCaseLink(c.id, toRemove!.id, justification),
    onSuccess: () => {
      setToRemove(null);
      invalidate();
    },
  });

  const candidates = (hits.data?.items ?? []).filter((h) => !(h.kind === 'CASE' && (h.caseId ?? h.id) === c.id));

  return (
    <Section
      title={
        <span className={s.row}>
          {t('links.title')}
          {c.countedInStatistics === false && (
            <Tooltip content={t('links.notCountedTip')} relationship="description">
              <Badge appearance="filled" color="warning">
                {t('links.notCounted')}
              </Badge>
            </Tooltip>
          )}
        </span>
      }
      actions={
        canEdit ? (
          <Button size="small" onClick={() => setAddOpen(true)}>
            {t('links.add')}
          </Button>
        ) : undefined
      }
    >
      {links.length === 0 ? (
        <Text className={s.muted}>{t('links.none')}</Text>
      ) : (
        <Table size="small" aria-label={t('links.title')}>
          <TableHeader>
            <TableRow>
              <TableHeaderCell style={{ width: 170 }}>{t('links.colType')}</TableHeaderCell>
              <TableHeaderCell>{t('links.colTarget')}</TableHeaderCell>
              <TableHeaderCell>{t('links.colJustification')}</TableHeaderCell>
              <TableHeaderCell style={{ width: 110 }} />
            </TableRow>
          </TableHeader>
          <TableBody>
            {links.map((l) => {
              const removed = l.status === 'REMOVED';
              return (
                <TableRow key={l.id} data-status={l.status} style={removed ? { opacity: 0.6 } : undefined}>
                  <TableCell>
                    <span style={removed ? { textDecoration: 'line-through' } : undefined}>
                      <Badge appearance="tint" color={l.linkType === 'DUPLICATE_OF' ? 'warning' : 'brand'}>
                        {linkTypeLabel[l.linkType] ?? l.linkType}
                      </Badge>
                    </span>
                  </TableCell>
                  <TableCell style={removed ? { textDecoration: 'line-through' } : undefined}>
                    <LinkTarget l={l} />
                  </TableCell>
                  <TableCell>
                    <Text size={200} block style={removed ? { textDecoration: 'line-through' } : undefined}>
                      „{l.justification}“ – {un(l.createdBy)}, {fmtDateTime(l.createdAt)}
                    </Text>
                    {removed && (
                      <Text size={200} block className={s.muted}>
                        {t('links.removedBy', { by: l.removedBy ?? '–', at: fmtDateTime(l.removedAt) })}
                        {l.removalJustification ? `: „${l.removalJustification}“` : ''}
                      </Text>
                    )}
                  </TableCell>
                  <TableCell>
                    {!removed && canEdit && (
                      <Button size="small" appearance="subtle" onClick={() => setToRemove(l)}>
                        {t('links.remove')}
                      </Button>
                    )}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      )}

      <JustificationDialog
        open={addOpen}
        title={t('links.add')}
        confirmLabel={t('links.link')}
        busy={add.isPending}
        error={add.error}
        extraValid={!!picked}
        onClose={() => {
          setAddOpen(false);
          setPicked(null);
          add.reset();
        }}
        onConfirm={(j) => add.mutate(j)}
      >
        <Field label={t('links.searchLabel')}>
          <Input value={search} onChange={(_, d) => setSearch(d.value)} placeholder={t('links.searchPlaceholder')} aria-label={t('links.searchAria')} />
        </Field>
        {hits.isFetching && <Text className={s.muted}>{t('links.searching')}</Text>}
        {search.trim().length >= 2 && !hits.isFetching && candidates.length === 0 && <Text className={s.muted}>{t('links.noHits')}</Text>}
        {candidates.length > 0 && (
          <RadioGroup
            aria-label={t('links.hits')}
            value={picked ? `${picked.kind}:${picked.id}` : ''}
            onChange={(_, d) => setPicked(candidates.find((h) => `${h.kind}:${h.id}` === d.value) ?? null)}
            style={{ maxHeight: 220, overflow: 'auto' }}
          >
            {candidates.map((h) => (
              <Radio
                key={`${h.kind}:${h.id}`}
                value={`${h.kind}:${h.id}`}
                label={
                  <span>
                    <Badge appearance="outline" size="small">
                      {searchKindLabel[h.kind] ?? h.kind}
                    </Badge>{' '}
                    <b>{h.title}</b>{' '}
                    <Text size={200} className={s.muted}>
                      <PiiText text={h.snippet.slice(0, 120)} />
                    </Text>
                  </span>
                }
              />
            ))}
          </RadioGroup>
        )}
        <LinkTypeSelect value={linkType} onChange={setLinkType} />
      </JustificationDialog>

      <JustificationDialog
        open={!!toRemove}
        title={t('links.removeTitle')}
        description={toRemove ? t('links.removeDescription', { type: linkTypeLabel[toRemove.linkType], target: toRemove.targetLabel }) : undefined}
        confirmLabel={t('links.remove')}
        busy={remove.isPending}
        error={remove.error}
        onClose={() => {
          setToRemove(null);
          remove.reset();
        }}
        onConfirm={(j) => remove.mutate(j)}
      />
    </Section>
  );
}
