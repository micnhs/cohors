import { Route, Routes } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useUserLanguageSync } from './i18n/preferences';
import { MessageBar, MessageBarBody, Spinner } from '@fluentui/react-components';
import { Layout } from './components/Layout';
import { BrandSplash } from './components/Brand';
import { useAuth } from './auth/AuthProvider';
import { DashboardPage } from './pages/DashboardPage';
import { SignalsPage } from './pages/SignalsPage';
import { CasesPage } from './pages/CasesPage';
import { CaseDetailPage } from './pages/CaseDetailPage';
import { ReportEditorPage } from './pages/ReportEditorPage';
import { DeadlinesPage } from './pages/DeadlinesPage';
import { PmsReportsPage } from './pages/PmsReportsPage';
import { MasterDataPage } from './pages/MasterDataPage';
import { EudamedSimPage } from './pages/EudamedSimPage';
import { KnowledgePage } from './pages/KnowledgePage';
import { LearningDashboardPage } from './pages/LearningDashboardPage';
import { ProposalsPage } from './pages/ProposalsPage';
import { GoldSetPage } from './pages/GoldSetPage';
import { ProductListPage, ProductTechnicalPage } from './technical/ProductTechnicalPage';
import { FsnInboxPage } from './pages/FsnInboxPage';
import { FsnDetailPage } from './pages/FsnDetailPage';
import { MasterDataDeltasPage } from './pages/MasterDataDeltasPage';
import { LiteratureInboxPage } from './pages/LiteratureInboxPage';
import { LiteratureHitPage } from './pages/LiteratureHitPage';
import { LiteratureLiveSearchPage } from './pages/LiteratureLiveSearchPage';
import { LiteratureProfilesPage } from './pages/LiteratureProfilesPage';

function NotFound() {
  const { t } = useTranslation('common');
  return <p>{t('app.notFound')}</p>;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<DashboardPage />} />
        <Route path="signals" element={<SignalsPage />} />
        <Route path="cases" element={<CasesPage />} />
        <Route path="cases/:id" element={<CaseDetailPage />} />
        <Route path="cases/:id/reports/:reportId" element={<ReportEditorPage />} />
        <Route path="deadlines" element={<DeadlinesPage />} />
        <Route path="knowledge" element={<KnowledgePage />} />
        <Route path="pms-reports" element={<PmsReportsPage />} />
        <Route path="master-data" element={<MasterDataPage />} />
        <Route path="learning/dashboard" element={<LearningDashboardPage />} />
        <Route path="learning/proposals" element={<ProposalsPage />} />
        <Route path="learning/gold" element={<GoldSetPage />} />
        <Route path="eudamed-sim" element={<EudamedSimPage />} />
        <Route path="products" element={<ProductListPage />} />
        <Route path="products/:productId" element={<ProductTechnicalPage />} />
        <Route path="fsn" element={<FsnInboxPage />} />
        <Route path="fsn/:id" element={<FsnDetailPage />} />
        <Route path="eudamed-deltas" element={<MasterDataDeltasPage />} />
        <Route path="literature" element={<LiteratureInboxPage />} />
        <Route path="literature/hits/:id" element={<LiteratureHitPage />} />
        <Route path="literature/live" element={<LiteratureLiveSearchPage />} />
        <Route path="literature/profiles" element={<LiteratureProfilesPage />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}

export function App() {
  const auth = useAuth();
  const { t, i18n } = useTranslation('common');
  useUserLanguageSync();
  if (auth.loading)
    return (
      <BrandSplash>
        <Spinner size="small" label={t('app.signingIn')} />
      </BrandSplash>
    );
  if (auth.error)
    return (
      <BrandSplash>
        <MessageBar intent="error">
          <MessageBarBody>{t('app.signInFailed', { error: auth.error })}</MessageBarBody>
        </MessageBar>
      </BrandSplash>
    );
  // key = language → all pages re-render (incl. label maps read outside hooks) on language switch
  return <AppRoutes key={i18n.language} />;
}
