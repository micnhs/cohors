import { useEffect, useState } from 'react';
import { Badge, Button, Table, TableBody, TableCell, TableHeader, TableHeaderCell, TableRow, Text, tokens } from '@fluentui/react-components';
import { Open20Regular } from '@fluentui/react-icons';
import { useTranslation } from 'react-i18next';
import { fetchDocumentUrl, runStatusColor, type AuditEntry, type ConnectorRun } from '../api/connectors';
import { fmtDateTime } from '../labels';
import { ErrorBar, Loading, useUi } from './ui';

export function RunBadge({ run, label }: { run?: ConnectorRun | null; label?: string }) {
  const { t } = useTranslation('market');
  if (!run) return <Badge appearance="outline">{t('connector.noRun')}</Badge>;
  return (
    <Badge appearance="tint" color={runStatusColor(run.status)} title={run.error ?? undefined}>
      {label ? `${label}: ` : ''}
      {run.status === 'RUNNING' ? t('connector.running') : run.status} · {fmtDateTime(run.finishedAt ?? run.startedAt)}
    </Badge>
  );
}

export function runStatsText(run?: ConnectorRun | null) {
  if (!run) return '';
  const st = run.stats ?? {};
  const parts = Object.entries(st)
    .filter(([, v]) => typeof v === 'number' && v > 0)
    .map(([k, v]) => `${k} ${v}`);
  return parts.join(' · ');
}

/**
 * Zeigt das gespeicherte Originaldokument der Quelle (PDF/HTML/JSON/XML).
 * HTML Dritter läuft im sandboxed iframe (keine Skripte); JSON/XML als Text.
 */
export function SourceDocument({ path, height = 640 }: { path: string; height?: number }) {
  const s = useUi();
  const { t } = useTranslation('market');
  const [doc, setDoc] = useState<{ url: string; type: string } | null>(null);
  const [text, setText] = useState<string | null>(null);
  const [err, setErr] = useState<unknown>(null);
  useEffect(() => {
    let url: string | undefined;
    let cancelled = false;
    setDoc(null);
    setText(null);
    setErr(null);
    fetchDocumentUrl(path)
      .then(async (d) => {
        url = d.url;
        if (cancelled) return;
        if (!d.type.includes('pdf') && !d.type.includes('html')) {
          const raw = await (await fetch(d.url)).text();
          let pretty = raw;
          if (d.type.includes('json')) {
            try {
              pretty = JSON.stringify(JSON.parse(raw), null, 2);
            } catch {
              /* raw */
            }
          }
          if (!cancelled) setText(pretty);
        }
        if (!cancelled) setDoc(d);
      })
      .catch((e) => !cancelled && setErr(e));
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [path]);
  if (err) return <ErrorBar error={err} title={t('connector.originalDocument')} />;
  if (!doc) return <Loading label={t('connector.loadingDocument')} />;
  const frame = { width: '100%', height, border: `1px solid ${tokens.colorNeutralStroke2}`, borderRadius: 4, background: 'white' };
  return (
    <div className={s.sectionGap}>
      <div className={s.row}>
        <Text size={200} className={s.muted}>
          {t('connector.storedOriginal', { type: doc.type || t('connector.unknownType') })}
        </Text>
        <Button size="small" icon={<Open20Regular />} as="a" href={doc.url} target="_blank" rel="noreferrer">
          {t('connector.openInNewTab')}
        </Button>
      </div>
      {text !== null ? (
        <pre className={s.pre} style={{ maxHeight: height }}>
          {text.slice(0, 200_000)}
        </pre>
      ) : doc.type.includes('pdf') ? (
        <iframe title={t('connector.documentPdf')} src={doc.url} style={frame} />
      ) : (
        <iframe title={t('connector.documentHtml')} src={doc.url} sandbox="" style={frame} />
      )}
    </div>
  );
}

export function AuditList({ items }: { items: AuditEntry[] }) {
  const s = useUi();
  const { t } = useTranslation('market');
  if (!items.length) return <Text className={s.muted}>{t('connector.noEntries')}</Text>;
  return (
    <Table size="extra-small" aria-label={t('connector.auditTrail')}>
      <TableHeader>
        <TableRow>
          <TableHeaderCell>{t('connector.colTime')}</TableHeaderCell>
          <TableHeaderCell>{t('connector.colEvent')}</TableHeaderCell>
          <TableHeaderCell>{t('connector.colActor')}</TableHeaderCell>
          <TableHeaderCell>{t('connector.colStatus')}</TableHeaderCell>
          <TableHeaderCell>{t('connector.colJustification')}</TableHeaderCell>
          <TableHeaderCell>{t('connector.colLedgerHash')}</TableHeaderCell>
        </TableRow>
      </TableHeader>
      <TableBody>
        {items.map((a, i) => (
          <TableRow key={i}>
            <TableCell>{fmtDateTime(a.at)}</TableCell>
            <TableCell className={s.mono}>{a.eventType}</TableCell>
            <TableCell>
              {a.actor}
              {a.actorRole ? ` (${a.actorRole})` : ''}
            </TableCell>
            <TableCell>{a.fromStatus || a.toStatus ? `${a.fromStatus ?? '–'} → ${a.toStatus ?? '–'}` : '–'}</TableCell>
            <TableCell>{a.justification ?? '–'}</TableCell>
            <TableCell className={s.mono} title={a.recordHash ?? undefined}>
              {a.recordHash ? `${a.recordHash.slice(0, 12)}…` : '–'}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
