import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Badge, Button, MessageBar, MessageBarBody, Table, TableBody, TableCell, TableHeader, TableHeaderCell, TableRow, Text } from '@fluentui/react-components';
import { ArrowSync20Regular } from '@fluentui/react-icons';
import { api } from '../api';
import type { MasterSyncRequest } from '../api/types';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { AppLink, ErrorBar, Loading, PageHeader, Section, useUi } from '../components/ui';
import { familyLabel, fmtDate, fmtDateTime } from '../labels';

export function MasterDataPage() {
  const s = useUi();
  const { t } = useTranslation('pages');
  const qc = useQueryClient();
  const { me } = useAuth();
  const actors = useQuery({ queryKey: ['actors'], queryFn: () => api.listActors() });
  const devices = useQuery({ queryKey: ['devices'], queryFn: () => api.listDevices() });
  const certs = useQuery({ queryKey: ['certificates'], queryFn: () => api.listCertificates() });
  const sync = useMutation({
    mutationFn: (entity: MasterSyncRequest['entity']) => api.syncMasterData({ entity }),
    onSuccess: () => {
      for (const k of ['actors', 'devices', 'certificates', 'sim']) void qc.invalidateQueries({ queryKey: [k] });
    },
  });
  const canSync = hasRole(me, 'Admin', 'RAReviewer');
  const syncBtn = (entity: MasterSyncRequest['entity'], text = t('masterData.syncEudamed')) =>
    canSync ? (
      <Button size="small" icon={<ArrowSync20Regular />} disabled={sync.isPending} onClick={() => sync.mutate(entity)}>
        {text}
      </Button>
    ) : undefined;

  return (
    <div className={s.page}>
      <PageHeader title={t('masterData.title')} subtitle={t('masterData.subtitle')} actions={syncBtn('ALL', t('masterData.syncAll'))} />
      <ErrorBar error={sync.error} />
      {sync.data && (
        <MessageBar intent="success">
          <MessageBarBody>
            {t('masterData.syncResult', { entity: sync.data.entity, pulled: sync.data.pulled, updated: sync.data.updated, at: fmtDateTime(sync.data.syncedAt) })}
          </MessageBarBody>
        </MessageBar>
      )}
      <Section title={t('masterData.actors')} actions={syncBtn('ACTOR')}>
        <ErrorBar error={actors.error} />
        {actors.isLoading && <Loading />}
        <Table size="small" aria-label={t('masterData.actors')}>
          <TableHeader>
            <TableRow>
              <TableHeaderCell>SRN</TableHeaderCell>
              <TableHeaderCell>{t('masterData.colRole')}</TableHeaderCell>
              <TableHeaderCell>{t('masterData.colName')}</TableHeaderCell>
              <TableHeaderCell>{t('masterData.colCountry')}</TableHeaderCell>
              <TableHeaderCell>{t('shared.status')}</TableHeaderCell>
              <TableHeaderCell>{t('masterData.colLastSync')}</TableHeaderCell>
            </TableRow>
          </TableHeader>
          <TableBody>
            {(actors.data ?? []).map((a) => (
              <TableRow key={a.srn}>
                <TableCell className={s.mono}>{a.srn}</TableCell>
                <TableCell>{a.role}</TableCell>
                <TableCell>{a.name}</TableCell>
                <TableCell>{a.country}</TableCell>
                <TableCell>
                  <Badge appearance="tint" color={a.status === 'ACTIVE' ? 'success' : 'warning'}>
                    {a.status}
                  </Badge>
                </TableCell>
                <TableCell>{fmtDateTime(a.lastSyncedAt)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Section>
      <Section title={t('masterData.devices')} actions={syncBtn('DEVICE')}>
        <ErrorBar error={devices.error} />
        {devices.isLoading && <Loading />}
        <Table size="small" aria-label={t('masterData.devices')}>
          <TableHeader>
            <TableRow>
              <TableHeaderCell>{t('masterData.colTradeName')}</TableHeaderCell>
              <TableHeaderCell>{t('masterData.colFamily')}</TableHeaderCell>
              <TableHeaderCell>Basic UDI-DI</TableHeaderCell>
              <TableHeaderCell>UDI-DI</TableHeaderCell>
              <TableHeaderCell>{t('masterData.colClass')}</TableHeaderCell>
              <TableHeaderCell>{t('masterData.colMarkets')}</TableHeaderCell>
              <TableHeaderCell>EUDAMED</TableHeaderCell>
            </TableRow>
          </TableHeader>
          <TableBody>
            {(devices.data ?? []).map((d) => (
              <TableRow key={d.udiDi}>
                <TableCell>
                  <AppLink to={`/products/${d.udiDi}`}>{d.tradeName}</AppLink>
                </TableCell>
                <TableCell>{familyLabel[d.family]}</TableCell>
                <TableCell className={s.mono}>{d.basicUdiDi}</TableCell>
                <TableCell className={s.mono}>{d.udiDi}</TableCell>
                <TableCell>{d.riskClass}</TableCell>
                <TableCell>{d.markets.join(', ')}</TableCell>
                <TableCell>
                  <Badge appearance="tint" color={d.registered ? 'success' : 'danger'}>
                    {d.registered ? t('masterData.registered') : t('masterData.notRegistered')}
                  </Badge>
                  {d.legacy && (
                    <Badge appearance="tint" color="informative">
                      Legacy
                    </Badge>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Section>
      <Section title={t('masterData.certificates')} actions={syncBtn('CERTIFICATE')}>
        <ErrorBar error={certs.error} />
        {certs.isLoading && <Loading />}
        <Table size="small" aria-label={t('masterData.certificates')}>
          <TableHeader>
            <TableRow>
              <TableHeaderCell>{t('masterData.colCertificate')}</TableHeaderCell>
              <TableHeaderCell>{t('masterData.colNb')}</TableHeaderCell>
              <TableHeaderCell>{t('masterData.colType')}</TableHeaderCell>
              <TableHeaderCell>{t('masterData.colValidUntil')}</TableHeaderCell>
              <TableHeaderCell>Basic UDI-DIs</TableHeaderCell>
              <TableHeaderCell>{t('shared.status')}</TableHeaderCell>
            </TableRow>
          </TableHeader>
          <TableBody>
            {(certs.data ?? []).map((c) => (
              <TableRow key={c.certificateNumber}>
                <TableCell className={s.mono}>{c.certificateNumber}</TableCell>
                <TableCell>
                  {c.nbNumber} {c.nbName && <Text className={s.muted}>{c.nbName}</Text>}
                </TableCell>
                <TableCell>{c.type}</TableCell>
                <TableCell>{fmtDate(c.validUntil)}</TableCell>
                <TableCell className={s.mono}>{c.basicUdiDis.join(', ')}</TableCell>
                <TableCell>
                  <Badge appearance="tint" color={c.status === 'VALID' ? 'success' : 'danger'}>
                    {c.status}
                  </Badge>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Section>
    </div>
  );
}
