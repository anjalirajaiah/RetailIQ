-- Query 6: Monthly sales performance

SELECT
    d.year,
    d.month,
    d.month_name,

    COUNT(*) AS transaction_lines,

    COUNT(DISTINCT s.invoice)
        AS total_orders,

    COUNT(DISTINCT s.customer_key)
        FILTER (WHERE s.customer_key <> 0)
        AS identified_customers,

    SUM(s.quantity) AS total_units,

    SUM(s.revenue) AS monthly_revenue,

    ROUND(
        SUM(s.revenue) /
        NULLIF(COUNT(DISTINCT s.invoice), 0),
        2
    ) AS average_order_value,

    CASE
        WHEN d.year = 2011 AND d.month = 12
            THEN 'Partial Month'
        ELSE 'Full Month'
    END AS period_status

FROM fact_sales AS s

JOIN dim_date AS d
    ON s.date_key = d.date_key

GROUP BY
    d.year,
    d.month,
    d.month_name

ORDER BY d.year, d.month;

-- Query 7: Month-over-month growth

WITH monthly_sales AS (

    SELECT
        DATE_TRUNC(
            'month',
            invoice_date
        )::DATE AS sales_month,

        SUM(revenue) AS monthly_revenue

    FROM fact_sales

    GROUP BY 1

),

previous_month AS (

    SELECT
        sales_month,

        monthly_revenue,

        LAG(monthly_revenue) OVER (
            ORDER BY sales_month
        ) AS previous_month_revenue

    FROM monthly_sales

)

SELECT
    sales_month,

    monthly_revenue,

    previous_month_revenue,

    monthly_revenue -
        previous_month_revenue
        AS revenue_change,

    CASE
        WHEN sales_month = DATE '2011-12-01'
            THEN NULL

        ELSE ROUND(
            (
                monthly_revenue -
                previous_month_revenue
            ) * 100.0 /
            NULLIF(previous_month_revenue, 0),
            2
        )
    END AS mom_growth_pct,

    CASE
        WHEN sales_month = DATE '2011-12-01'
            THEN 'Partial Month'

        WHEN previous_month_revenue IS NULL
            THEN 'No Previous Data'

        WHEN monthly_revenue >
             previous_month_revenue
            THEN 'Growth'

        WHEN monthly_revenue <
             previous_month_revenue
            THEN 'Decline'

        ELSE 'No Change'
    END AS growth_status

FROM previous_month

ORDER BY sales_month;

-- Query 8: Year-over-year growth

WITH monthly_sales AS (

    SELECT
        DATE_TRUNC(
            'month',
            invoice_date
        )::DATE AS sales_month,

        SUM(revenue) AS monthly_revenue

    FROM fact_sales

    GROUP BY 1

)

SELECT
    current_year.sales_month,

    current_year.monthly_revenue
        AS current_revenue,

    previous_year.monthly_revenue
        AS previous_year_revenue,

    current_year.monthly_revenue -
        previous_year.monthly_revenue
        AS revenue_difference,

    CASE
        WHEN current_year.sales_month =
             DATE '2011-12-01'
            THEN NULL

        ELSE ROUND(
            (
                current_year.monthly_revenue -
                previous_year.monthly_revenue
            ) * 100.0 /
            NULLIF(
                previous_year.monthly_revenue,
                0
            ),
            2
        )
    END AS yoy_growth_pct

FROM monthly_sales AS current_year

JOIN monthly_sales AS previous_year

    ON previous_year.sales_month =
       current_year.sales_month -
       INTERVAL '1 year'

ORDER BY current_year.sales_month;

-- Query 9: Three-month rolling average

WITH monthly_sales AS (

    SELECT
        DATE_TRUNC(
            'month',
            invoice_date
        )::DATE AS sales_month,

        SUM(revenue) AS monthly_revenue

    FROM fact_sales

    WHERE invoice_date < DATE '2011-12-01'

    GROUP BY 1

),

rolling_metrics AS (

    SELECT
        sales_month,

        monthly_revenue,

        AVG(monthly_revenue) OVER (
            ORDER BY sales_month

            ROWS BETWEEN
                2 PRECEDING
                AND CURRENT ROW
        ) AS rolling_average,

        COUNT(*) OVER (
            ORDER BY sales_month

            ROWS BETWEEN
                2 PRECEDING
                AND CURRENT ROW
        ) AS months_in_window

    FROM monthly_sales

)

SELECT
    sales_month,

    monthly_revenue,

    CASE
        WHEN months_in_window = 3
            THEN ROUND(rolling_average, 2)

        ELSE NULL
    END AS rolling_3_month_average

FROM rolling_metrics

ORDER BY sales_month;

-- Query 10: Cumulative yearly revenue

WITH monthly_sales AS (

    SELECT
        d.year,

        d.month,

        d.month_name,

        SUM(s.revenue) AS monthly_revenue

    FROM fact_sales AS s

    JOIN dim_date AS d
        ON s.date_key = d.date_key

    GROUP BY
        d.year,
        d.month,
        d.month_name

)

SELECT
    year,

    month,

    month_name,

    monthly_revenue,

    SUM(monthly_revenue) OVER (

        PARTITION BY year

        ORDER BY month

        ROWS BETWEEN
            UNBOUNDED PRECEDING
            AND CURRENT ROW

    ) AS cumulative_yearly_revenue,

    SUM(monthly_revenue) OVER (
        PARTITION BY year
    ) AS observed_year_revenue,

    ROUND(
        monthly_revenue * 100.0 /
        NULLIF(
            SUM(monthly_revenue) OVER (
                PARTITION BY year
            ),
            0
        ),
        2
    ) AS yearly_contribution_pct,

    CASE
        WHEN year IN (2009, 2011)
            THEN 'Partial Year'
        ELSE 'Full Year'
    END AS year_status

FROM monthly_sales

ORDER BY year, month;