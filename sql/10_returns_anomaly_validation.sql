
\echo ==========================================
\echo RetailIQ Returns and Anomaly Validation
\echo ==========================================

\timing on

-- 1. Inspect available table and view columns

\echo TABLE AND VIEW STRUCTURE

SELECT
    table_name,
    ordinal_position,
    column_name,
    data_type
FROM information_schema.columns
WHERE table_schema = 'public'
AND table_name IN (
    'fact_exceptions',
    'vw_monthly_returns',
    'vw_order_anomalies',
    'vw_executive_kpis'
)
ORDER BY
    table_name,
    ordinal_position;


-- 2. Validate record counts

\echo RECORD COUNT VALIDATION

SELECT
    'fact_exceptions' AS table_name,
    COUNT(*) AS total_records
FROM fact_exceptions

UNION ALL

SELECT
    'vw_monthly_returns',
    COUNT(*)
FROM vw_monthly_returns

UNION ALL

SELECT
    'vw_order_anomalies',
    COUNT(*)
FROM vw_order_anomalies

UNION ALL

SELECT
    'vw_executive_kpis',
    COUNT(*)
FROM vw_executive_kpis;


-- 3. Inspect exception records

\echo SAMPLE EXCEPTION RECORDS

SELECT *
FROM fact_exceptions
LIMIT 5;


-- 4. Inspect monthly returns

\echo MONTHLY RETURNS SAMPLE

SELECT *
FROM vw_monthly_returns
LIMIT 5;


-- 5. Inspect order anomalies

\echo ORDER ANOMALY SAMPLE

SELECT *
FROM vw_order_anomalies
LIMIT 5;


-- 6. Inspect executive KPIs

\echo EXECUTIVE KPI RECONCILIATION

SELECT *
FROM vw_executive_kpis;


\echo ==========================================
\echo Validation Completed Successfully
\echo ==========================================
