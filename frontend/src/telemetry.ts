import { config } from './config';

/** Application Insights (OpenTelemetry-kompatible W3C-Korrelation) – nur aktiv, wenn ein Connection String konfiguriert ist. */
export async function initTelemetry(): Promise<void> {
  if (!config.appInsightsConnectionString) return;
  try {
    const { ApplicationInsights, DistributedTracingModes } = await import('@microsoft/applicationinsights-web');
    const ai = new ApplicationInsights({
      config: {
        connectionString: config.appInsightsConnectionString,
        enableAutoRouteTracking: true,
        enableCorsCorrelation: true,
        enableRequestHeaderTracking: true,
        enableResponseHeaderTracking: true,
        distributedTracingMode: DistributedTracingModes.W3C,
        disableCookiesUsage: true,
      },
    });
    ai.loadAppInsights();
    ai.addTelemetryInitializer((item) => {
      item.tags = item.tags ?? {};
      item.tags['ai.cloud.role'] = 'pms-frontend';
    });
    ai.trackPageView();
  } catch (e) {
    console.warn('Application Insights konnte nicht initialisiert werden', e);
  }
}
