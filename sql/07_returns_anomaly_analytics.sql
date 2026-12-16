-- =====================================================
-- RetailIQ: Returns and Anomaly Analytics
-- Module 7.7
-- =====================================================

\timing on

\echo 'Starting Returns and Anomaly Analytics'

-- Query 29: Monthly returns and cancellation trends

WITH monthly_sales AS (

    SELECT
        DATE_TRUNC('month', invoice_date)::DATE
            AS sales_month,

        COUNT(*) AS sales_lines,

        COUNT(DISTINCT invoice) AS sales_orders,

        SUM(revenue) AS gross_revenue

    FROM fact_sales

    GROUP BY 1

),

monthly_returns AS (

    SELECT
        DATE_TRUNC('month', invoice_date)::DATE
            AS sales_month,

        COUNT(*) AS return_lines,

        COUNT(DISTINCT invoice)
            AS return_invoices,

        COUNT(*) FILTER (
            WHERE is_cancelled
        ) AS cancellation_lines,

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
    COALESCE(s.sales_month, r.sales_month)
        AS sales_month,

    COALESCE(s.sales_lines, 0)
        AS sales_lines,

    COALESCE(s.sales_orders, 0)
        AS sales_orders,

    COALESCE(r.return_lines, 0)
        AS return_lines,

    COALESCE(r.return_invoices, 0)
        AS return_invoices,

    COALESCE(r.cancellation_lines, 0)
        AS cancellation_lines,

    COALESCE(s.gross_revenue, 0)
        AS gross_revenue,

    COALESCE(r.negative_transaction_value, 0)
        AS negative_transaction_value,

    ROUND(
        COALESCE(r.negative_transaction_value, 0)
        * 100.0 /
        NULLIF(s.gross_revenue, 0),
        2
    ) AS negative_value_ratio_pct,

    CASE
        WHEN COALESCE(
            s.sales_month,
            r.sales_month
        ) = DATE '2011-12-01'
        THEN TRUE
        ELSE FALSE
    END AS is_partial_month

FROM monthly_sales AS s

FULL OUTER JOIN monthly_returns AS r

    ON s.sales_month = r.sales_month

ORDER BY sales_month;

-- Query 30: Product-level return analysis

WITH product_sales AS (

    SELECT
        p.stock_code,

        p.description,

        SUM(s.quantity) AS sold_units,

        SUM(s.revenue) AS gross_revenue

    FROM fact_sales AS s

    JOIN dim_product AS p

        ON s.product_key = p.product_key

    WHERE p.stock_category = 'Merchandise Candidate'

    GROUP BY
        p.stock_code,
        p.description

),

product_returns AS (

    SELECT
        stock_code,

        COUNT(*) AS negative_lines,

        SUM(ABS(quantity))
            AS negative_units,

        SUM(ABS(line_amount))
            AS negative_value

    FROM fact_exceptions

    WHERE is_duplicate = FALSE

      AND is_invalid_date = FALSE

      AND quantity < 0

      AND unit_price > 0

    GROUP BY stock_code

)

SELECT
    DENSE_RANK() OVER (
        ORDER BY r.negative_value DESC
    ) AS return_rank,

    s.stock_code,

    s.description,

    s.sold_units,

    r.negative_units,

    r.negative_lines,

    s.gross_revenue,

    r.negative_value,

    ROUND(
        r.negative_units * 100.0 /
        NULLIF(s.sold_units, 0),
        2
    ) AS negative_unit_ratio_pct,

    ROUND(
        r.negative_value * 100.0 /
        NULLIF(s.gross_revenue, 0),
        2
    ) AS negative_value_ratio_pct

FROM product_sales AS s

JOIN product_returns AS r

    ON s.stock_code = r.stock_code

ORDER BY
    r.negative_value DESC,
    s.stock_code

LIMIT 25;

-- Query 31: Revenue impact of negative transactions

WITH gross_sales AS (

    SELECT
        COUNT(*) AS sales_lines,

        SUM(revenue) AS gross_revenue

    FROM fact_sales

),

negative_transactions AS (

    SELECT
        COUNT(*) AS negative_lines,

        COUNT(DISTINCT invoice)
            AS negative_invoices,

        SUM(ABS(quantity))
            AS negative_units,

        SUM(ABS(line_amount))
            AS negative_value

    FROM fact_exceptions

    WHERE is_duplicate = FALSE

      AND is_invalid_date = FALSE

      AND quantity < 0

      AND unit_price > 0

)

SELECT
    g.sales_lines,

    g.gross_revenue,

    n.negative_lines,

    n.negative_invoices,

    n.negative_units,

    COALESCE(n.negative_value, 0)
        AS negative_transaction_value,

    g.gross_revenue
        - COALESCE(n.negative_value, 0)
        AS adjusted_revenue_estimate,

    ROUND(
        COALESCE(n.negative_value, 0)
        * 100.0 /
        NULLIF(g.gross_revenue, 0),
        2
    ) AS negative_value_ratio_pct

FROM gross_sales AS g

CROSS JOIN negative_transactions AS n;


-- Query 32: Order revenue anomaly detection

WITH order_metrics AS (

    SELECT
        invoice,

        MIN(invoice_date)::DATE
            AS order_date,

        COUNT(*) AS transaction_lines,

        COUNT(DISTINCT product_key)
            AS unique_products,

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
        q1,

        median,

        q3,

        q3 - q1 AS iqr,

        q3 + 1.5 * (q3 - q1)
            AS upper_fence,

        q3 + 3.0 * (q3 - q1)
            AS extreme_upper_fence

    FROM quartiles

),

classified_orders AS (

    SELECT
        o.*,

        t.q1,

        t.median,

        t.q3,

        t.iqr,

        t.upper_fence,

        t.extreme_upper_fence,

        CASE

            WHEN o.order_revenue
                > t.extreme_upper_fence
                THEN 'Extreme High Value'

            WHEN o.order_revenue
                > t.upper_fence
                THEN 'High Value Outlier'

            ELSE 'Normal'

        END AS anomaly_status

    FROM order_metrics AS o

    CROSS JOIN thresholds AS t

)

SELECT
    invoice,

    order_date,

    transaction_lines,

    unique_products,

    total_units,

    order_revenue,

    ROUND(q1::NUMERIC, 2) AS q1,

    ROUND(median::NUMERIC, 2) AS median,

    ROUND(q3::NUMERIC, 2) AS q3,

    ROUND(iqr::NUMERIC, 2) AS iqr,

    ROUND(
        upper_fence::NUMERIC,
        2
    ) AS upper_fence,

    ROUND(
        extreme_upper_fence::NUMERIC,
        2
    ) AS extreme_upper_fence,

    anomaly_status

FROM classified_orders

WHERE anomaly_status <> 'Normal'

ORDER BY
    order_revenue DESC,
    invoice

LIMIT 25;

-- Investigate unusually large product transactions

SELECT
    'Positive Sale' AS transaction_type,

    s.invoice,

    p.stock_code,

    s.invoice_date,

    s.quantity,

    s.unit_price,

    s.revenue AS transaction_value

FROM fact_sales AS s

JOIN dim_product AS p

    ON s.product_key = p.product_key

WHERE p.stock_code IN ('23843', '23166')

  AND ABS(s.quantity) >= 50000

UNION ALL

SELECT
    'Exception' AS transaction_type,

    invoice,

    stock_code,

    invoice_date,

    quantity,

    unit_price,

    line_amount AS transaction_value

FROM fact_exceptions

WHERE stock_code IN ('23843', '23166')

  AND ABS(quantity) >= 50000

  AND is_duplicate = FALSE

ORDER BY
    stock_code,
    invoice_date;

    -- Final exception dataset validation

SELECT
    COUNT(*) AS total_exception_records,

    COUNT(*) FILTER (
        WHERE is_duplicate
    ) AS duplicate_records,

    COUNT(*) FILTER (
        WHERE is_cancelled
    ) AS cancellation_records,

    COUNT(*) FILTER (
        WHERE is_negative_quantity
    ) AS negative_quantity_records,

    COUNT(*) FILTER (
        WHERE is_zero_price
    ) AS zero_price_records,

    COUNT(*) FILTER (
        WHERE is_negative_price
    ) AS negative_price_records,

    COUNT(*) FILTER (

        WHERE is_duplicate = FALSE

          AND (
              is_cancelled
              OR is_negative_quantity
          )

    ) AS return_cancellation_candidates

FROM fact_exceptions;