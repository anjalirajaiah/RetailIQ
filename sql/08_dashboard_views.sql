
-- =====================================================
-- RetailIQ: Dashboard Reporting Views
-- Phase 7.8
-- =====================================================

\timing on

\echo 'Creating RetailIQ Dashboard Views'

BEGIN;

-- =====================================================
-- VIEW 1: Enriched Sales Details
-- =====================================================

CREATE OR REPLACE VIEW vw_sales_detail AS

SELECT
    s.transaction_id,
    s.invoice,
    s.invoice_date,
    s.customer_key,
    c.customer_id,
    c.is_unknown AS is_unknown_customer,
    s.product_key,
    p.stock_code,
    p.description,
    p.stock_category,
    s.country_key,
    co.country_name,
    s.date_key,
    d.full_date,
    d.year,
    d.quarter,
    d.month,
    d.month_name,
    d.day,
    d.day_name,
    d.is_weekend,
    EXTRACT(HOUR FROM s.invoice_date)::INTEGER
        AS order_hour,
    s.quantity,
    s.unit_price,
    s.revenue

FROM fact_sales AS s

JOIN dim_customer AS c
    ON s.customer_key = c.customer_key

JOIN dim_product AS p
    ON s.product_key = p.product_key

JOIN dim_country AS co
    ON s.country_key = co.country_key

JOIN dim_date AS d
    ON s.date_key = d.date_key;


-- =====================================================
-- VIEW 2: Executive KPIs
-- =====================================================

CREATE OR REPLACE VIEW vw_executive_kpis AS

WITH sales_summary AS (

    SELECT
        COUNT(*) AS transaction_lines,
        COUNT(DISTINCT invoice) AS total_orders,

        COUNT(DISTINCT customer_key)
            FILTER (WHERE customer_key <> 0)
            AS total_customers,

        COUNT(DISTINCT product_key)
            AS total_stock_codes,

        COUNT(DISTINCT country_key)
            AS total_countries,

        SUM(quantity) AS total_units,
        SUM(revenue) AS gross_revenue,

        MIN(invoice_date)::DATE AS first_sales_date,
        MAX(invoice_date)::DATE AS last_sales_date

    FROM fact_sales

),

negative_summary AS (

    SELECT
        COUNT(*) AS negative_lines,
        SUM(ABS(quantity)) AS negative_units,
        COALESCE(SUM(ABS(line_amount)), 0)
            AS negative_transaction_value

    FROM fact_exceptions

    WHERE is_duplicate = FALSE
      AND is_invalid_date = FALSE
      AND quantity < 0
      AND unit_price > 0

)

SELECT
    s.*,

    ROUND(
        s.gross_revenue /
        NULLIF(s.total_orders, 0), 2
    ) AS average_order_value,

    n.negative_lines,
    n.negative_units,
    n.negative_transaction_value,

    s.gross_revenue - n.negative_transaction_value
        AS adjusted_revenue_estimate,

    ROUND(
        n.negative_transaction_value * 100.0 /
        NULLIF(s.gross_revenue, 0), 2
    ) AS negative_value_ratio_pct

FROM sales_summary AS s

CROSS JOIN negative_summary AS n;


-- =====================================================
-- VIEW 3: Daily Sales
-- =====================================================

CREATE OR REPLACE VIEW vw_daily_sales AS

SELECT
    d.full_date AS sales_date,
    d.year,
    d.month,
    d.day_name,
    d.is_weekend,

    COUNT(s.transaction_id) AS transaction_lines,

    COUNT(DISTINCT s.invoice) AS total_orders,

    COUNT(DISTINCT s.customer_key)
        FILTER (WHERE s.customer_key <> 0)
        AS known_customers,

    COALESCE(SUM(s.quantity), 0) AS total_units,

    COALESCE(SUM(s.revenue), 0) AS gross_revenue,

    ROUND(
        SUM(s.revenue) /
        NULLIF(COUNT(DISTINCT s.invoice), 0),
        2
    ) AS average_order_value

FROM dim_date AS d

LEFT JOIN fact_sales AS s
    ON d.date_key = s.date_key

GROUP BY
    d.full_date,
    d.year,
    d.month,
    d.day_name,
    d.is_weekend;


-- =====================================================
-- VIEW 4: Monthly Sales
-- =====================================================

CREATE OR REPLACE VIEW vw_monthly_sales AS

WITH monthly_metrics AS (

    SELECT
        DATE_TRUNC('month', invoice_date)::DATE
            AS sales_month,

        COUNT(*) AS transaction_lines,

        COUNT(DISTINCT invoice) AS total_orders,

        COUNT(DISTINCT customer_key)
            FILTER (WHERE customer_key <> 0)
            AS known_customers,

        SUM(quantity) AS total_units,

        SUM(revenue) AS gross_revenue,

        ROUND(
            SUM(revenue) /
            NULLIF(COUNT(DISTINCT invoice), 0),
            2
        ) AS average_order_value

    FROM fact_sales

    GROUP BY 1

),

growth_metrics AS (

    SELECT
        *,

        LAG(gross_revenue) OVER (
            ORDER BY sales_month
        ) AS previous_month_revenue

    FROM monthly_metrics

)

SELECT
    *,

    EXTRACT(YEAR FROM sales_month)::INTEGER
        AS year,

    EXTRACT(MONTH FROM sales_month)::INTEGER
        AS month,

    CASE
        WHEN sales_month = DATE '2011-12-01'
        THEN TRUE
        ELSE FALSE
    END AS is_partial_month,

    CASE
        WHEN sales_month = DATE '2011-12-01'
        THEN NULL

        ELSE ROUND(
            (gross_revenue - previous_month_revenue)
            * 100.0 /
            NULLIF(previous_month_revenue, 0),
            2
        )
    END AS mom_growth_pct

FROM growth_metrics;


-- =====================================================
-- VIEW 5: Product Performance
-- =====================================================

CREATE OR REPLACE VIEW vw_product_performance AS

WITH product_metrics AS (

    SELECT
        p.product_key,
        p.stock_code,
        p.description,
        p.stock_category,

        SUM(s.quantity) AS total_units,

        SUM(s.revenue) AS gross_revenue,

        COUNT(DISTINCT s.invoice) AS total_orders,

        COUNT(DISTINCT s.customer_key)
            FILTER (WHERE s.customer_key <> 0)
            AS known_customers,

        MIN(s.invoice_date)::DATE AS first_sale,
        MAX(s.invoice_date)::DATE AS last_sale

    FROM fact_sales AS s

    JOIN dim_product AS p
        ON s.product_key = p.product_key

    WHERE p.stock_category = 'Merchandise Candidate'

    GROUP BY
        p.product_key,
        p.stock_code,
        p.description,
        p.stock_category

)

SELECT
    *,

    DENSE_RANK() OVER (
        ORDER BY gross_revenue DESC
    ) AS revenue_rank,

    DENSE_RANK() OVER (
        ORDER BY total_units DESC
    ) AS quantity_rank,

    ROUND(
        gross_revenue /
        NULLIF(total_units, 0), 2
    ) AS weighted_average_price,

    ROUND(
        gross_revenue * 100.0 /
        NULLIF(SUM(gross_revenue) OVER (), 0),
        4
    ) AS merchandise_revenue_share_pct

FROM product_metrics;


-- =====================================================
-- VIEW 6: Country Performance
-- =====================================================

CREATE OR REPLACE VIEW vw_country_performance AS

WITH country_metrics AS (

    SELECT
        c.country_key,
        c.country_name,

        COUNT(DISTINCT s.invoice) AS total_orders,

        COUNT(DISTINCT s.customer_key)
            FILTER (WHERE s.customer_key <> 0)
            AS known_customers,

        SUM(s.quantity) AS total_units,

        SUM(s.revenue) AS gross_revenue

    FROM fact_sales AS s

    JOIN dim_country AS c
        ON s.country_key = c.country_key

    GROUP BY
        c.country_key,
        c.country_name

)

SELECT
    *,

    DENSE_RANK() OVER (
        ORDER BY gross_revenue DESC
    ) AS revenue_rank,

    ROUND(
        gross_revenue /
        NULLIF(total_orders, 0), 2
    ) AS average_order_value,

    ROUND(
        gross_revenue * 100.0 /
        NULLIF(SUM(gross_revenue) OVER (), 0),
        2
    ) AS revenue_share_pct

FROM country_metrics;


-- =====================================================
-- VIEW 7: Monthly Returns and Cancellations
-- =====================================================

CREATE OR REPLACE VIEW vw_monthly_returns AS

WITH negative_metrics AS (

    SELECT
        DATE_TRUNC('month', invoice_date)::DATE
            AS sales_month,

        COUNT(*) AS return_cancellation_lines,

        COUNT(DISTINCT invoice)
            AS return_cancellation_invoices,

        COUNT(*) FILTER (
            WHERE is_cancelled
        ) AS cancellation_lines,

        COUNT(*) FILTER (
            WHERE quantity < 0
              AND unit_price > 0
        ) AS eligible_negative_lines,

        SUM(
            CASE
                WHEN quantity < 0
                 AND unit_price > 0
                THEN ABS(line_amount)
                ELSE 0
            END
        ) AS negative_transaction_value

    FROM fact_exceptions

    WHERE is_duplicate = FALSE
      AND is_invalid_date = FALSE
      AND (
          is_cancelled = TRUE
          OR is_negative_quantity = TRUE
      )

    GROUP BY 1

)

SELECT
    COALESCE(s.sales_month, n.sales_month)
        AS sales_month,

    COALESCE(s.gross_revenue, 0)
        AS gross_revenue,

    COALESCE(n.return_cancellation_lines, 0)
        AS return_cancellation_lines,

    COALESCE(n.return_cancellation_invoices, 0)
        AS return_cancellation_invoices,

    COALESCE(n.cancellation_lines, 0)
        AS cancellation_lines,

    COALESCE(n.eligible_negative_lines, 0)
        AS eligible_negative_lines,

    COALESCE(n.negative_transaction_value, 0)
        AS negative_transaction_value,

    COALESCE(s.gross_revenue, 0)
        - COALESCE(n.negative_transaction_value, 0)
        AS adjusted_revenue_estimate,

    ROUND(
        COALESCE(n.negative_transaction_value, 0)
        * 100.0 /
        NULLIF(s.gross_revenue, 0),
        2
    ) AS negative_value_ratio_pct,

    COALESCE(s.sales_month, n.sales_month)
        = DATE '2011-12-01'
        AS is_partial_month

FROM vw_monthly_sales AS s

FULL OUTER JOIN negative_metrics AS n
    ON s.sales_month = n.sales_month;


-- =====================================================
-- VIEW 8: Order Anomaly Classification
-- =====================================================

CREATE OR REPLACE VIEW vw_order_anomalies AS

WITH order_metrics AS (

    SELECT
        invoice,
        MIN(invoice_date)::DATE AS order_date,
        COUNT(*) AS transaction_lines,
        COUNT(DISTINCT product_key) AS unique_products,
        SUM(quantity) AS total_units,
        SUM(revenue) AS order_revenue

    FROM fact_sales

    GROUP BY invoice

),

quartiles AS (

    SELECT
        PERCENTILE_CONT(0.25)
            WITHIN GROUP (
                ORDER BY order_revenue
            ) AS q1,

        PERCENTILE_CONT(0.50)
            WITHIN GROUP (
                ORDER BY order_revenue
            ) AS median,

        PERCENTILE_CONT(0.75)
            WITHIN GROUP (
                ORDER BY order_revenue
            ) AS q3

    FROM order_metrics

),

thresholds AS (

    SELECT
        *,
        q3 - q1 AS iqr,

        q3 + 1.5 * (q3 - q1)
            AS upper_fence,

        q3 + 3.0 * (q3 - q1)
            AS extreme_upper_fence

    FROM quartiles

)

SELECT
    o.*,
    t.q1,
    t.median,
    t.q3,
    t.iqr,
    t.upper_fence,
    t.extreme_upper_fence,

    CASE

        WHEN o.order_revenue > t.extreme_upper_fence
            THEN 'Extreme High Value'

        WHEN o.order_revenue > t.upper_fence
            THEN 'High Value Outlier'

        ELSE 'Normal'

    END AS anomaly_status

FROM order_metrics AS o

CROSS JOIN thresholds AS t;


COMMIT;

\echo 'Dashboard views created successfully'


-- =====================================================
-- VALIDATION 1: List reporting views
-- =====================================================

SELECT
    schemaname,
    viewname

FROM pg_views

WHERE schemaname = 'public'
  AND LEFT(viewname, 3) = 'vw_'

ORDER BY viewname;


-- =====================================================
-- VALIDATION 2: Reporting view record counts
-- =====================================================

SELECT
    'vw_sales_detail' AS view_name,
    COUNT(*) AS row_count
FROM vw_sales_detail

UNION ALL

SELECT
    'vw_executive_kpis',
    COUNT(*)
FROM vw_executive_kpis

UNION ALL

SELECT
    'vw_daily_sales',
    COUNT(*)
FROM vw_daily_sales

UNION ALL

SELECT
    'vw_monthly_sales',
    COUNT(*)
FROM vw_monthly_sales

UNION ALL

SELECT
    'vw_product_performance',
    COUNT(*)
FROM vw_product_performance

UNION ALL

SELECT
    'vw_country_performance',
    COUNT(*)
FROM vw_country_performance

UNION ALL

SELECT
    'vw_monthly_returns',
    COUNT(*)
FROM vw_monthly_returns

UNION ALL

SELECT
    'vw_order_anomalies',
    COUNT(*)
FROM vw_order_anomalies;


-- =====================================================
-- VALIDATION 3: Revenue Reconciliation
-- =====================================================

SELECT
    (SELECT SUM(revenue)
     FROM fact_sales) AS fact_sales_revenue,

    (SELECT SUM(revenue)
     FROM vw_sales_detail) AS detail_view_revenue,

    (SELECT SUM(gross_revenue)
     FROM vw_daily_sales) AS daily_view_revenue,

    (SELECT SUM(gross_revenue)
     FROM vw_monthly_sales) AS monthly_view_revenue,

    (SELECT SUM(gross_revenue)
     FROM vw_country_performance) AS country_view_revenue,

    (SELECT SUM(gross_revenue)
     FROM vw_product_performance)
        AS merchandise_revenue;


-- =====================================================
-- VALIDATION 4: Executive KPIs
-- =====================================================

SELECT * FROM vw_executive_kpis;


-- =====================================================
-- VALIDATION 5: Anomaly Distribution
-- =====================================================

SELECT
    anomaly_status,

    COUNT(*) AS total_orders,

    SUM(order_revenue) AS total_revenue,

    ROUND(
        AVG(order_revenue), 2
    ) AS average_order_revenue,

    ROUND(
        COUNT(*) * 100.0 /
        SUM(COUNT(*)) OVER (),
        2
    ) AS order_share_pct

FROM vw_order_anomalies

GROUP BY anomaly_status

ORDER BY average_order_revenue DESC;


-- =====================================================
-- VALIDATION 6: Negative Value Reconciliation
-- =====================================================

SELECT
    (SELECT negative_transaction_value
     FROM vw_executive_kpis)
        AS executive_negative_value,

    (SELECT SUM(negative_transaction_value)
     FROM vw_monthly_returns)
        AS monthly_negative_value,

    (SELECT adjusted_revenue_estimate
     FROM vw_executive_kpis)
        AS executive_adjusted_revenue,

    (SELECT SUM(adjusted_revenue_estimate)
     FROM vw_monthly_returns)
        AS monthly_adjusted_revenue;

\echo 'Dashboard validation completed'
