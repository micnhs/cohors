/* =====================================================================================================================
   Cohors PMS – live binding views for the ontology PmsOntology (Fabric IQ).

   Chain:  Azure SQL (pms.*, ledger tables)  --Mirroring (continuous)-->  OneLake Delta (pms.*)
           --> these views (schema pms_ontology, SQL analytics endpoint of mdb_pms_sql) --> PmsOntology entities

   The views keep the table and column names the ontology entities, relationships and rules are designed on (star
   schema: dim_* / fact_*), computed directly on the mirrored tables. Data is therefore as fresh as the mirroring
   (seconds to minutes); pms_analytics.v_data_freshness shows the replication state.
     * evaluation data (is_eval_data) is excluded everywhere: cases, signals and their reports/submissions. A link is
       only exposed when BOTH ends are visible (fact_case_signal filters case AND signal); a trend signal that raised
       an evaluation case is excluded with that case. References never point at excluded rows (integrity test)
     * ids are exposed as strings (uniqueidentifier -> varchar(36)), quarters as 'YYYY-Qn'
     * duplicates remain visible as signals (ontology = what was received) and are flagged (is_duplicate,
       duplicate_of_signal_id); fact_signal.is_countable references the single binding counting rule
       pms_analytics.v_signal_countable, so pms_analytics.sql must be deployed first. Counts/rates come from pms_analytics
     * reportability: is_reportable / ai_overridden are the CURRENT (latest) decision, chosen deterministically by
       decided_at DESC, decision_id DESC (as in the application, app/views.py); ever_* keep the history, first_decision_at
       the first decision
   Same portable T-SQL subset as pms_analytics.sql (tested on SQLite by backend/tests/test_fabric_consistency.py).
   Deploy: fabric/scripts/deploy_sql_views.py (setup_fabric.py does this by default). Batches are separated by GO.
   ===================================================================================================================== */

IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = 'pms_ontology') EXEC('CREATE SCHEMA pms_ontology');
GO

/* ---- dimensions ----------------------------------------------------------------------------------------------------- */
CREATE OR ALTER VIEW pms_ontology.dim_actor AS
SELECT CAST(actor_id AS varchar(36)) AS actor_id, srn, role, name, country, status
FROM pms.actor;
GO

CREATE OR ALTER VIEW pms_ontology.dim_certificate AS
SELECT CAST(certificate_id AS varchar(36)) AS certificate_id, nb_number, certificate_number, certificate_type, valid_until,
       CAST(actor_id AS varchar(36)) AS actor_id
FROM pms.certificate;
GO

CREATE OR ALTER VIEW pms_ontology.dim_device AS
SELECT CAST(device_id AS varchar(36)) AS device_id, basic_udi_di, udi_di, trade_name,
       COALESCE(device_family, 'Unknown') AS device_family, risk_class, emdn_code, legacy_flag,
       CAST(actor_id AS varchar(36)) AS actor_id, CAST(certificate_id AS varchar(36)) AS certificate_id
FROM pms.device_master;
GO

CREATE OR ALTER VIEW pms_ontology.dim_lot AS
SELECT CAST(l.lot_id AS varchar(36)) AS lot_id, CAST(l.device_id AS varchar(36)) AS device_id, l.lot_number, l.udi_pi,
       l.manufacturing_date, COALESCE(d.device_family, 'Unknown') AS device_family
FROM pms.lot l
LEFT JOIN pms.device_master d ON d.device_id = l.device_id;
GO

CREATE OR ALTER VIEW pms_ontology.dim_imdrf_code AS
SELECT imdrf_code, annex, term, definition, parent_code
FROM pms.imdrf_code;
GO

-- method parameters as in pms_analytics.v_indicator_series (codes/markets trimmed + upper-cased)
CREATE OR ALTER VIEW pms_ontology.dim_pms_plan_indicator AS
SELECT CAST(indicator_id AS varchar(36)) AS indicator_id, name, method, threshold, observation_window, device_family,
       plan_version, code, alpha, baseline_quarters,
       NULLIF(UPPER(LTRIM(RTRIM(imdrf_code))), '') AS imdrf_code,
       NULLIF(UPPER(LTRIM(RTRIM(market))), '') AS market,
       serious_only
FROM pms.pms_plan_indicator;
GO

/* ---- facts ------------------------------------------------------------------------------------------------------------ */
CREATE OR ALTER VIEW pms_ontology.fact_case AS
WITH ranked AS (
    SELECT case_id, decided_at,
           CASE WHEN is_reportable = 1 THEN 1 ELSE 0 END AS is_reportable,
           CASE WHEN ai_overridden = 1 THEN 1 ELSE 0 END AS ai_overridden,
           ROW_NUMBER() OVER (PARTITION BY case_id
                              ORDER BY decided_at DESC, CAST(decision_id AS varchar(36)) DESC) AS rn
    FROM pms.reportability_decision),
dec AS (
    SELECT case_id, MIN(decided_at) AS first_decision_at, MAX(decided_at) AS current_decision_at,
           MAX(CASE WHEN rn = 1 THEN is_reportable END) AS is_reportable,
           MAX(CASE WHEN rn = 1 THEN ai_overridden END) AS ai_overridden,
           MAX(is_reportable) AS ever_reportable,
           MAX(ai_overridden) AS ever_ai_overridden
    FROM ranked
    GROUP BY case_id),
c AS (
    SELECT c.case_id, c.case_number, c.status, c.device_id, c.lot_id,
           COALESCE(c.device_family, d.device_family, 'Unknown') AS device_family,
           c.jurisdiction, c.is_serious, c.event_date, c.awareness_date, c.closed_at, c.final_category, c.created_at,
           COALESCE(c.event_date, c.awareness_date, c.created_at) AS quarter_date
    FROM pms.[case] c
    LEFT JOIN pms.device_master d ON d.device_id = c.device_id
    WHERE COALESCE(c.is_eval_data, 0) = 0)
SELECT CAST(c.case_id AS varchar(36)) AS case_id, c.status, CAST(c.device_id AS varchar(36)) AS device_id,
       CAST(c.lot_id AS varchar(36)) AS lot_id, c.device_family, c.jurisdiction AS market, c.is_serious,
       c.event_date, c.awareness_date, c.closed_at, c.final_category,
       dec.is_reportable, dec.ai_overridden,
       CASE WHEN dec.first_decision_at IS NOT NULL AND c.awareness_date IS NOT NULL
            THEN DATEDIFF(second, c.awareness_date, dec.first_decision_at) / 3600.0 END AS signal_to_decision_hours,
       CONCAT(YEAR(c.quarter_date), '-Q', (MONTH(c.quarter_date) - 1) / 3 + 1) AS fiscal_quarter,
       dec.current_decision_at, dec.ever_reportable, dec.ever_ai_overridden, c.case_number
FROM c
LEFT JOIN dec ON dec.case_id = c.case_id;
GO

-- fiscal_quarter = receipt (awareness_date); event_quarter = time reference of the rates (event_date, as in pms_analytics).
-- duplicate_of_signal_id only references a visible signal; is_duplicate also flags a duplicate of an evaluation signal
CREATE OR ALTER VIEW pms_ontology.fact_signal AS
SELECT CAST(s.signal_id AS varchar(36)) AS signal_id, s.source, s.raw_document_ref, CAST(s.device_id AS varchar(36)) AS device_id,
       CAST(s.lot_id AS varchar(36)) AS lot_id, s.jurisdiction, s.awareness_date, s.extraction_confidence, s.status,
       CONCAT(YEAR(s.awareness_date), '-Q', (MONTH(s.awareness_date) - 1) / 3 + 1) AS fiscal_quarter,
       COALESCE(d.device_family, 'Unknown') AS device_family,
       s.event_date,
       CASE WHEN s.event_date IS NOT NULL
            THEN CONCAT(YEAR(s.event_date), '-Q', (MONTH(s.event_date) - 1) / 3 + 1) END AS event_quarter,
       NULLIF(UPPER(LTRIM(RTRIM(s.imdrf_code))), '') AS imdrf_code,
       s.is_serious,
       CAST(o.signal_id AS varchar(36)) AS duplicate_of_signal_id,
       CASE WHEN s.duplicate_of_signal_id IS NULL THEN 0 ELSE 1 END AS is_duplicate,
       CASE WHEN sc.signal_id IS NULL THEN 0 ELSE 1 END AS is_countable
FROM pms.signal s
LEFT JOIN pms.device_master d ON d.device_id = s.device_id
LEFT JOIN pms.signal o ON o.signal_id = s.duplicate_of_signal_id AND COALESCE(o.is_eval_data, 0) = 0
LEFT JOIN pms_analytics.v_signal_countable sc ON sc.signal_id = s.signal_id
WHERE COALESCE(s.is_eval_data, 0) = 0;
GO

-- link_type: PRIMARY | DUPLICATE | CLUSTER (pms.case_signal); only links whose case AND signal are visible
CREATE OR ALTER VIEW pms_ontology.fact_case_signal AS
SELECT CAST(cs.case_id AS varchar(36)) AS case_id, CAST(cs.signal_id AS varchar(36)) AS signal_id, cs.link_type
FROM pms.case_signal cs
JOIN pms.[case] c ON c.case_id = cs.case_id
JOIN pms.signal s ON s.signal_id = cs.signal_id
WHERE COALESCE(c.is_eval_data, 0) = 0
  AND COALESCE(s.is_eval_data, 0) = 0;
GO

-- codes normalised like pms_analytics. A code missing from the catalog stays visible (no silent loss of a coding) and is
-- reported by the integrity check (test_fabric_consistency.py, activation proof); an empty code is no coding
CREATE OR ALTER VIEW pms_ontology.fact_case_imdrf AS
SELECT CAST(ci.case_id AS varchar(36)) AS case_id, NULLIF(UPPER(LTRIM(RTRIM(ci.imdrf_code))), '') AS imdrf_code, ci.annex
FROM pms.case_imdrf ci
JOIN pms.[case] c ON c.case_id = ci.case_id
WHERE COALESCE(c.is_eval_data, 0) = 0
  AND NULLIF(UPPER(LTRIM(RTRIM(ci.imdrf_code))), '') IS NOT NULL;
GO

CREATE OR ALTER VIEW pms_ontology.fact_report AS
SELECT CAST(r.report_id AS varchar(36)) AS report_id, CAST(r.case_id AS varchar(36)) AS case_id, r.report_type,
       CAST(r.version AS varchar(10)) AS version, r.channel, r.status,
       COALESCE(r.device_family, 'Unknown') AS device_family, r.created_at, r.approved_at
FROM pms.regulatory_report r
LEFT JOIN pms.[case] c ON c.case_id = r.case_id
WHERE COALESCE(c.is_eval_data, 0) = 0;
GO

CREATE OR ALTER VIEW pms_ontology.fact_submission AS
SELECT CAST(s.submission_id AS varchar(36)) AS submission_id, CAST(s.report_id AS varchar(36)) AS report_id, s.message_id,
       s.correlation_id, s.channel, s.ack_code, s.eudamed_reference, s.submitted_at, s.acknowledged_at
FROM pms.submission s
JOIN pms_ontology.fact_report r ON r.report_id = CAST(s.report_id AS varchar(36));
GO

-- codes/markets cleansed like the indicator. A trend signal that raised an evaluation case belongs to that evaluation run
-- and is excluded with it (only nulling the link would falsely trip the rule TrendBreachRequiresCase). case_id is taken
-- from the joined case, so a dangling reference shows up as a breach without case instead of an orphaned link.
CREATE OR ALTER VIEW pms_ontology.fact_trend_signal AS
SELECT CAST(t.trend_signal_id AS varchar(36)) AS trend_signal_id, CAST(t.indicator_id AS varchar(36)) AS indicator_id,
       t.device_family, NULLIF(UPPER(LTRIM(RTRIM(t.imdrf_code))), '') AS imdrf_code,
       NULLIF(UPPER(LTRIM(RTRIM(t.market))), '') AS market, t.window_start, t.window_end, t.value, t.threshold,
       t.is_breach, t.method, CAST(c.case_id AS varchar(36)) AS case_id
FROM pms.trend_signal t
LEFT JOIN pms.[case] c ON c.case_id = t.case_id
WHERE COALESCE(c.is_eval_data, 0) = 0;
GO
