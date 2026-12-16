-- Query 11: Product performance ranking

WITH product_metrics AS (

    SELECT
        p.stock_code,
        p.description,

        SUM(s.quantity) AS total_units,

        SUM(s.revenue) AS total_revenue,

        COUNT(DISTINCT s.invoice)
            AS total_orders,

        COUNT(DISTINCT s.customer_key)
            FILTER (WHERE s.customer_key <> 0)
            AS identified_customers,

        ROUND(
            SUM(s.revenue) /
            NULLIF(SUM(s.quantity), 0),
            2
        ) AS weighted_average_price

    FROM fact_sales AS s

    JOIN dim_product AS p
        ON s.product_key = p.product_key

    WHERE p.stock_category =
          'Merchandise Candidate'

    GROUP BY
        p.stock_code,
        p.description

)

SELECT
    DENSE_RANK() OVER (
        ORDER BY total_revenue DESC
    ) AS revenue_rank,

    DENSE_RANK() OVER (
        ORDER BY total_units DESC
    ) AS quantity_rank,

    *

FROM product_metrics

ORDER BY revenue_rank, stock_code

LIMIT 20;

-- Query 12: ABC product classification

WITH product_revenue AS (

    SELECT
        p.stock_code,
        p.description,

        SUM(s.revenue) AS revenue

    FROM fact_sales AS s

    JOIN dim_product AS p
        ON s.product_key = p.product_key

    WHERE p.stock_category =
          'Merchandise Candidate'

    GROUP BY
        p.stock_code,
        p.description

),

cumulative_metrics AS (

    SELECT
        *,

        SUM(revenue) OVER () AS total_revenue,

        SUM(revenue) OVER (

            ORDER BY revenue DESC, stock_code

            ROWS BETWEEN
                UNBOUNDED PRECEDING
                AND CURRENT ROW

        ) AS cumulative_revenue

    FROM product_revenue

),

abc_classification AS (

    SELECT
        *,

        ROUND(
            cumulative_revenue * 100.0 /
            NULLIF(total_revenue, 0),
            2
        ) AS cumulative_revenue_pct,

        CASE

            WHEN
                (cumulative_revenue - revenue)
                / NULLIF(total_revenue, 0) < 0.80
                THEN 'A'

            WHEN
                (cumulative_revenue - revenue)
                / NULLIF(total_revenue, 0) < 0.95
                THEN 'B'

            ELSE 'C'

        END AS abc_class

    FROM cumulative_metrics

)

SELECT
    abc_class,

    COUNT(*) AS product_count,

    SUM(revenue) AS class_revenue,

    ROUND(
        COUNT(*) * 100.0 /
        SUM(COUNT(*)) OVER (),
        2
    ) AS product_share_pct,

    ROUND(
        SUM(revenue) * 100.0 /
        SUM(SUM(revenue)) OVER (),
        2
    ) AS revenue_share_pct

FROM abc_classification

GROUP BY abc_class

ORDER BY abc_class;

-- Query 13: XYZ demand classification

WITH monthly_calendar AS (

    SELECT
        GENERATE_SERIES(
            DATE '2011-01-01',
            DATE '2011-11-01',
            INTERVAL '1 month'
        )::DATE AS sales_month

),

monthly_demand AS (

    SELECT
        s.product_key,

        DATE_TRUNC(
            'month',
            s.invoice_date
        )::DATE AS sales_month,

        SUM(s.quantity) AS units_sold

    FROM fact_sales AS s

    JOIN dim_product AS p
        ON s.product_key = p.product_key

    WHERE p.stock_category =
          'Merchandise Candidate'

      AND s.invoice_date >= DATE '2011-01-01'

      AND s.invoice_date < DATE '2011-12-01'

    GROUP BY
        s.product_key,
        DATE_TRUNC(
            'month',
            s.invoice_date
        )::DATE

),

active_products AS (

    SELECT DISTINCT product_key
    FROM monthly_demand

),

complete_demand AS (

    SELECT
        p.product_key,
        c.sales_month,

        COALESCE(d.units_sold, 0)
            AS monthly_units

    FROM active_products AS p

    CROSS JOIN monthly_calendar AS c

    LEFT JOIN monthly_demand AS d

        ON p.product_key = d.product_key

        AND c.sales_month = d.sales_month

),

demand_statistics AS (

    SELECT
        product_key,

        AVG(monthly_units) AS average_demand,

        STDDEV_POP(monthly_units)
            AS demand_stddev,

        STDDEV_POP(monthly_units) /
        NULLIF(AVG(monthly_units), 0)
            AS coefficient_of_variation

    FROM complete_demand

    GROUP BY product_key

),

xyz_classification AS (

    SELECT
        *,

        CASE

            WHEN coefficient_of_variation <= 0.5
                THEN 'X'

            WHEN coefficient_of_variation <= 1
                THEN 'Y'

            ELSE 'Z'

        END AS xyz_class

    FROM demand_statistics

)

SELECT
    xyz_class,

    COUNT(*) AS product_count,

    ROUND(
        AVG(average_demand),
        2
    ) AS mean_monthly_units_per_product,

    ROUND(
        AVG(coefficient_of_variation),
        2
    ) AS average_cv,

    ROUND(
        COUNT(*) * 100.0 /
        SUM(COUNT(*)) OVER (),
        2
    ) AS product_share_pct

FROM xyz_classification

GROUP BY xyz_class

ORDER BY xyz_class;

-- Query 14: Product sales inactivity

WITH reference_date AS (

    SELECT
        MAX(invoice_date)::DATE AS analysis_date

    FROM fact_sales

),

product_activity AS (

    SELECT
        p.stock_code,
        p.description,

        MIN(s.invoice_date)::DATE
            AS first_sale_date,

        MAX(s.invoice_date)::DATE
            AS last_sale_date,

        SUM(s.quantity) AS lifetime_units,

        SUM(s.revenue) AS lifetime_revenue,

        COUNT(DISTINCT s.invoice)
            AS lifetime_orders

    FROM fact_sales AS s

    JOIN dim_product AS p
        ON s.product_key = p.product_key

    WHERE p.stock_category =
          'Merchandise Candidate'

    GROUP BY
        p.stock_code,
        p.description

),

activity_classification AS (

    SELECT
        p.*,

        r.analysis_date,

        r.analysis_date - p.last_sale_date
            AS days_since_last_sale,

        CASE

            WHEN r.analysis_date -
                 p.last_sale_date <= 30
                THEN 'Active'

            WHEN r.analysis_date -
                 p.last_sale_date <= 90
                THEN 'Low Activity'

            WHEN r.analysis_date -
                 p.last_sale_date <= 180
                THEN 'Inactive'

            ELSE 'Long-term Inactive'

        END AS activity_status

    FROM product_activity AS p

    CROSS JOIN reference_date AS r

)

SELECT
    activity_status,

    COUNT(*) AS product_count,

    ROUND(
        AVG(days_since_last_sale),
        2
    ) AS average_inactive_days,

    SUM(lifetime_revenue)
        AS historical_revenue,

    ROUND(
        COUNT(*) * 100.0 /
        SUM(COUNT(*)) OVER (),
        2
    ) AS product_share_pct

FROM activity_classification

GROUP BY activity_status

ORDER BY average_inactive_days;

-- Query 15: Product revenue concentration

WITH product_revenue AS (

    SELECT
        p.stock_code,

        SUM(s.revenue) AS revenue

    FROM fact_sales AS s

    JOIN dim_product AS p
        ON s.product_key = p.product_key

    WHERE p.stock_category =
          'Merchandise Candidate'

    GROUP BY p.stock_code

),

ranked_products AS (

    SELECT
        stock_code,
        revenue,

        ROW_NUMBER() OVER (
            ORDER BY revenue DESC, stock_code
        ) AS revenue_rank

    FROM product_revenue

)

SELECT
    COUNT(*) AS total_products,

    SUM(revenue) AS merchandise_revenue,

    ROUND(
        SUM(revenue)
            FILTER (WHERE revenue_rank <= 10)
        * 100.0 /
        NULLIF(SUM(revenue), 0),
        2
    ) AS top_10_revenue_share_pct,

    ROUND(
        SUM(revenue)
            FILTER (WHERE revenue_rank <= 50)
        * 100.0 /
        NULLIF(SUM(revenue), 0),
        2
    ) AS top_50_revenue_share_pct,

    ROUND(
        SUM(revenue)
            FILTER (WHERE revenue_rank <= 100)
        * 100.0 /
        NULLIF(SUM(revenue), 0),
        2
    ) AS top_100_revenue_share_pct,

    ROUND(
        SUM(revenue)
            FILTER (WHERE revenue_rank <= 500)
        * 100.0 /
        NULLIF(SUM(revenue), 0),
        2
    ) AS top_500_revenue_share_pct

FROM ranked_products;