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

    ROUND(
        SUM(revenue) /
        NULLIF(COUNT(DISTINCT invoice), 0),
        2
    ) AS average_order_value,

    ROUND(
        SUM(revenue) /
        NULLIF(SUM(quantity), 0),
        2
    ) AS revenue_per_unit

FROM fact_sales;

WITH category_revenue AS (

    SELECT
        p.stock_category,

        COUNT(*) AS transaction_lines,

        SUM(s.revenue) AS revenue

    FROM fact_sales AS s

    JOIN dim_product AS p
        ON s.product_key = p.product_key

    GROUP BY p.stock_category

)

SELECT
    stock_category,

    transaction_lines,

    revenue,

    ROUND(
        revenue * 100.0 /
        SUM(revenue) OVER (),
        2
    ) AS revenue_share_pct

FROM category_revenue

ORDER BY revenue DESC;

WITH country_metrics AS (

    SELECT
        c.country_name,

        COUNT(DISTINCT s.invoice)
            AS total_orders,

        COUNT(DISTINCT s.customer_key)
            FILTER (WHERE s.customer_key <> 0)
            AS identified_customers,

        SUM(s.quantity) AS total_units,

        SUM(s.revenue) AS total_revenue

    FROM fact_sales AS s

    JOIN dim_country AS c
        ON s.country_key = c.country_key

    GROUP BY c.country_name

)

SELECT
    DENSE_RANK() OVER (
        ORDER BY total_revenue DESC
    ) AS revenue_rank,

    country_name,

    total_orders,

    identified_customers,

    total_units,

    total_revenue,

    ROUND(
        total_revenue /
        NULLIF(total_orders, 0),
        2
    ) AS average_order_value,

    ROUND(
        total_revenue * 100.0 /
        SUM(total_revenue) OVER (),
        2
    ) AS revenue_share_pct

FROM country_metrics

ORDER BY revenue_rank, country_name;

WITH customer_type_metrics AS (

    SELECT

        CASE
            WHEN c.is_unknown = TRUE
                THEN 'Unidentified Customer'
            ELSE 'Identified Customer'
        END AS customer_type,

        COUNT(*) AS transaction_lines,

        COUNT(DISTINCT s.invoice)
            AS total_orders,

        SUM(s.revenue) AS total_revenue

    FROM fact_sales AS s

    JOIN dim_customer AS c
        ON s.customer_key = c.customer_key

    GROUP BY
        CASE
            WHEN c.is_unknown = TRUE
                THEN 'Unidentified Customer'
            ELSE 'Identified Customer'
        END

)

SELECT
    customer_type,

    transaction_lines,

    total_orders,

    total_revenue,

    ROUND(
        total_revenue * 100.0 /
        SUM(total_revenue) OVER (),
        2
    ) AS revenue_share_pct,

    ROUND(
        transaction_lines * 100.0 /
        SUM(transaction_lines) OVER (),
        2
    ) AS transaction_share_pct

FROM customer_type_metrics

ORDER BY total_revenue DESC;

WITH quarterly_metrics AS (

    SELECT
        d.year,

        d.quarter,

        MIN(d.full_date) AS first_sales_date,

        MAX(d.full_date) AS last_sales_date,

        COUNT(DISTINCT s.invoice)
            AS total_orders,

        SUM(s.quantity) AS total_units,

        SUM(s.revenue) AS total_revenue

    FROM fact_sales AS s

    JOIN dim_date AS d
        ON s.date_key = d.date_key

    GROUP BY
        d.year,
        d.quarter

),

quarterly_growth AS (

    SELECT
        *,

        LAG(total_revenue) OVER (
            ORDER BY year, quarter
        ) AS previous_quarter_revenue

    FROM quarterly_metrics

)

SELECT
    year,

    quarter,

    first_sales_date,

    last_sales_date,

    total_orders,

    total_units,

    total_revenue,

    previous_quarter_revenue,

    ROUND(
        (
            total_revenue -
            previous_quarter_revenue
        ) * 100.0 /
        NULLIF(previous_quarter_revenue, 0),
        2
    ) AS qoq_growth_pct,

    CASE
        WHEN year = 2009 AND quarter = 4
            THEN 'Partial Quarter'

        WHEN year = 2011 AND quarter = 4
            THEN 'Partial Quarter'

        ELSE 'Full Quarter'
    END AS period_status

FROM quarterly_growth

ORDER BY year, quarter;

