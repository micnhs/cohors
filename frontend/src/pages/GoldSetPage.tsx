import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import {
  Badge,
  Button,
  Checkbox,
  Field,
  Input,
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
  Textarea,
} from '@fluentui/react-components';
import { learningApi } from '../api/learning';
import type { GoldEntry, Precedent } from '../api/learningTypes';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { show } from '../components/CaseLearningPanel';
import { AppLink, ErrorBar, KeyValues, Loading, PageHeader, Section, useUi } from '../components/ui';
import { saveBlob } from '../docUtils';
import { tr } from '../i18n';
import { channelLabel, fmtDateTime, reportEnumLabel } from '../labels';
import type { Channel } from '../api/types';

const goldStatus = (st?: string) => (st ? tr(`learning:gold.statusLabel.${st}`, { defaultValue: st }) : '–');
import { useUserName } from '../components/UserName';

const statusColor = (st?: string) => (st === 'APPROVED' ? 'success' : st === 'REJECTED' ? 'danger' : st === 'RETIRED' ? 'subtle' : 'warning');

const expectedSummary = (e: Record<string, unknown>) =>
  [
    e.category ? tr(`learning:gold.ruleCategory.${e.category}`, { defaultValue: String(e.category) }) : null,
    e.reportable === undefined ? null : e.reportable ? tr('learning:gold.reportable') : tr('learning:gold.notReportable'),
    e.deadlineDays ? `${e.deadlineDays} ${tr('learning:gold.daysUnit')}` : null,
    e.channel ? (channelLabel[e.channel as Channel] ?? String(e.channel)) : null,
  ]
    .filter(Boolean)
    .map(String)
    .join(' · ');

function GoldCurate({ g, canQa }: { g: GoldEntry; canQa: boolean }) {
  const un = useUserName();
  const s = useUi();
  const { t } = useTranslation('learning');
  const qc = useQueryClient();
  const [expected, setExpected] = useState(JSON.stringify(g.expected ?? {}, null, 2));
  const [note, setNote] = useState(g.note ?? '');
  const [pseudo, setPseudo] = useState(!!g.pseudonymised);
  const [debatable, setDebatable] = useState(!!g.debatable);
  const [just, setJust] = useState('');
  const [parseErr, setParseErr] = useState<string | null>(null);
  const refresh = () => qc.invalidateQueries({ queryKey: ['learning'] });
  const save = useMutation({
    mutationFn: () => {
      let parsed: Record<string, unknown>;
      try {
        parsed = JSON.parse(expected);
        setParseErr(null);
      } catch (e) {
        setParseErr(t('gold.curate.invalidJson', { msg: (e as Error).message }));
        throw e;
      }
      return learningApi.curateGold(g.id!, {
        expected: parsed,
        note,
        pseudonymised: pseudo,
        debatable,
        justification: just.trim(),
      });
    },
    onSuccess: () => {
      setJust('');
      refresh();
    },
  });
  const decide = useMutation({
    mutationFn: (a: 'APPROVE' | 'REJECT') => learningApi.decideGold(g.id!, a, just.trim()),
    onSuccess: () => {
      setJust('');
      refresh();
    },
  });
  const justOk = just.trim().length >= 5;
  const open = g.status === 'CANDIDATE';
  return (
    <Section title={`${g.key} · ${g.title ?? t('gold.curate.candidate')}`}>
      <KeyValues
        items={[
          [t('gold.curate.origin'), g.origin === 'TWIN' ? t('gold.curate.twinOf', { key: g.twinOf }) : g.origin],
          [t('gold.curate.case'), g.caseId ? <AppLink to={`/cases/${g.caseId}`}>{g.caseId.slice(0, 8)}</AppLink> : '–'],
          [
            t('gold.curate.status'),
            <Badge appearance="tint" color={statusColor(g.status)}>
              {goldStatus(g.status)}
            </Badge>,
          ],
          [t('gold.curate.contested'), g.contested ? t('common.yes') : t('common.no')],
          [t('gold.curate.proposed'), `${un(g.createdBy)} · ${fmtDateTime(g.createdAt)}`],
          [t('gold.curate.curated'), g.curatedBy ?? '–'],
          [t('gold.curate.approved'), g.approvedBy ? `${un(g.approvedBy)} · ${fmtDateTime(g.approvedAt)}` : '–'],
        ]}
      />
      <Field label={t('gold.curate.expected')} validationMessage={parseErr ?? undefined}>
        <Textarea
          value={expected}
          onChange={(_, d) => setExpected(d.value)}
          rows={12}
          disabled={!canQa || !open}
          style={{ fontFamily: 'monospace' }}
          aria-label={t('gold.curate.expectedAria')}
        />
      </Field>
      <Field label={t('gold.curate.note')}>
        <Input value={note} onChange={(_, d) => setNote(d.value)} disabled={!canQa || !open} />
      </Field>
      <div className={s.row}>
        <Checkbox label={t('gold.curate.pseudo')} checked={pseudo} disabled={!canQa || !open} onChange={(_, d) => setPseudo(!!d.checked)} />
        <Checkbox label={t('gold.curate.debatable')} checked={debatable} disabled={!canQa || !open} onChange={(_, d) => setDebatable(!!d.checked)} />
      </div>
      {canQa && open && (
        <>
          <Field label={t('gold.curate.justification')} required>
            <Textarea value={just} onChange={(_, d) => setJust(d.value)} rows={2} aria-label={t('gold.curate.justificationAria')} />
          </Field>
          <div className={s.row}>
            <Button disabled={!justOk || save.isPending} onClick={() => save.mutate()}>
              {t('gold.curate.save')}
            </Button>
            <Button appearance="primary" disabled={!justOk || !g.pseudonymised || decide.isPending} onClick={() => decide.mutate('APPROVE')}>
              {t('gold.curate.approve')}
            </Button>
            <Button disabled={!justOk || decide.isPending} onClick={() => decide.mutate('REJECT')}>
              {t('gold.curate.reject')}
            </Button>
          </div>
          {!g.pseudonymised && <Text className={s.muted}>{t('gold.curate.pseudoFirst')}</Text>}
        </>
      )}
      <ErrorBar error={save.error ?? decide.error} />
    </Section>
  );
}

function PrecedentRow({ p, canQa }: { p: Precedent; canQa: boolean }) {
  const un = useUserName();
  const s = useUi();
  const { t } = useTranslation('learning');
  const qc = useQueryClient();
  const [just, setJust] = useState('');
  const [due, setDue] = useState(p.reviewDue?.slice(0, 10) ?? '');
  const m = useMutation({
    mutationFn: (a: 'APPROVE' | 'REJECT' | 'RETIRE') => learningApi.decidePrecedent(p.id, a, just.trim(), due || undefined),
    onSuccess: () => {
      setJust('');
      qc.invalidateQueries({ queryKey: ['learning'] });
    },
  });
  const ok = just.trim().length >= 5;
  const [open, setOpen] = useState(false);
  const hasText = !!(p.summary || p.decisionRationale);
  return (
    <>
      <TableRow>
        <TableCell className="nowrap">
          <div>
            <Text weight="semibold">{p.key}</Text>
            {p.caseId && (
              <>
                {' · '}
                <AppLink to={`/cases/${p.caseId}`}>{t('gold.prec.case')}</AppLink>
              </>
            )}
          </div>
          {hasText && (
            <Button size="small" appearance="subtle" aria-expanded={open} onClick={() => setOpen((x) => !x)} style={{ paddingLeft: 0, minWidth: 0 }}>
              {open ? t('gold.prec.hideSummary') : t('gold.prec.showSummary')}
            </Button>
          )}
        </TableCell>
        <TableCell>
          {p.productName ?? p.deviceFamily ?? '–'} · {p.jurisdiction ?? '–'}
          <br />
          <Text size={200} className={s.muted}>
            {(p.outcomes ?? []).map((o) => reportEnumLabel('patientOutcome', o)).join(', ')}{' '}
            {(p.failureMechanism ?? []).length ? `· ${(p.failureMechanism ?? []).join(', ')}` : ''}
          </Text>
        </TableCell>
        <TableCell>
          {p.finalCategory ? t(`gold.ruleCategory.${p.finalCategory}`, { defaultValue: show(p.finalCategory) }) : '–'}
          <br />
          <Text size={200} className={s.muted}>
            {p.reportable ? t('gold.reportable') : t('gold.notReportable')}
            {p.deadlineDays ? ` · ${p.deadlineDays} ${t('gold.daysUnit')}` : ''}
          </Text>
          {p.aiCorrected && (
            <Badge appearance="tint" color="warning" style={{ marginLeft: 4 }}>
              {t('gold.prec.aiCorrected')}
            </Badge>
          )}
        </TableCell>
        <TableCell className="nowrap">{p.rulesetVersion ?? '–'}</TableCell>
        <TableCell>
          <Badge appearance="tint" color={p.expired ? 'danger' : statusColor(p.status)}>
            {p.expired ? t('gold.prec.expired') : goldStatus(p.status)}
          </Badge>
          <br />
          <Text size={200}>
            {t('gold.prec.reviewDue', {
              date: p.reviewDue ? p.reviewDue.slice(0, 10) : '–',
            })}
          </Text>
        </TableCell>
        <TableCell>
          {canQa && p.status !== 'REJECTED' && p.status !== 'RETIRED' ? (
            <div className={s.sectionGap}>
              <Input
                value={just}
                onChange={(_, d) => setJust(d.value)}
                placeholder={t('gold.prec.justPlaceholder')}
                size="small"
                aria-label={t('gold.prec.justAria', { key: p.key })}
              />
              <Input type="date" value={due} onChange={(_, d) => setDue(d.value)} size="small" aria-label={t('gold.prec.dueAria')} />
              <div className={s.row}>
                {p.status === 'CANDIDATE' && (
                  <Button size="small" appearance="primary" disabled={!ok || m.isPending} onClick={() => m.mutate('APPROVE')}>
                    {t('gold.prec.approve')}
                  </Button>
                )}
                {p.status === 'CANDIDATE' && (
                  <Button size="small" disabled={!ok || m.isPending} onClick={() => m.mutate('REJECT')}>
                    {t('gold.prec.reject')}
                  </Button>
                )}
                {p.status === 'APPROVED' && (
                  <Button size="small" disabled={!ok || m.isPending} onClick={() => m.mutate('RETIRE')}>
                    {t('gold.prec.retire')}
                  </Button>
                )}
              </div>
              <ErrorBar error={m.error} />
            </div>
          ) : (
            <Text size={200}>{p.approvedBy ? `${un(p.approvedBy)} · ${fmtDateTime(p.approvedAt)}` : '–'}</Text>
          )}
        </TableCell>
      </TableRow>
      {open && (
        <TableRow>
          <TableCell colSpan={6}>
            <div className={s.sectionGap} style={{ whiteSpace: 'pre-wrap', maxWidth: '110ch' }}>
              <Text weight="semibold">{t('gold.prec.summary')}</Text>
              <Text>{p.summary || '–'}</Text>
              <Text weight="semibold">{t('gold.prec.rationale')}</Text>
              <Text>{p.decisionRationale || '–'}</Text>
              <Text size={200} className={s.muted}>
                {t('gold.prec.pseudoHint')}
              </Text>
            </div>
          </TableCell>
        </TableRow>
      )}
    </>
  );
}

/** QA-Kuratierung: Gold-Set (Kandidaten, Seed inkl. Zwillingsfälle, Versionen) und Präzedenzfall-Index. */
export function GoldSetPage() {
  const un = useUserName();
  const s = useUi();
  const { t } = useTranslation('learning');
  const qc = useQueryClient();
  const { me } = useAuth();
  const canQa = hasRole(me, 'QA') || hasRole(me, 'Admin');
  const [tab, setTab] = useState<'gold' | 'precedents'>('gold');
  const [precStatus, setPrecStatus] = useState('');
  const [sel, setSel] = useState<string | null>(null);
  const [changelog, setChangelog] = useState('');
  const gold = useQuery({
    queryKey: ['learning', 'gold'],
    queryFn: () => learningApi.gold(),
  });
  const prec = useQuery({
    queryKey: ['learning', 'precedents', precStatus],
    queryFn: () => learningApi.precedents(precStatus || undefined),
    enabled: tab === 'precedents',
  });
  const freeze = useMutation({
    mutationFn: () => learningApi.freezeGold(changelog.trim()),
    onSuccess: () => {
      setChangelog('');
      qc.invalidateQueries({ queryKey: ['learning'] });
    },
  });
  const exp = useMutation({
    mutationFn: (v?: string) => learningApi.goldExport(v),
    onSuccess: (b) => saveBlob(b),
  });

  const cases = gold.data?.cases ?? [];
  const current = cases.find((c) => c.id === sel) ?? cases.find((c) => c.status === 'CANDIDATE') ?? cases[0];

  return (
    <div className={s.page}>
      <PageHeader title={t('gold.page.title')} subtitle={t('gold.page.subtitle')} />
      <TabList selectedValue={tab} onTabSelect={(_, d) => setTab(d.value as 'gold' | 'precedents')}>
        <Tab value="gold">{t('gold.page.tabGold')}</Tab>
        <Tab value="precedents">{t('gold.page.tabPrecedents')}</Tab>
      </TabList>

      {tab === 'gold' && (
        <>
          <ErrorBar error={gold.error} />
          {gold.isLoading || !gold.data ? (
            <Loading />
          ) : (
            <>
              <Section title={t('gold.page.versionsTitle')}>
                <KeyValues
                  items={[
                    [t('gold.page.seedVersion'), gold.data.seedVersion],
                    [
                      t('gold.page.currentVersion'),
                      gold.data.latestVersion
                        ? t('gold.page.currentVersionValue', {
                            version: gold.data.latestVersion.version,
                            n: gold.data.latestVersion.entries,
                          })
                        : '–',
                    ],
                    [t('gold.page.contentHash'), gold.data.latestVersion?.contentHash?.slice(0, 16) ?? '–'],
                  ]}
                />
                <Table size="small" aria-label={t('gold.page.versionsAria')}>
                  <TableHeader>
                    <TableRow>
                      <TableHeaderCell>{t('gold.page.version')}</TableHeaderCell>
                      <TableHeaderCell>{t('gold.page.entries')}</TableHeaderCell>
                      <TableHeaderCell>{t('gold.page.changelog')}</TableHeaderCell>
                      <TableHeaderCell>{t('gold.page.created')}</TableHeaderCell>
                      <TableHeaderCell>{t('gold.page.export')}</TableHeaderCell>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {gold.data.versions.map((v) => (
                      <TableRow key={v.id}>
                        <TableCell>{v.version}</TableCell>
                        <TableCell>{v.entries}</TableCell>
                        <TableCell>{v.changelog ?? '–'}</TableCell>
                        <TableCell>
                          {un(v.createdBy)} · {fmtDateTime(v.createdAt)}
                        </TableCell>
                        <TableCell>
                          <Button size="small" onClick={() => exp.mutate(v.version)}>
                            {t('gold.page.exportYaml')}
                          </Button>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
                {canQa && (
                  <div className={s.row}>
                    <Input
                      value={changelog}
                      onChange={(_, d) => setChangelog(d.value)}
                      placeholder={t('gold.page.changelogPlaceholder')}
                      style={{ minWidth: 360 }}
                      aria-label={t('gold.page.changelog')}
                    />
                    <Button appearance="primary" disabled={changelog.trim().length < 5 || freeze.isPending} onClick={() => freeze.mutate()}>
                      {t('gold.page.freeze')}
                    </Button>
                    <Button onClick={() => exp.mutate(undefined)}>{t('gold.page.exportCurrent')}</Button>
                  </div>
                )}
                <ErrorBar error={freeze.error ?? exp.error} />
              </Section>

              <Section title={t('gold.page.promotedTitle')}>
                {!cases.length ? (
                  <Text className={s.muted}>{t('gold.page.noPromoted')}</Text>
                ) : (
                  <Table size="small" aria-label={t('gold.page.candidatesAria')}>
                    <TableHeader>
                      <TableRow>
                        <TableHeaderCell>{t('gold.page.key')}</TableHeaderCell>
                        <TableHeaderCell>{t('gold.page.origin')}</TableHeaderCell>
                        <TableHeaderCell>{t('gold.page.expected')}</TableHeaderCell>
                        <TableHeaderCell>{t('gold.page.contested')}</TableHeaderCell>
                        <TableHeaderCell>{t('gold.page.pseudonymised')}</TableHeaderCell>
                        <TableHeaderCell>{t('gold.page.status')}</TableHeaderCell>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {cases.map((g) => (
                        <TableRow
                          key={g.id}
                          onClick={() => setSel(g.id ?? null)}
                          style={{
                            cursor: 'pointer',
                            background: g.id === current?.id ? '#eef1f7' : undefined,
                          }}
                        >
                          <TableCell>{g.key}</TableCell>
                          <TableCell>{g.origin === 'TWIN' ? t('gold.page.twinOf', { key: g.twinOf }) : g.origin}</TableCell>
                          <TableCell>{expectedSummary(g.expected ?? {})}</TableCell>
                          <TableCell>{g.contested ? t('common.yes') : '–'}</TableCell>
                          <TableCell>{g.pseudonymised ? t('common.yes') : t('common.no')}</TableCell>
                          <TableCell>
                            <Badge appearance="tint" color={statusColor(g.status)}>
                              {goldStatus(g.status)}
                            </Badge>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                )}
              </Section>
              {current && <GoldCurate key={current.id} g={current} canQa={canQa} />}

              <Section
                title={t('gold.page.seedTitle', {
                  version: gold.data.seedVersion,
                })}
              >
                <Table size="small" aria-label={t('gold.page.seedAria')}>
                  <TableHeader>
                    <TableRow>
                      <TableHeaderCell>{t('gold.page.key')}</TableHeaderCell>
                      <TableHeaderCell>{t('gold.page.kind')}</TableHeaderCell>
                      <TableHeaderCell>{t('gold.page.title_col')}</TableHeaderCell>
                      <TableHeaderCell>{t('gold.page.expected')}</TableHeaderCell>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {gold.data.seed.map((g) => (
                      <TableRow key={g.key}>
                        <TableCell>{g.key}</TableCell>
                        <TableCell>
                          {g.kind === 'TWIN' ? (
                            <Badge appearance="tint" color="important" style={{ height: 'auto', whiteSpace: 'normal', textAlign: 'left' }}>
                              {t('gold.page.twinOf', { key: g.twinOf })}
                            </Badge>
                          ) : (
                            t('gold.page.caseKind')
                          )}
                        </TableCell>
                        <TableCell>{g.title ?? g.note ?? '–'}</TableCell>
                        <TableCell>{expectedSummary(g.expected ?? {})}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </Section>
            </>
          )}
        </>
      )}

      {tab === 'precedents' && (
        <Section
          title={t('gold.page.precTitle')}
          actions={
            <Select value={precStatus} onChange={(_, d) => setPrecStatus(d.value)} aria-label={t('gold.page.status')}>
              <option value="">{t('gold.page.filterAll')}</option>
              <option value="CANDIDATE">{t('gold.page.filterCandidate')}</option>
              <option value="APPROVED">{t('gold.page.filterApproved')}</option>
              <option value="RETIRED">{t('gold.page.filterRetired')}</option>
              <option value="REJECTED">{t('gold.page.filterRejected')}</option>
            </Select>
          }
        >
          <Text className={s.muted}>{t('gold.page.precHint')}</Text>
          <ErrorBar error={prec.error} />
          {prec.isLoading ? (
            <Loading />
          ) : (
            <Table size="small" aria-label={t('gold.page.precAria')}>
              <TableHeader>
                <TableRow>
                  <TableHeaderCell>{t('gold.page.key')}</TableHeaderCell>
                  <TableHeaderCell>{t('gold.page.colProduct')}</TableHeaderCell>
                  <TableHeaderCell>{t('gold.page.colFinal')}</TableHeaderCell>
                  <TableHeaderCell>{t('gold.page.colRuleset')}</TableHeaderCell>
                  <TableHeaderCell>{t('gold.page.status')}</TableHeaderCell>
                  <TableHeaderCell>{t('gold.page.colQa')}</TableHeaderCell>
                </TableRow>
              </TableHeader>
              <TableBody>
                {(prec.data ?? []).map((p) => (
                  <PrecedentRow key={p.id} p={p} canQa={canQa} />
                ))}
              </TableBody>
            </Table>
          )}
        </Section>
      )}
    </div>
  );
}
