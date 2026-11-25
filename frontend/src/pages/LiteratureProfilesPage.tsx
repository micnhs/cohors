import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import {
  Badge,
  Button,
  Checkbox,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Field,
  Input,
  Switch,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  Text,
  Textarea,
} from '@fluentui/react-components';
import { Edit20Regular, History20Regular } from '@fluentui/react-icons';
import { connectorsApi, type LitProfile } from '../api/connectors';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { ErrorBar, Loading, PageHeader, Section, useUi } from '../components/ui';
import { familyLabel, fmtDateTime } from '../labels';
import { useUserName } from '../components/UserName';

const lines = (v: string) =>
  v
    .split(/\n|;/)
    .map((x) => x.trim())
    .filter(Boolean);

/** Admin: versionierte Suchprofile je Produkt (Gerätetyp/EMDN, Handelsnamen, Hersteller, Synonyme, Gefährdungsbegriffe aus dem RMF). */
export function LiteratureProfilesPage() {
  const un = useUserName();
  const s = useUi();
  const { t } = useTranslation('market');
  const qc = useQueryClient();
  const { me } = useAuth();
  const isAdmin = hasRole(me, 'Admin');
  const q = useQuery({ queryKey: ['lit-profiles'], queryFn: () => connectorsApi.listProfiles() });
  const [edit, setEdit] = useState<LitProfile | null>(null);
  const [form, setForm] = useState({ tradeNames: '', deviceTerms: '', hazardTerms: '', manufacturer: '', emdnCode: '', active: true, sources: [] as string[], changeNote: '' });
  const [hist, setHist] = useState<string | null>(null);
  const versions = useQuery({ queryKey: ['lit-profile-versions', hist], queryFn: () => connectorsApi.profileVersions(hist!), enabled: !!hist });
  const save = useMutation({
    mutationFn: () =>
      connectorsApi.saveProfile(edit!.profileKey, {
        tradeNames: lines(form.tradeNames),
        deviceTerms: lines(form.deviceTerms),
        hazardTerms: lines(form.hazardTerms),
        manufacturer: form.manufacturer || undefined,
        emdnCode: form.emdnCode || undefined,
        active: form.active,
        sources: form.sources,
        changeNote: form.changeNote,
      }),
    onSuccess: () => {
      setEdit(null);
      void qc.invalidateQueries({ queryKey: ['lit-profiles'] });
      void qc.invalidateQueries({ queryKey: ['lit-profile-versions'] });
    },
  });
  const open = (p: LitProfile) => {
    setEdit(p);
    setForm({
      tradeNames: p.tradeNames.join('\n'),
      deviceTerms: p.deviceTerms.join('\n'),
      hazardTerms: p.hazardTerms.join('\n'),
      manufacturer: p.manufacturer ?? '',
      emdnCode: p.emdnCode ?? '',
      active: p.active,
      sources: p.sources,
      changeNote: '',
    });
  };
  const allSources = q.data?.sources ?? [];

  return (
    <div className={s.page}>
      <PageHeader
        title={t('litProfiles.title')}
        subtitle={t('litProfiles.subtitle')}
      />
      <ErrorBar error={q.error} />
      {q.isLoading && <Loading />}
      <Section title={t('litProfiles.sectionTitle', { n: q.data?.profiles.length ?? 0 })}>
        <Table size="small" aria-label={t('litProfiles.tableLabel')}>
          <TableHeader>
            <TableRow>
              <TableHeaderCell>{t('litProfiles.colProfile')}</TableHeaderCell>
              <TableHeaderCell>{t('litProfiles.colFamily')}</TableHeaderCell>
              <TableHeaderCell>{t('litProfiles.colTradeNames')}</TableHeaderCell>
              <TableHeaderCell>{t('litProfiles.colDeviceTerms')}</TableHeaderCell>
              <TableHeaderCell>{t('litProfiles.colHazards')}</TableHeaderCell>
              <TableHeaderCell>{t('litProfiles.colSources')}</TableHeaderCell>
              <TableHeaderCell>{t('litProfiles.colVersion')}</TableHeaderCell>
              <TableHeaderCell />
            </TableRow>
          </TableHeader>
          <TableBody>
            {(q.data?.profiles ?? []).map((p) => (
              <TableRow key={p.profileKey}>
                <TableCell>
                  <b>{p.name}</b>
                  <div className={s.mono}>{p.profileKey}</div>
                  {!p.active && <Badge appearance="tint" color="subtle">{t('litProfiles.inactive')}</Badge>}
                </TableCell>
                <TableCell>
                  {p.deviceFamily ? familyLabel[p.deviceFamily as keyof typeof familyLabel] ?? p.deviceFamily : '–'}
                  <div className={s.mono}>{p.emdnCode ?? ''}</div>
                </TableCell>
                <TableCell>
                  {p.tradeNames.join(', ')}
                  <div className={s.muted}>{p.manufacturer}</div>
                </TableCell>
                <TableCell>{p.deviceTerms.join(', ')}</TableCell>
                <TableCell>{p.hazardTerms.join(', ')}</TableCell>
                <TableCell>{p.sources.join(', ')}</TableCell>
                <TableCell>
                  v{p.version}
                  <div className={s.muted}>
                    {un(p.createdBy)} · {fmtDateTime(p.createdAt)}
                  </div>
                </TableCell>
                <TableCell>
                  <div className={s.row}>
                    <Button size="small" icon={<History20Regular />} onClick={() => setHist(hist === p.profileKey ? null : p.profileKey)}>
                      {t('litProfiles.versions')}
                    </Button>
                    {isAdmin && (
                      <Button size="small" icon={<Edit20Regular />} onClick={() => open(p)}>
                        {t('litProfiles.edit')}
                      </Button>
                    )}
                  </div>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Section>
      {hist && (
        <Section title={t('litProfiles.historyTitle', { key: hist })}>
          {versions.isLoading && <Loading />}
          <Table size="small" aria-label={t('litProfiles.versions')}>
            <TableHeader>
              <TableRow>
                <TableHeaderCell>{t('litProfiles.colVersion')}</TableHeaderCell>
                <TableHeaderCell>{t('litProfiles.colChange')}</TableHeaderCell>
                <TableHeaderCell>{t('litProfiles.colByAt')}</TableHeaderCell>
                <TableHeaderCell>{t('litProfiles.colTerms')}</TableHeaderCell>
              </TableRow>
            </TableHeader>
            <TableBody>
              {(versions.data ?? []).map((v) => (
                <TableRow key={v.version}>
                  <TableCell>
                    v{v.version} {v.isCurrent && <Badge appearance="tint" color="success">{t('litProfiles.current')}</Badge>}
                  </TableCell>
                  <TableCell>{v.changeNote ?? '–'}</TableCell>
                  <TableCell>
                    {un(v.createdBy)} · {fmtDateTime(v.createdAt)}
                  </TableCell>
                  <TableCell>
                    <Text size={200}>{[...v.tradeNames, ...v.deviceTerms, ...v.hazardTerms].join(', ')}</Text>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Section>
      )}
      <Dialog open={!!edit} onOpenChange={(_, d) => !d.open && setEdit(null)}>
        <DialogSurface style={{ maxWidth: 720 }}>
          <DialogBody>
            <DialogTitle>{t('litProfiles.dialogTitle', { name: edit?.name })}</DialogTitle>
            <DialogContent className={s.sectionGap}>
              <Field label={t('litProfiles.tradeNames')}>
                <Textarea value={form.tradeNames} onChange={(_, d) => setForm({ ...form, tradeNames: d.value })} rows={3} />
              </Field>
              <Field label={t('litProfiles.deviceTerms')}>
                <Textarea value={form.deviceTerms} onChange={(_, d) => setForm({ ...form, deviceTerms: d.value })} rows={3} />
              </Field>
              <Field label={t('litProfiles.hazardTerms')}>
                <Textarea value={form.hazardTerms} onChange={(_, d) => setForm({ ...form, hazardTerms: d.value })} rows={3} />
              </Field>
              <div className={s.row}>
                <Field label={t('litProfiles.manufacturer')}>
                  <Input value={form.manufacturer} onChange={(_, d) => setForm({ ...form, manufacturer: d.value })} />
                </Field>
                <Field label={t('litProfiles.emdnCode')}>
                  <Input value={form.emdnCode} onChange={(_, d) => setForm({ ...form, emdnCode: d.value })} />
                </Field>
                <Switch label={t('litProfiles.active')} checked={form.active} onChange={(_, d) => setForm({ ...form, active: d.checked })} />
              </div>
              <div className={s.row}>
                {allSources.map((src) => (
                  <Checkbox
                    key={src.code}
                    label={src.name}
                    checked={form.sources.includes(src.code)}
                    onChange={(_, d) =>
                      setForm({ ...form, sources: d.checked ? [...form.sources, src.code] : form.sources.filter((x) => x !== src.code) })
                    }
                  />
                ))}
              </div>
              <Field label={t('litProfiles.changeNote')} required>
                <Input value={form.changeNote} onChange={(_, d) => setForm({ ...form, changeNote: d.value })} placeholder={t('litProfiles.changeNotePlaceholder')} />
              </Field>
              <ErrorBar error={save.error} />
            </DialogContent>
            <DialogActions>
              <Button onClick={() => setEdit(null)}>{t('common.cancel')}</Button>
              <Button appearance="primary" disabled={form.changeNote.trim().length < 3 || save.isPending} onClick={() => save.mutate()}>
                {t('litProfiles.saveVersion')}
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </div>
  );
}
