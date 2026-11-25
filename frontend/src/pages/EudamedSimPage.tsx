import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import {
  Badge,
  Button,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Field,
  SpinButton,
  Switch,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  Text,
} from '@fluentui/react-components';
import { api } from '../api';
import type { SimFaults, SimMessage } from '../api/types';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { AckBadge, ErrorBar, KeyValues, Loading, PageHeader, Section, useUi } from '../components/ui';
import { fmtDateTime } from '../labels';

const FAULT_KEYS: (keyof Omit<SimFaults, 'latencyMs'>)[] = ['reject', 'timeout', 'tokenExpired', 'deviceNotRegistered'];

/** EUDAMED-Postfach: Nachrichtenverlauf und Fehlerinjektion des Simulators (Gateway /sim/admin). */
export function EudamedSimPage() {
  const s = useUi();
  const { t } = useTranslation('pages');
  const qc = useQueryClient();
  const { me } = useAuth();
  const isAdmin = hasRole(me, 'Admin');
  const status = useQuery({ queryKey: ['sim', 'status'], queryFn: () => api.getSimStatus(), refetchInterval: 3000 });
  const messages = useQuery({ queryKey: ['sim', 'messages'], queryFn: () => api.listSimMessages(), refetchInterval: 3000 });
  const [faults, setFaults] = useState<SimFaults | null>(null);
  const [xml, setXml] = useState<SimMessage | null>(null);
  useEffect(() => {
    if (status.data && !faults) setFaults(status.data.faults);
  }, [status.data, faults]);
  const save = useMutation({ mutationFn: (f: SimFaults) => api.setSimFaults(f), onSuccess: () => qc.invalidateQueries({ queryKey: ['sim'] }) });
  const reset = useMutation({
    mutationFn: () => api.resetSim(),
    onSuccess: () => {
      setFaults(null);
      void qc.invalidateQueries({ queryKey: ['sim'] });
    },
  });
  const update = (p: Partial<SimFaults>) => {
    if (!faults) return;
    const next = { ...faults, ...p };
    setFaults(next);
    save.mutate(next);
  };
  const rows = [...(messages.data ?? [])].sort((a, b) => b.timestamp.localeCompare(a.timestamp));

  return (
    <div className={s.page}>
      <PageHeader title={t('eudamedSim.title')} subtitle={t('eudamedSim.subtitle')} />
      <div className={s.grid2}>
        <Section title={t('shared.status')}>
          <ErrorBar error={status.error} />
          {status.isLoading && <Loading />}
          {status.data && (
            <KeyValues
              items={[
                [t('eudamedSim.mode'), <Badge key="m" appearance="filled" color={status.data.mode === 'SIMULATOR' ? 'informative' : 'warning'}>{status.data.mode}</Badge>],
                [t('eudamedSim.messages'), status.data.messageCount],
              ]}
            />
          )}
          {isAdmin && (
            <Button onClick={() => reset.mutate()} disabled={reset.isPending}>
              {t('eudamedSim.reset')}
            </Button>
          )}
          <ErrorBar error={reset.error} />
        </Section>
        <Section title={t('eudamedSim.faultInjection')}>
          {!isAdmin && <Text className={s.muted}>{t('eudamedSim.adminOnly')}</Text>}
          {faults && (
            <>
              {FAULT_KEYS.map((k) => (
                <Switch key={k} label={t(`eudamedSim.faults.${k}`)} checked={faults[k]} disabled={!isAdmin || save.isPending} onChange={(_, d) => update({ [k]: d.checked })} />
              ))}
              <Field label={t('eudamedSim.latency')}>
                <SpinButton
                  value={faults.latencyMs}
                  min={0}
                  max={60000}
                  step={500}
                  disabled={!isAdmin}
                  onChange={(_, d) => {
                    const v = d.value ?? Number(d.displayValue);
                    if (Number.isFinite(v)) update({ latencyMs: Number(v) });
                  }}
                />
              </Field>
            </>
          )}
          <ErrorBar error={save.error} />
        </Section>
      </div>
      <Section title={t('eudamedSim.messagesCount', { n: rows.length })}>
        <ErrorBar error={messages.error} />
        {rows.length === 0 && !messages.isLoading && <Text className={s.muted}>{t('eudamedSim.noMessages')}</Text>}
        {rows.length > 0 && (
          <Table size="small" aria-label={t('eudamedSim.tableAria')}>
            <TableHeader>
              <TableRow>
                <TableHeaderCell>{t('eudamedSim.colTime')}</TableHeaderCell>
                <TableHeaderCell>{t('eudamedSim.colDirection')}</TableHeaderCell>
                <TableHeaderCell>{t('eudamedSim.colType')}</TableHeaderCell>
                <TableHeaderCell>Service / Operation</TableHeaderCell>
                <TableHeaderCell>Message-ID</TableHeaderCell>
                <TableHeaderCell>ackCode</TableHeaderCell>
                <TableHeaderCell>{t('eudamedSim.colEudamedRef')}</TableHeaderCell>
                <TableHeaderCell />
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((m) => (
                <TableRow key={m.id}>
                  <TableCell>{fmtDateTime(m.timestamp)}</TableCell>
                  <TableCell>{m.direction === 'INBOUND' ? '→ EUDAMED' : '← EUDAMED'}</TableCell>
                  <TableCell>{m.type}</TableCell>
                  <TableCell>
                    {m.serviceId} / {m.serviceOperation}
                  </TableCell>
                  <TableCell className={s.mono}>{m.messageId}</TableCell>
                  <TableCell>{m.ackCode ? <AckBadge code={m.ackCode} /> : '–'}</TableCell>
                  <TableCell className={s.mono}>{m.eudamedReference ?? '–'}</TableCell>
                  <TableCell>
                    {m.payloadXml && (
                      <Button size="small" onClick={() => setXml(m)}>
                        XML
                      </Button>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Section>
      <Dialog open={!!xml} onOpenChange={(_, d) => !d.open && setXml(null)}>
        <DialogSurface style={{ maxWidth: 900 }}>
          <DialogBody>
            <DialogTitle>
              {xml?.type} {xml?.messageId}
            </DialogTitle>
            <DialogContent>
              <Text className={s.muted} block>
                {t('eudamedSim.correlationId', { id: xml?.correlationId })}
              </Text>
              <pre className={s.pre}>{xml?.payloadXml}</pre>
            </DialogContent>
            <DialogActions>
              <Button onClick={() => setXml(null)}>{t('eudamedSim.close')}</Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </div>
  );
}
