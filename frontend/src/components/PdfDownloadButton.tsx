import { useState } from 'react';
import { Button, type ButtonProps } from '@fluentui/react-components';
import { ArrowDownload20Regular } from '@fluentui/react-icons';
import type { BlobDownload } from '../api/types';
import { saveBlob } from '../docUtils';
import { useTranslation } from 'react-i18next';
import { errorMessage } from '../api/errors';

/** Lädt eine Datei als Blob (mit Auth-Header) und speichert sie unter dem Server-Dateinamen. */
export function PdfDownloadButton({
  load,
  label,
  appearance,
  size,
}: {
  load: () => Promise<BlobDownload>;
  label?: string;
  appearance?: ButtonProps['appearance'];
  size?: ButtonProps['size'];
}) {
  const { t } = useTranslation('case');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      saveBlob(await load());
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const btn = (
    <Button icon={<ArrowDownload20Regular />} appearance={appearance} size={size} disabled={busy} onClick={run}>
      {busy ? t('pdf.generating') : label ?? t('pdf.download')}
    </Button>
  );
  return (
    <span style={{ display: 'inline-flex', flexDirection: 'column', gap: 4 }}>
      {btn}
      {error && (
        <span role="alert" style={{ color: 'var(--colorPaletteRedForeground1)', fontSize: 12, maxWidth: 320 }}>
          {error}
        </span>
      )}
    </span>
  );
}
