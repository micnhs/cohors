import { useEffect, useState, type CSSProperties, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { tr } from '../i18n';

export const BRAND = {
  name: 'Cohors',
  product: 'Cohors – PMS prototype',
  get footer() {
    return tr('common:brand.footer');
  },
  icon: '/brand/cohors-icon.png',
  iconDark: '/brand/cohors-icon-dark.png',
  full: '/brand/cohors-logo-full.png',
  videoWebm: '/brand/cohors-logo-animation.webm',
  videoMp4: '/brand/cohors-logo-animation.mp4',
};

export function usePrefersReducedMotion(): boolean {
  const query = '(prefers-reduced-motion: reduce)';
  const get = () => (typeof window !== 'undefined' && typeof window.matchMedia === 'function' ? window.matchMedia(query).matches : false);
  const [reduced, setReduced] = useState(get);
  useEffect(() => {
    if (typeof window.matchMedia !== 'function') return;
    const mq = window.matchMedia(query);
    const on = () => setReduced(mq.matches);
    mq.addEventListener?.('change', on);
    return () => mq.removeEventListener?.('change', on);
  }, []);
  return reduced;
}

/** Logo-Animation (stumm, Endlosschleife); bei „Bewegung reduzieren“ statisches Logo. */
export function BrandAnimation({ size = 240, style }: { size?: number; style?: CSSProperties }) {
  const reduced = usePrefersReducedMotion();
  const { t } = useTranslation('common');
  const box: CSSProperties = { width: size, height: size, objectFit: 'contain', ...style };
  if (reduced) return <img src={BRAND.full} alt={t('brand.logoAlt')} style={box} data-testid="brand-static" />;
  return (
    <video
      autoPlay
      muted
      loop
      playsInline
      poster={BRAND.full}
      aria-label={t('brand.logoAnimation')}
      style={{ ...box, objectFit: 'cover', background: '#fff', borderRadius: 8 }}
      data-testid="brand-video"
    >
      <source src={BRAND.videoWebm} type="video/webm" />
      <source src={BRAND.videoMp4} type="video/mp4" />
    </video>
  );
}

/** Startbildschirm während der Anmeldung. */
export function BrandSplash({ children }: { children?: ReactNode }) {
  const { t } = useTranslation('common');
  return (
    <div
      style={{
        minHeight: '100vh',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 16,
        background: 'linear-gradient(180deg, #ffffff 0%, #E2E5F1 100%)',
        color: 'var(--cohors-navy, #13224A)',
        padding: 24,
        textAlign: 'center',
      }}
    >
      <BrandAnimation size={260} />
      <div style={{ fontSize: 15, fontWeight: 600 }}>{t('brand.tagline')}</div>
      {children}
      <footer style={{ marginTop: 24, fontSize: 12, opacity: 0.75 }}>{BRAND.footer}</footer>
    </div>
  );
}
