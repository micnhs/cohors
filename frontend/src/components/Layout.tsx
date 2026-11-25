import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  Badge,
  Button,
  MessageBar,
  MessageBarActions,
  MessageBarBody,
  MessageBarTitle,
  Select,
  Text,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import {
  AlertUrgent20Regular,
  ArrowExit20Regular,
  BranchFork20Regular,
  ArrowSync20Regular,
  BookSearch20Regular,
  ShieldError20Regular,
  ChartMultiple20Regular,
  CloudArrowUp20Regular,
  DataTrending20Regular,
  Database20Regular,
  DocumentData20Regular,
  DocumentSearch20Regular,
  Home20Regular,
  MailInbox20Regular,
  Ribbon20Regular,
  TaskListLtr20Regular,
  Timer20Regular,
} from '@fluentui/react-icons';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { LanguageSwitch } from '../i18n/preferences';
import { api } from '../api';
import { config } from '../config';
import { useAuth } from '../auth/AuthProvider';
import { DEMO_USERS } from '../auth/demoUsers';
import { roleLabel } from '../labels';
import { BRAND } from './Brand';

const useStyles = makeStyles({
  root: { display: 'grid', gridTemplateColumns: '232px 1fr', gridTemplateRows: '56px 1fr', minHeight: '100vh' },
  header: {
    gridColumn: '1 / 3',
    display: 'flex',
    alignItems: 'center',
    gap: '16px',
    padding: '0 16px',
    background: tokens.colorBrandBackground,
    color: tokens.colorNeutralForegroundOnBrand,
  },
  brand: { display: 'flex', alignItems: 'center', gap: '10px', flexGrow: 1, minWidth: 0, color: 'inherit', textDecoration: 'none' },
  brandLogo: { width: '38px', height: '38px', flexShrink: 0 },
  brandName: { fontWeight: tokens.fontWeightBold, fontSize: tokens.fontSizeBase500, letterSpacing: '0.3px' },
  brandSub: { fontSize: tokens.fontSizeBase200, opacity: 0.85, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', borderLeft: '2px solid #C0612E', paddingLeft: '10px' },
  footer: { marginTop: 'auto', paddingTop: '16px', color: tokens.colorNeutralForeground3, fontSize: tokens.fontSizeBase200, textAlign: 'center' },
  nav: {
    background: tokens.colorNeutralBackground2,
    borderRight: `1px solid ${tokens.colorNeutralStroke2}`,
    padding: '12px 8px',
    display: 'flex',
    flexDirection: 'column',
    gap: '2px',
  },
  navItem: {
    display: 'flex',
    alignItems: 'center',
    gap: '10px',
    padding: '8px 12px',
    borderRadius: tokens.borderRadiusMedium,
    color: tokens.colorNeutralForeground2,
    textDecoration: 'none',
    ':hover': { background: tokens.colorNeutralBackground2Hover },
  },
  navActive: {
    background: tokens.colorNeutralBackground1Selected,
    color: tokens.colorBrandForeground1,
    fontWeight: tokens.fontWeightSemibold,
  },
  navGroup: { padding: '12px 12px 4px', color: tokens.colorNeutralForeground3, fontSize: tokens.fontSizeBase200 },
  main: { padding: '20px 24px', overflow: 'auto', background: tokens.colorNeutralBackground3, display: 'flex', flexDirection: 'column', gap: '12px' },
  user: { display: 'flex', alignItems: 'center', gap: '8px' },
  userSelect: { minWidth: '260px' },
});

// label/group = i18n keys in namespace `common` (nav.*)
const NAV: { to: string; label: string; icon: ReactNode; group?: string }[] = [
  { to: '/', label: 'nav.dashboard', icon: <Home20Regular /> },
  { to: '/signals', label: 'nav.signals', icon: <MailInbox20Regular />, group: 'nav.groupVigilance' },
  { to: '/cases', label: 'nav.cases', icon: <TaskListLtr20Regular /> },
  { to: '/deadlines', label: 'nav.deadlines', icon: <Timer20Regular /> },
  { to: '/knowledge', label: 'nav.knowledge', icon: <DocumentSearch20Regular /> },
  { to: '/pms-reports', label: 'nav.pmsReports', icon: <ChartMultiple20Regular />, group: 'nav.groupPms' },
  { to: '/master-data', label: 'nav.masterData', icon: <Database20Regular /> },
  { to: '/products', label: 'nav.products', icon: <DocumentData20Regular /> },
  { to: '/learning/dashboard', label: 'nav.learningDashboard', icon: <DataTrending20Regular />, group: 'nav.groupLearning' },
  { to: '/learning/proposals', label: 'nav.proposals', icon: <BranchFork20Regular /> },
  { to: '/learning/gold', label: 'nav.gold', icon: <Ribbon20Regular /> },
  { to: '/fsn', label: 'nav.fsn', icon: <ShieldError20Regular />, group: 'nav.groupMarket' },
  { to: '/literature', label: 'nav.literature', icon: <BookSearch20Regular /> },
  { to: '/eudamed-deltas', label: 'nav.eudamedDeltas', icon: <ArrowSync20Regular /> },
  { to: '/eudamed-sim', label: 'nav.eudamedSim', icon: <CloudArrowUp20Regular />, group: 'nav.groupIntegration' },
];

function AlertsBanner() {
  const navigate = useNavigate();
  const { t } = useTranslation('common');
  const { data } = useQuery({ queryKey: ['alerts'], queryFn: () => api.listAlerts(), refetchInterval: 60_000 });
  const top = (data ?? []).filter((a) => a.level !== 'INFO').slice(0, 2);
  const more = (data ?? []).filter((a) => a.level !== 'INFO').length - top.length;
  if (!top.length) return null;
  return (
    <>
      {top.map((a) => (
        <MessageBar key={a.id} intent={a.level === 'CRITICAL' ? 'error' : 'warning'} icon={<AlertUrgent20Regular />}>
          <MessageBarBody>
            <MessageBarTitle>Deadline-Watch</MessageBarTitle>
            {a.message}
            {more > 0 && a === top[top.length - 1] ? ` ${t('alerts.more', { count: more })}` : ''}
          </MessageBarBody>
          <MessageBarActions>
            {a.caseId ? (
              <Button size="small" onClick={() => navigate(`/cases/${a.caseId}`)}>
                {t('alerts.toCase')}
              </Button>
            ) : (
              <Button size="small" onClick={() => navigate('/deadlines')}>
                {t('alerts.deadlines')}
              </Button>
            )}
          </MessageBarActions>
        </MessageBar>
      ))}
    </>
  );
}

function UserBox() {
  const s = useStyles();
  const { t } = useTranslation('common');
  const auth = useAuth();
  if (auth.mode === 'demo') {
    return (
      <div className={s.user}>
        <Badge appearance="outline" color="informative" style={{ color: 'white', borderColor: 'white' }}>
          {t('user.demoLogin')}
        </Badge>
        <Select
          className={s.userSelect}
          aria-label={t('user.demoUser')}
          value={auth.me?.id}
          onChange={(_, d) => auth.switchDemoUser(d.value)}
        >
          {DEMO_USERS.map((u) => (
            <option key={u.id} value={u.id}>
              {u.displayName} – {u.roles.map((r) => roleLabel[r]).join(', ')}
            </option>
          ))}
        </Select>
      </div>
    );
  }
  return (
    <div className={s.user}>
      <Text>
        {auth.me?.displayName} · {auth.me?.roles.map((r) => roleLabel[r]).join(', ') || t('user.noRole')}
      </Text>
      <Button appearance="subtle" icon={<ArrowExit20Regular />} onClick={auth.logout} style={{ color: 'white' }}>
        {t('user.logout')}
      </Button>
    </div>
  );
}

export function Layout() {
  const s = useStyles();
  const { t } = useTranslation('common');
  return (
    <div className={s.root}>
      <header className={s.header}>
        <NavLink to="/" className={s.brand} aria-label={t('brand.home')}>
          <img src={BRAND.iconDark} alt="" className={s.brandLogo} />
          <span className={s.brandName}>{BRAND.name}</span>
          <span className={s.brandSub}>{t('brand.sub')}</span>
        </NavLink>
        {config.useMock && (
          <Badge appearance="filled" color="warning">
            {t('app.mockData')}
          </Badge>
        )}
        <LanguageSwitch />
        <UserBox />
      </header>
      <nav className={s.nav} aria-label={t('nav.main')}>
        {NAV.map((n) => (
          <div key={n.to}>
            {n.group && <div className={s.navGroup}>{t(n.group)}</div>}
            <NavLink to={n.to} end={n.to === '/'} className={({ isActive }) => mergeClasses(s.navItem, isActive && s.navActive)}>
              {n.icon}
              {t(n.label)}
            </NavLink>
          </div>
        ))}
      </nav>
      <main className={s.main}>
        <AlertsBanner />
        <Outlet />
        <footer className={s.footer}>{BRAND.footer}</footer>
      </main>
    </div>
  );
}
