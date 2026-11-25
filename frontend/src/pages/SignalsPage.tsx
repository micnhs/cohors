import { currentLang } from '../i18n';
import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import {
  Badge,
  Button,
  Field,
  Input,
  MessageBar,
  MessageBarBody,
  MessageBarTitle,
  Select,
  Tab,
  TabList,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  Textarea,
} from '@fluentui/react-components';
import { ArrowUpload20Regular, Send20Regular } from '@fluentui/react-icons';
import { api } from '../api';
import { JURISDICTIONS, SOURCE_TYPES, type Jurisdiction, type Signal, type SignalCreate, type SourceType } from '../api/types';
import { SAMPLE_SIGNALS } from '../mock/sampleSignals';
import { AppLink, ErrorBar, Loading, PageHeader, Section, useUi } from '../components/ui';
import { fmtDateTime, jurisdictionLabel, sourceLabel } from '../labels';

function localNow() {
  const d = new Date();
  d.setSeconds(0, 0);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}

const toIso = (local: string) => new Date(local).toISOString();

function InjectForm({ onDone }: { onDone: (s: Signal) => void }) {
  const s = useUi();
  const { t } = useTranslation('pages');
  const qc = useQueryClient();
  const [mode, setMode] = useState<'json' | 'file'>('json');
  const [template, setTemplate] = useState('');
  const [sourceType, setSourceType] = useState<SourceType>('HOSPITAL');
  const [jurisdiction, setJurisdiction] = useState<Jurisdiction>('EU');
  const [awareness, setAwareness] = useState(localNow());
  const [title, setTitle] = useState('');
  const [json, setJson] = useState('{\n  "title": "",\n  "narrative": ""\n}');
  const [jsonError, setJsonError] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);

  const invalidate = () => {
    for (const k of ['signals', 'cases', 'kpis', 'alerts', 'deadlines']) void qc.invalidateQueries({ queryKey: [k] });
  };

  const create = useMutation({
    mutationFn: (body: SignalCreate) => api.createSignal(body),
    onSuccess: (sig) => {
      invalidate();
      onDone(sig);
    },
  });
  const upload = useMutation({
    mutationFn: (f: File) => api.uploadSignal(f, { sourceType, jurisdiction, awarenessDate: toIso(awareness), title: title || undefined }),
    onSuccess: (sig) => {
      invalidate();
      onDone(sig);
      setFile(null);
    },
  });

  const applyTemplate = (key: string) => {
    setTemplate(key);
    const tpl = SAMPLE_SIGNALS.find((x) => x.key === key);
    if (!tpl) return;
    const { sourceType: st, jurisdiction: j, ...rest } = tpl.signal;
    setSourceType(st as SourceType);
    setJurisdiction(j as Jurisdiction);
    setJson(JSON.stringify(rest, null, 2));
    setJsonError(null);
  };

  const submitJson = () => {
    try {
      const parsed = JSON.parse(json) as Partial<SignalCreate>;
      if (!parsed.title || !parsed.narrative) throw new Error(t('signals.requiredFields'));
      setJsonError(null);
      create.mutate({ ...parsed, sourceType, jurisdiction, awarenessDate: toIso(awareness) } as SignalCreate);
    } catch (e) {
      setJsonError(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <Section title={t('signals.injectTitle')}>
      <TabList selectedValue={mode} onTabSelect={(_, d) => setMode(d.value as 'json' | 'file')}>
        <Tab value="json">{t('signals.tabJson')}</Tab>
        <Tab value="file">{t('signals.tabFile')}</Tab>
      </TabList>
      <div className={s.grid4}>
        <Field label={t('signals.sourceType')} required>
          <Select value={sourceType} onChange={(_, d) => setSourceType(d.value as SourceType)}>
            {SOURCE_TYPES.map((st) => (
              <option key={st} value={st}>
                {sourceLabel[st]}
              </option>
            ))}
          </Select>
        </Field>
        <Field label={t('shared.jurisdiction')} required>
          <Select value={jurisdiction} onChange={(_, d) => setJurisdiction(d.value as Jurisdiction)}>
            {JURISDICTIONS.map((j) => (
              <option key={j} value={j}>
                {jurisdictionLabel[j]}
              </option>
            ))}
          </Select>
        </Field>
        <Field label={t('signals.awareness')} required hint={t('signals.awarenessHint')}>
          <Input type="datetime-local" value={awareness} onChange={(_, d) => setAwareness(d.value)} />
        </Field>
      </div>
      {mode === 'json' ? (
        <>
          <Field label={t('signals.sampleSignal')}>
            <Select value={template} onChange={(_, d) => applyTemplate(d.value)}>
              <option value="">{t('signals.chooseTemplate')}</option>
              {SAMPLE_SIGNALS.map((tpl) => (
                <option key={tpl.key} value={tpl.key}>
                  {tpl.label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={t('signals.payload')} validationMessage={jsonError ?? undefined} validationState={jsonError ? 'error' : 'none'}>
            <Textarea value={json} onChange={(_, d) => setJson(d.value)} rows={14} textarea={{ className: s.mono }} resize="vertical" />
          </Field>
          <div className={s.row}>
            <Button appearance="primary" icon={<Send20Regular />} onClick={submitJson} disabled={create.isPending}>
              {t('signals.submit')}
            </Button>
            {create.isPending && <Loading label={t('signals.processing')} />}
          </div>
          <ErrorBar error={create.error} />
        </>
      ) : (
        <>
          <Field label={t('signals.titleOptional')}>
            <Input value={title} onChange={(_, d) => setTitle(d.value)} placeholder={t('signals.titlePlaceholder')} />
          </Field>
          <Field label={t('signals.file')} hint={t('signals.fileHint')}>
            <input
              type="file"
              aria-label={t('signals.chooseFile')}
              accept=".pdf,.txt,.eml,.png,.jpg,.jpeg,.tif,.tiff,application/pdf,text/plain,message/rfc822,image/png,image/jpeg,image/tiff"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
          </Field>
          <div className={s.row}>
            <Button appearance="primary" icon={<ArrowUpload20Regular />} disabled={!file || upload.isPending} onClick={() => file && upload.mutate(file)}>
              {t('signals.uploadSubmit')}
            </Button>
            {upload.isPending && <Loading label={t('signals.uploading')} />}
          </div>
          <ErrorBar error={upload.error} />
        </>
      )}
    </Section>
  );
}

export function SignalsPage() {
  const s = useUi();
  const { t } = useTranslation('pages');
  const signals = useQuery({ queryKey: ['signals'], queryFn: () => api.listSignals() });
  const [last, setLast] = useState<Signal | null>(null);
  return (
    <div className={s.page}>
      <PageHeader title={t('signals.title')} subtitle={t('signals.subtitle')} />
      {last && (
        <MessageBar intent={last.status === 'DUPLICATE' ? 'warning' : 'success'}>
          <MessageBarBody>
            <MessageBarTitle>{last.status === 'DUPLICATE' ? t('signals.duplicateDetected') : t('signals.processed')}</MessageBarTitle>
            {last.id} {last.caseId ? <>{t('signals.toCase')} <AppLink to={`/cases/${last.caseId}`}>{last.caseId}</AppLink></> : t('signals.noCase')}
            {last.duplicateOf ? ` – ${t('signals.duplicateOf', { id: last.duplicateOf })}` : ''}
          </MessageBarBody>
        </MessageBar>
      )}
      <InjectForm onDone={setLast} />
      <Section title={t('signals.signalsCount', { n: signals.data?.length ?? 0 })}>
        <ErrorBar error={signals.error} />
        {signals.isLoading && <Loading />}
        <Table size="small" aria-label={t('signals.tableAria')}>
          <TableHeader>
            <TableRow>
              <TableHeaderCell>ID</TableHeaderCell>
              <TableHeaderCell>{t('signals.colReceived')}</TableHeaderCell>
              <TableHeaderCell>{t('shared.source')}</TableHeaderCell>
              <TableHeaderCell>{t('shared.jurAbbr')}</TableHeaderCell>
              <TableHeaderCell>{t('shared.title')}</TableHeaderCell>
              <TableHeaderCell>{t('signals.colAwareness')}</TableHeaderCell>
              <TableHeaderCell>{t('shared.status')}</TableHeaderCell>
              <TableHeaderCell>{t('shared.case')}</TableHeaderCell>
            </TableRow>
          </TableHeader>
          <TableBody>
            {(signals.data ?? []).map((sig) => (
              <TableRow key={sig.id}>
                <TableCell>{sig.id}</TableCell>
                <TableCell>{fmtDateTime(sig.receivedAt)}</TableCell>
                <TableCell>{sourceLabel[sig.sourceType] ?? sig.sourceType}</TableCell>
                <TableCell>{sig.jurisdiction}</TableCell>
                <TableCell>
                  {sig.title}
                  {sig.linkType === 'FOLLOW_UP' && (
                    <>
                      {' '}
                      <Badge appearance="tint" color="informative">
                        {t('signals.followUp')}
                      </Badge>
                    </>
                  )}
                  {(sig.processingErrors?.length ?? 0) > 0 && (
                    <>
                      {' '}
                      <Badge appearance="tint" color="danger" title={sig.processingErrors!.map((e) => (currentLang() === 'en' ? e.messageEn : e.messageDe) || e.messageDe || e.typeLabel || e.type).join(' | ')}>
                        {t('signals.processingErrors', { count: sig.processingErrors!.length })}
                      </Badge>
                    </>
                  )}
                </TableCell>
                <TableCell>{fmtDateTime(sig.awarenessDate)}</TableCell>
                <TableCell>
                  <Badge appearance="tint" color={sig.status === 'DUPLICATE' ? 'warning' : sig.status === 'FAILED' ? 'danger' : 'success'}>
                    {sig.status === 'DUPLICATE' ? t('signals.statusDuplicate') : sig.status === 'PROCESSED' ? t('signals.statusProcessed') : sig.status}
                  </Badge>
                </TableCell>
                <TableCell>{sig.caseId ? <AppLink to={`/cases/${sig.caseId}`}>{sig.caseId}</AppLink> : '–'}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Section>
    </div>
  );
}
