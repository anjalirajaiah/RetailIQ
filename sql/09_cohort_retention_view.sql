\echo Creating RetailIQ Cohort Retention View
\timing on

CREATE OR REPLACE VIEW vw_cohort_retention AS

WITH dataset_bounds AS (
    SELECT
        DATE_TRUNC(
            'month',
            MAX(invoice_date)
        )::DATE AS last_observed_month
    FROM fact_sales
),

customer_monthly_activity AS (
    SELECT DISTINCT
        customer_key,
        DATE_TRUNC(
            'month',
            invoice_date
        )::DATE AS activity_month
    FROM fact_sales
    WHERE customer_key <> 0
),

customer_cohorts AS (
    SELECT
        customer_key,
        MIN(activity_month) AS cohort_month
    FROM customer_monthly_activity
    GROUP BY customer_key
),

cohort_sizes AS (
    SELECT
        cohort_month,
        COUNT(*) AS cohort_size
    FROM customer_cohorts
    GROUP BY cohort_month
),

cohort_activity AS (
    SELECT
        c.cohort_month,
        a.activity_month,
        COUNT(DISTINCT a.customer_key)
            AS active_customers
    FROM customer_monthly_activity a
    JOIN customer_cohorts c
        ON a.customer_key = c.customer_key
    GROUP BY
        c.cohort_month,
        a.activity_month
),

cohort_calendar AS (
    SELECT
        c.cohort_month,
        c.cohort_size,
        g.activity_month::DATE AS activity_month
    FROM cohort_sizes c
    CROSS JOIN dataset_bounds d
    CROSS JOIN LATERAL GENERATE_SERIES(
        c.cohort_month,
        d.last_observed_month - INTERVAL '1 month',
        INTERVAL '1 month'
    ) AS g(activity_month)
),

retention_metrics AS (
    SELECT
        c.cohort_month,
        c.activity_month,

        (
            EXTRACT(YEAR FROM c.activity_month)
            - EXTRACT(YEAR FROM c.cohort_month)
        ) * 12
        +
        (
            EXTRACT(MONTH FROM c.activity_month)
            - EXTRACT(MONTH FROM c.cohort_month)
        ) AS month_number,

        c.cohort_size,

        COALESCE(a.active_customers, 0)
            AS active_customers

    FROM cohort_calendar c

    LEFT JOIN cohort_activity a
        ON c.cohort_month = a.cohort_month
        AND c.activity_month = a.activity_month
)

SELECT
    cohort_month,
    activity_month,
    month_number::INTEGER AS month_number,
    cohort_size,
    active_customers,

    ROUND(
        active_customers::NUMERIC
        / NULLIF(cohort_size, 0),
        6
    ) AS retention_rate,

    ROUND(
        active_customers * 100.0
        / NULLIF(cohort_size, 0),
        2
    ) AS retention_pct

FROM retention_metrics;


\echo Cohort retention view created successfully

-- Validation 1: Preview cohort results

SELECT *
FROM vw_cohort_retention
ORDER BY cohort_month, month_number
LIMIT 30;


-- Validation 2: Overall cohort statistics

SELECT
    COUNT(*) AS total_cohort_records,
    COUNT(DISTINCT cohort_month) AS total_cohorts,
    MIN(cohort_month) AS first_cohort,
    MAX(cohort_month) AS last_cohort,
    MAX(month_number) AS maximum_month_number,
    SUM(cohort_size) FILTER (
        WHERE month_number = 0
    ) AS total_cohort_customers
FROM vw_cohort_retention;


-- Validation 3: Month zero retention

SELECT
    cohort_month,
    cohort_size,
    active_customers,
    retention_pct
FROM vw_cohort_retention
WHERE month_number = 0
ORDER BY cohort_month;


-- Validation 4: Invalid retention records

SELECT
    COUNT(*) AS invalid_records
FROM vw_cohort_retention
WHERE retention_rate < 0
   OR retention_rate > 1
   OR active_customers > cohort_size
   OR month_number < 0
   OR (
       month_number = 0
       AND active_customers <> cohort_size
   );


-- Validation 5: Weighted retention by month

SELECT
    month_number,
    COUNT(*) AS eligible_cohorts,
    SUM(cohort_size) AS eligible_customers,
    SUM(active_customers) AS returning_customers,

    ROUND(
        SUM(active_customers) * 100.0
        / NULLIF(SUM(cohort_size), 0),
        2
    ) AS weighted_retention_pct

FROM vw_cohort_retention
GROUP BY month_number
ORDER BY month_number;


\echo Cohort retention validation completed