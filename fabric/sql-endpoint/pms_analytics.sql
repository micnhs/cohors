/* =====================================================================================================================
   Cohors PMS – analytics views in the SQL analytics endpoint of the mirrored Azure SQL database.

   Chain:  Azure SQL (pms.*, ledger tables)  --Mirroring (continuous)-->  OneLake Delta (pms.*)
           --> these views (schema pms_analytics)  --> Semantic model PmsAnalytics (Direct Lake + DQ result views)
           --> Fabric Data Agent / Power BI / backend (FABRIC_ANALYTICS_ENABLED)

   Single calculation basis: the views reproduce backend/app/stats.py + services/trend.py + agents/tools.event_series
   exactly (verified by backend/tests/test_fabric_consistency.py on the seed data):
     * countable signals: not a duplicate, not evaluation data, source HOSPITAL | PATIENT | EUDAMED, event_date set
     * cleansing: markets/IMDRF codes trimmed + upper-cased, quarters from event_date / period_start (UTC)
     * exposure: implants per quarter (lot_exposure.period_start in the quarter), not cumulative
     * rate per 1,000 implants, baseline = previous <baseline_quarters> quarters (default 8)
     * exact one-sided Poisson test (CDF via log-factorial spine), CUSUM (k = 0.5) with reset at 0:
           S_t = max(0, S_{t-1} + z_t - k)  ==  C_t - min(0, min_{j<=t} C_j),  C_t = SUM(z - k)   (Lindley closed form)
     * breach - same rounding points as stats.rate_per_1000 / poisson_exact_test / cusum:
           THRESHOLD  ROUND(rate, 4) > threshold
           POISSON    ROUND(p, 6) < (threshold < 1 ? threshold : alpha)
           CUSUM      (S_last > h AND no earlier S > h, i.e. first alarm in the current quarter) OR ROUND(S_last, 4) > h,
                      h = threshold (NULL/0 -> 4.0)
       Residual difference: Python rounds exact binary ties half-to-even, T-SQL/DAX half away from zero; only a value
       exactly on the tie at the cut-off digit is affected, and the consistency test would show it.
   The exact Garwood 95 % CI of the rate is computed by the consumer from the counts (gamma quantiles; DAX/backend).
   Freshness (review B5, section at the end): v_replication_watermark feeds the backend's freshness gate,
   v_data_freshness the data state shown by Power BI and the data agent.

   Portable T-SQL subset on purpose (no recursive CTEs, no PERCENTILE, no DATEADD): the same file runs unchanged in the
   Fabric SQL analytics endpoint and - via a thin shim - on SQLite in the backend test suite.
   Deploy: paste into the SQL analytics endpoint query editor or run fabric/scripts/deploy_sql_views.py.
   Batches are separated by GO.
   ===================================================================================================================== */

IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = 'pms_analytics') EXEC('CREATE SCHEMA pms_analytics');
GO

/* ---- spines ------------------------------------------------------------------------------------------------------ */
CREATE OR ALTER VIEW pms_analytics.v_quarter_offset AS
SELECT o.quarter_offset,
       c.current_quarter_key - o.quarter_offset AS quarter_key,
       CONCAT((c.current_quarter_key - o.quarter_offset) / 4, '-Q', (c.current_quarter_key - o.quarter_offset) % 4 + 1) AS period
FROM (SELECT 0 AS quarter_offset UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4
      UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL SELECT 8) o
CROSS JOIN (SELECT YEAR(GETUTCDATE()) * 4 + (MONTH(GETUTCDATE()) - 1) / 3 AS current_quarter_key) c;
GO

-- 0..999 with ln(n!) for the exact Poisson CDF (quarterly event counts per indicator are far below 1,000)
CREATE OR ALTER VIEW pms_analytics.v_numbers AS
SELECT x.n,
       SUM(LOG(CASE WHEN x.n < 2 THEN 1 ELSE x.n END)) OVER (ORDER BY x.n ROWS UNBOUNDED PRECEDING) AS log_factorial
FROM (SELECT d1.d + 10 * d2.d + 100 * d3.d AS n
      FROM (SELECT 0 AS d UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4 UNION ALL SELECT 5
            UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL SELECT 8 UNION ALL SELECT 9) d1
      CROSS JOIN (SELECT 0 AS d UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4 UNION ALL SELECT 5
            UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL SELECT 8 UNION ALL SELECT 9) d2
      CROSS JOIN (SELECT 0 AS d UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4 UNION ALL SELECT 5
            UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL SELECT 8 UNION ALL SELECT 9) d3) x;
GO

/* ---- cleansing ------------------------------------------------------------------------------------------------------ */
CREATE OR ALTER VIEW pms_analytics.v_signal_countable AS
SELECT s.signal_id, s.device_id, d.device_family, s.lot_id,
       NULLIF(UPPER(LTRIM(RTRIM(s.imdrf_code))), '') AS imdrf_code,
       s.is_serious,
       NULLIF(UPPER(LTRIM(RTRIM(s.jurisdiction))), '') AS market,
       s.source, s.event_date,
       YEAR(s.event_date) * 4 + (MONTH(s.event_date) - 1) / 3 AS quarter_key
FROM pms.signal s
JOIN pms.device_master d ON d.device_id = s.device_id
WHERE s.duplicate_of_signal_id IS NULL
  AND COALESCE(s.is_eval_data, 0) = 0
  AND s.source IN ('HOSPITAL', 'PATIENT', 'EUDAMED')
  AND s.event_date IS NOT NULL;
GO

CREATE OR ALTER VIEW pms_analytics.v_exposure_countable AS
SELECT e.lot_id, l.device_id, d.device_family,
       NULLIF(UPPER(LTRIM(RTRIM(e.market))), '') AS market,
       e.period_start,
       YEAR(e.period_start) * 4 + (MONTH(e.period_start) - 1) / 3 AS quarter_key,
       e.units_implanted
FROM pms.lot_exposure e
JOIN pms.lot l ON l.lot_id = e.lot_id
JOIN pms.device_master d ON d.device_id = l.device_id;
GO

/* ---- aggregates ---------------------------------------------------------------------------------------------------- */
CREATE OR ALTER VIEW pms_analytics.v_event_quarter AS
SELECT device_family, imdrf_code, is_serious, market, quarter_key, COUNT(*) AS events
FROM pms_analytics.v_signal_countable
GROUP BY device_family, imdrf_code, is_serious, market, quarter_key;
GO

CREATE OR ALTER VIEW pms_analytics.v_exposure_quarter AS
SELECT device_family, market, quarter_key, SUM(units_implanted) AS exposure
FROM pms_analytics.v_exposure_countable
GROUP BY device_family, market, quarter_key;
GO

-- all field reports per family and quarter (9-quarter window) - KPI "incident rate per 1,000 implants"
CREATE OR ALTER VIEW pms_analytics.v_family_rate_quarter AS
WITH fam AS (SELECT DISTINCT device_family FROM pms.device_master),
ev AS (SELECT device_family, quarter_key, SUM(events) AS events FROM pms_analytics.v_event_quarter
       GROUP BY device_family, quarter_key),
ex AS (SELECT device_family, quarter_key, SUM(exposure) AS exposure FROM pms_analytics.v_exposure_quarter
       GROUP BY device_family, quarter_key)
SELECT f.device_family, q.quarter_offset, q.quarter_key, q.period,
       COALESCE(ev.events, 0) AS events, COALESCE(ex.exposure, 0) AS exposure,
       CASE WHEN COALESCE(ex.exposure, 0) > 0
            THEN ROUND(CAST(COALESCE(ev.events, 0) AS float) / ex.exposure * 1000, 4) END AS rate_per_1000
FROM fam f
CROSS JOIN pms_analytics.v_quarter_offset q
LEFT JOIN ev ON ev.device_family = f.device_family AND ev.quarter_key = q.quarter_key
LEFT JOIN ex ON ex.device_family = f.device_family AND ex.quarter_key = q.quarter_key;
GO

/* ---- PMS-plan indicators (Art. 88 MDR trend reporting) ------------------------------------------------------------ */
CREATE OR ALTER VIEW pms_analytics.v_indicator_series AS
WITH ind AS (
    SELECT indicator_id, code, name, method, threshold, alpha, baseline_quarters, device_family,
           NULLIF(UPPER(LTRIM(RTRIM(imdrf_code))), '') AS imdrf_code,
           NULLIF(UPPER(LTRIM(RTRIM(market))), '') AS market,
           serious_only, plan_version
    FROM pms.pms_plan_indicator),
win AS (
    SELECT i.indicator_id, i.code, i.device_family, i.imdrf_code, i.market, i.serious_only,
           q.quarter_offset, q.quarter_key, q.period
    FROM ind i JOIN pms_analytics.v_quarter_offset q ON q.quarter_offset <= i.baseline_quarters),
ev AS (
    SELECT w.indicator_id, w.quarter_key, COUNT(s.signal_id) AS events
    FROM win w
    LEFT JOIN pms_analytics.v_signal_countable s
           ON s.device_family = w.device_family AND s.quarter_key = w.quarter_key
          AND (w.imdrf_code IS NULL OR s.imdrf_code = w.imdrf_code)
          AND (w.serious_only IS NULL OR s.is_serious = w.serious_only)
          AND (w.market IS NULL OR s.market = w.market)
    GROUP BY w.indicator_id, w.quarter_key),
ex AS (
    SELECT w.indicator_id, w.quarter_key, COALESCE(SUM(x.units_implanted), 0) AS exposure
    FROM win w
    LEFT JOIN pms_analytics.v_exposure_countable x
           ON x.device_family = w.device_family AND x.quarter_key = w.quarter_key
          AND (w.market IS NULL OR x.market = w.market)
    GROUP BY w.indicator_id, w.quarter_key)
SELECT i.indicator_id, i.code AS indicator, i.name, i.method, i.threshold, i.alpha, i.baseline_quarters,
       i.device_family, i.imdrf_code, i.market, i.serious_only, i.plan_version,
       w.quarter_offset, w.quarter_key, w.period,
       ev.events, ex.exposure,
       CASE WHEN ex.exposure > 0 THEN ROUND(CAST(ev.events AS float) / ex.exposure * 1000, 4) END AS rate_per_1000
FROM ind i
JOIN win w ON w.indicator_id = i.indicator_id
JOIN ev ON ev.indicator_id = w.indicator_id AND ev.quarter_key = w.quarter_key
JOIN ex ON ex.indicator_id = w.indicator_id AND ex.quarter_key = w.quarter_key;
GO

CREATE OR ALTER VIEW pms_analytics.v_indicator_baseline AS
SELECT b.indicator_id, b.baseline_events, b.baseline_exposure,
       CASE WHEN b.baseline_exposure > 0
            THEN CAST(b.baseline_events AS float) / b.baseline_exposure * 1000 END AS baseline_rate
FROM (SELECT indicator_id,
             SUM(CASE WHEN quarter_offset > 0 THEN events ELSE 0 END) AS baseline_events,
             SUM(CASE WHEN quarter_offset > 0 THEN exposure ELSE 0 END) AS baseline_exposure
      FROM pms_analytics.v_indicator_series
      GROUP BY indicator_id) b;
GO

-- standardised residuals and CUSUM path (k = 0.5, reset at 0 via the Lindley closed form)
CREATE OR ALTER VIEW pms_analytics.v_indicator_cusum AS
WITH z AS (
    SELECT s.indicator_id, s.indicator, s.quarter_key, s.period, s.events, s.exposure,
           COALESCE(b.baseline_rate, 0) * s.exposure / 1000 AS expected
    FROM pms_analytics.v_indicator_series s
    JOIN pms_analytics.v_indicator_baseline b ON b.indicator_id = s.indicator_id),
c AS (
    SELECT z.indicator_id, z.indicator, z.quarter_key, z.period, z.events, z.exposure, z.expected,
           CASE WHEN z.expected > 0 THEN (z.events - z.expected) / SQRT(z.expected)
                ELSE CAST(z.events AS float) END AS z_score
    FROM z),
cum AS (
    SELECT c.indicator_id, c.indicator, c.quarter_key, c.period, c.events, c.exposure, c.expected, c.z_score,
           SUM(c.z_score - 0.5) OVER (PARTITION BY c.indicator_id ORDER BY c.quarter_key ROWS UNBOUNDED PRECEDING) AS c_sum
    FROM c),
low AS (
    SELECT cum.indicator_id, cum.indicator, cum.quarter_key, cum.period, cum.events, cum.exposure, cum.expected,
           cum.z_score, cum.c_sum,
           MIN(cum.c_sum) OVER (PARTITION BY cum.indicator_id ORDER BY cum.quarter_key ROWS UNBOUNDED PRECEDING) AS c_min
    FROM cum)
SELECT indicator_id, indicator, quarter_key, period, events, exposure, expected, z_score,
       c_sum - CASE WHEN c_min < 0 THEN c_min ELSE 0 END AS cusum_s
FROM low;
GO

CREATE OR ALTER VIEW pms_analytics.v_trend_indicator_result AS
WITH cur AS (
    SELECT s.indicator_id, s.indicator, s.name, s.method, s.threshold, s.alpha, s.baseline_quarters, s.device_family,
           s.imdrf_code, s.market, s.serious_only, s.plan_version, s.period AS current_period,
           s.events AS current_events, s.exposure AS current_exposure,
           b.baseline_events, b.baseline_exposure, b.baseline_rate,
           CASE WHEN b.baseline_rate > 0 THEN b.baseline_rate * s.exposure / 1000 END AS lam
    FROM pms_analytics.v_indicator_series s
    JOIN pms_analytics.v_indicator_baseline b ON b.indicator_id = s.indicator_id
    WHERE s.quarter_offset = 0),
pois AS (
    SELECT cur.indicator_id,
           SUM(EXP(n.n * LOG(CASE WHEN cur.lam > 0 THEN cur.lam ELSE 1 END) - cur.lam - n.log_factorial)) AS cdf_below
    FROM cur JOIN pms_analytics.v_numbers n ON n.n < cur.current_events
    WHERE cur.lam > 0
    GROUP BY cur.indicator_id),
pv AS (
    SELECT cur.indicator_id, cur.indicator, cur.name, cur.method, cur.threshold, cur.alpha, cur.baseline_quarters,
           cur.device_family, cur.imdrf_code, cur.market, cur.serious_only, cur.plan_version, cur.current_period,
           cur.current_events, cur.current_exposure, cur.baseline_events, cur.baseline_exposure, cur.baseline_rate,
           cur.lam,
           CASE WHEN cur.baseline_rate IS NULL OR cur.baseline_rate <= 0 THEN NULL
                WHEN cur.current_events <= 0 THEN 1.0
                WHEN cur.lam <= 0 THEN 0.0
                WHEN 1 - COALESCE(p.cdf_below, 0) < 0 THEN 0.0
                WHEN 1 - COALESCE(p.cdf_below, 0) > 1 THEN 1.0
                ELSE 1 - COALESCE(p.cdf_below, 0) END AS p_raw
    FROM cur LEFT JOIN pois p ON p.indicator_id = cur.indicator_id),
lastq AS (
    SELECT k.indicator_id, k.quarter_key, k.cusum_s,
           MAX(k.quarter_key) OVER (PARTITION BY k.indicator_id) AS last_key
    FROM pms_analytics.v_indicator_cusum k),
cs AS (
    SELECT indicator_id,
           MAX(CASE WHEN quarter_key = last_key THEN cusum_s END) AS cusum_last,
           MAX(CASE WHEN quarter_key < last_key THEN cusum_s END) AS cusum_prev_max,
           MAX(cusum_s) AS cusum_max
    FROM lastq
    GROUP BY indicator_id),
r AS (
    SELECT pv.indicator_id, pv.indicator, pv.name, pv.method, pv.threshold, pv.alpha, pv.baseline_quarters,
           pv.plan_version, pv.device_family, pv.imdrf_code, pv.market, pv.serious_only, pv.current_period,
           pv.current_events, pv.current_exposure, pv.baseline_events, pv.baseline_exposure, pv.baseline_rate,
           CASE WHEN pv.current_exposure > 0
                THEN ROUND(CAST(pv.current_events AS float) / pv.current_exposure * 1000, 4) END AS current_rate_per_1000,
           ROUND(pv.p_raw, 6) AS p_value,
           CASE WHEN pv.p_raw IS NOT NULL THEN ROUND(pv.lam, 4) END AS expected,
           cs.cusum_last, cs.cusum_prev_max, cs.cusum_max,
           CASE WHEN pv.threshold IS NULL OR pv.threshold = 0 THEN 4.0 ELSE pv.threshold END AS cusum_h
    FROM pv LEFT JOIN cs ON cs.indicator_id = pv.indicator_id)
SELECT indicator_id, indicator, name, method, threshold, alpha, baseline_quarters, plan_version,
       device_family, imdrf_code, market, serious_only, current_period,
       current_events, current_exposure, current_rate_per_1000,
       baseline_events, baseline_exposure, ROUND(baseline_rate, 4) AS baseline_rate_per_1000,
       expected, p_value,
       cusum_last, cusum_max,
       CASE WHEN UPPER(method) = 'THRESHOLD' AND current_rate_per_1000 > threshold THEN 1
            WHEN UPPER(method) = 'POISSON' AND p_value < CASE WHEN threshold < 1 THEN threshold ELSE alpha END THEN 1
            WHEN UPPER(method) = 'CUSUM'
                 AND ((cusum_last > cusum_h AND (cusum_prev_max IS NULL OR cusum_prev_max <= cusum_h))
                      OR ROUND(cusum_last, 4) > cusum_h) THEN 1
            ELSE 0 END AS breach
FROM r;
GO

/* ---- operational KPI aggregates (dashboard / Power BI) ---------------------------------------------------------------
   Time-relative KPIs (deadlines at risk/overdue, median signal-to-decision, signals of the last 30 days, open alerts)
   stay real-time on Azure SQL: the deadline watch must not depend on mirroring latency or a capacity outage.         */
CREATE OR ALTER VIEW pms_analytics.v_kpi_open_cases_by_status AS
SELECT status, COUNT(*) AS cases
FROM pms.[case]
WHERE status NOT IN ('CLOSED', 'CLOSED_NOT_REPORTABLE') AND COALESCE(is_eval_data, 0) = 0
GROUP BY status;
GO

CREATE OR ALTER VIEW pms_analytics.v_kpi_submissions_by_ack AS
SELECT COALESCE(ack_code, '(pending)') AS ack_code, COUNT(*) AS submissions
FROM pms.submission
GROUP BY COALESCE(ack_code, '(pending)');
GO

-- human decisions on AI proposals (medical acceptances + RA reportability decisions) and AI overrides
CREATE OR ALTER VIEW pms_analytics.v_kpi_ai_override AS
SELECT COUNT(*) AS decisions,
       SUM(CASE WHEN ai_overridden = 1 THEN 1 ELSE 0 END) AS overridden
FROM (SELECT ai_overridden FROM pms.review_decision
      WHERE review_type = 'MEDICAL_REVIEW' AND action IN ('ACCEPT', 'ACCEPT_WITH_CHANGES')
      UNION ALL
      SELECT ai_overridden FROM pms.reportability_decision) d;
GO

/* ---- reporting KPIs (Power BI / data agent; MIR, FSCA, MTR, PSR, PSUR) -----------------------------------------------
   Reports and submissions of evaluation cases are excluded; periodic reports (PSR/PSUR, no case) always count.     */
CREATE OR ALTER VIEW pms_analytics.v_kpi_reports AS
SELECT r.report_type, r.status, COUNT(*) AS reports,
       SUM(CASE WHEN r.approved_at IS NOT NULL THEN 1 ELSE 0 END) AS approved
FROM pms.regulatory_report r
LEFT JOIN pms.[case] c ON c.case_id = r.case_id
WHERE COALESCE(c.is_eval_data, 0) = 0
GROUP BY r.report_type, r.status;
GO

-- submission turnaround per channel: acknowledged submissions and summed seconds until the acknowledgement
CREATE OR ALTER VIEW pms_analytics.v_kpi_submission_timing AS
SELECT s.channel, COUNT(*) AS submissions,
       SUM(CASE WHEN s.acknowledged_at IS NOT NULL THEN 1 ELSE 0 END) AS acknowledged,
       SUM(CASE WHEN s.acknowledged_at IS NOT NULL THEN DATEDIFF(second, s.submitted_at, s.acknowledged_at) ELSE 0 END) AS ack_seconds
FROM pms.submission s
JOIN pms.regulatory_report r ON r.report_id = s.report_id
LEFT JOIN pms.[case] c ON c.case_id = r.case_id
WHERE COALESCE(c.is_eval_data, 0) = 0
GROUP BY s.channel;
GO

-- RA reportability decisions per final category (share of reportable cases)
CREATE OR ALTER VIEW pms_analytics.v_kpi_reportability AS
SELECT d.final_category, COUNT(*) AS decisions,
       SUM(CASE WHEN d.is_reportable = 1 THEN 1 ELSE 0 END) AS reportable
FROM pms.reportability_decision d
JOIN pms.[case] c ON c.case_id = d.case_id
WHERE COALESCE(c.is_eval_data, 0) = 0
GROUP BY d.final_category;
GO

/* ---- replication freshness (review B5) ------------------------------------------------------------------------------
   v_replication_watermark: for every source table read by the views above, the row count and the sum of the per-row
   change counter change_count (1 on insert, +1 per update; maintained by the backend). The backend computes the same
   numbers on Azure SQL (fabric_analytics.source_watermark) and only uses Fabric when all tables match; otherwise the
   number comes from Azure SQL (calc_source = sql_fallback, reason mirror_stale). These tables have no deletes, so the
   pair only grows. review_decision / reportability_decision are append-only ledger tables without updates: the row
   count is exact. The table list must equal fabric_analytics.WATERMARK_TABLES (backend test).                         */
CREATE OR ALTER VIEW pms_analytics.v_replication_watermark AS
SELECT 'case' AS table_name, COUNT_BIG(*) AS row_count, SUM(CAST(COALESCE(change_count, 0) AS BIGINT)) AS change_sum
FROM pms.[case]
UNION ALL SELECT 'device_master', COUNT_BIG(*), SUM(CAST(COALESCE(change_count, 0) AS BIGINT)) FROM pms.device_master
UNION ALL SELECT 'lot', COUNT_BIG(*), SUM(CAST(COALESCE(change_count, 0) AS BIGINT)) FROM pms.lot
UNION ALL SELECT 'lot_exposure', COUNT_BIG(*), SUM(CAST(COALESCE(change_count, 0) AS BIGINT)) FROM pms.lot_exposure
UNION ALL SELECT 'pms_plan_indicator', COUNT_BIG(*), SUM(CAST(COALESCE(change_count, 0) AS BIGINT)) FROM pms.pms_plan_indicator
UNION ALL SELECT 'regulatory_report', COUNT_BIG(*), SUM(CAST(COALESCE(change_count, 0) AS BIGINT)) FROM pms.regulatory_report
UNION ALL SELECT 'reportability_decision', COUNT_BIG(*), CAST(0 AS BIGINT) FROM pms.reportability_decision
UNION ALL SELECT 'review_decision', COUNT_BIG(*), CAST(0 AS BIGINT) FROM pms.review_decision
UNION ALL SELECT 'signal', COUNT_BIG(*), SUM(CAST(COALESCE(change_count, 0) AS BIGINT)) FROM pms.signal
UNION ALL SELECT 'submission', COUNT_BIG(*), SUM(CAST(COALESCE(change_count, 0) AS BIGINT)) FROM pms.submission;
GO

-- Data state for Power BI / the data agent (measures Data As Of, Data Freshness, Last Change Replicated): the last
-- replicated heartbeat (pms.mirror_heartbeat, written by the backend when FABRIC_HEARTBEAT_SECONDS > 0) with its
-- tolerance, plus - informational only - the latest replicated business change. Without a heartbeat the state is
-- "unverified": the age of the last business event alone does not prove that mirroring is current.
CREATE OR ALTER VIEW pms_analytics.v_data_freshness AS
SELECT hb.beat_at AS heartbeat_at, hb.interval_seconds AS heartbeat_interval_seconds, hb.stale_after_seconds,
       lc.last_change_at
FROM (SELECT MAX(t) AS last_change_at
      FROM (SELECT MAX(created_at) AS t FROM pms.signal
            UNION ALL SELECT MAX(updated_at) FROM pms.[case]
            UNION ALL SELECT MAX(updated_at) FROM pms.regulatory_report
            UNION ALL SELECT MAX(submitted_at) FROM pms.submission) x) lc
LEFT JOIN pms.mirror_heartbeat hb ON hb.heartbeat_id = 1;
GO