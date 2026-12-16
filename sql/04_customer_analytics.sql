-- Query 16: Customer lifetime spending

WITH customer_metrics AS (

    SELECT
        c.customer_id,

        COUNT(DISTINCT s.invoice)
            AS total_orders,

        SUM(s.quantity) AS total_units,

        SUM(s.revenue) AS lifetime_spending,

        MIN(s.invoice_date)::DATE
            AS first_purchase,

        MAX(s.invoice_date)::DATE
            AS last_purchase

    FROM fact_sales AS s

    JOIN dim_customer AS c
        ON s.customer_key = c.customer_key

    WHERE c.is_unknown = FALSE

    GROUP BY c.customer_id

)

SELECT
    DENSE_RANK() OVER (
        ORDER BY lifetime_spending DESC
    ) AS customer_rank,

    customer_id,

    total_orders,

    total_units,

    lifetime_spending,

    ROUND(
        lifetime_spending /
        NULLIF(total_orders, 0),
        2
    ) AS average_order_value,

    first_purchase,

    last_purchase,

    last_purchase - first_purchase
        AS customer_relationship_days

FROM customer_metrics

ORDER BY customer_rank, customer_id

LIMIT 20;

-- Query 17: Repeat customer analysis

WITH customer_orders AS (

    SELECT
        customer_key,

        COUNT(DISTINCT invoice)
            AS total_orders,

        SUM(revenue) AS total_revenue

    FROM fact_sales

    WHERE customer_key <> 0

    GROUP BY customer_key

),

customer_classification AS (

    SELECT
        *,

        CASE
            WHEN total_orders = 1
                THEN 'One-time Customer'

            ELSE 'Repeat Customer'

        END AS customer_type

    FROM customer_orders

)

SELECT
    customer_type,

    COUNT(*) AS customer_count,

    SUM(total_orders) AS total_orders,

    SUM(total_revenue) AS total_revenue,

    ROUND(
        AVG(total_revenue),
        2
    ) AS average_customer_spending,

    ROUND(
        COUNT(*) * 100.0 /
        SUM(COUNT(*)) OVER (),
        2
    ) AS customer_share_pct,

    ROUND(
        SUM(total_revenue) * 100.0 /
        SUM(SUM(total_revenue)) OVER (),
        2
    ) AS revenue_share_pct

FROM customer_classification

GROUP BY customer_type

ORDER BY total_revenue DESC;

-- Query 18: Customer purchase frequency

WITH customer_frequency AS (

    SELECT
        customer_key,

        COUNT(DISTINCT invoice)
            AS total_orders,

        SUM(revenue) AS total_revenue

    FROM fact_sales

    WHERE customer_key <> 0

    GROUP BY customer_key

),

frequency_segments AS (

    SELECT
        *,

        CASE

            WHEN total_orders = 1
                THEN 'One-time Buyer'

            WHEN total_orders <= 5
                THEN 'Occasional Buyer'

            WHEN total_orders <= 10
                THEN 'Regular Buyer'

            WHEN total_orders <= 20
                THEN 'Frequent Buyer'

            ELSE 'Highly Frequent Buyer'

        END AS frequency_segment

    FROM customer_frequency

)

SELECT
    frequency_segment,

    COUNT(*) AS customer_count,

    SUM(total_orders) AS total_orders,

    ROUND(
        AVG(total_orders),
        2
    ) AS average_orders,

    SUM(total_revenue) AS total_revenue,

    ROUND(
        AVG(total_revenue),
        2
    ) AS average_customer_spending,

    ROUND(
        COUNT(*) * 100.0 /
        SUM(COUNT(*)) OVER (),
        2
    ) AS customer_share_pct,

    ROUND(
        SUM(total_revenue) * 100.0 /
        SUM(SUM(total_revenue)) OVER (),
        2
    ) AS revenue_share_pct

FROM frequency_segments

GROUP BY frequency_segment

ORDER BY average_orders;

-- Query 19: Customer inactivity analysis

WITH reference_date AS (

    SELECT
        MAX(invoice_date)::DATE
            AS analysis_date

    FROM fact_sales

),

customer_activity AS (

    SELECT
        customer_key,

        MAX(invoice_date)::DATE
            AS last_purchase,

        COUNT(DISTINCT invoice)
            AS total_orders,

        SUM(revenue) AS historical_revenue

    FROM fact_sales

    WHERE customer_key <> 0

    GROUP BY customer_key

),

customer_recency AS (

    SELECT
        c.*,

        r.analysis_date,

        r.analysis_date - c.last_purchase
            AS recency_days

    FROM customer_activity AS c

    CROSS JOIN reference_date AS r

),

customer_status AS (

    SELECT
        *,

        CASE

            WHEN recency_days <= 30
                THEN 'Active'

            WHEN recency_days <= 90
                THEN 'Cooling'

            WHEN recency_days <= 180
                THEN 'At Risk'

            ELSE 'Dormant'

        END AS activity_status

    FROM customer_recency

)

SELECT
    activity_status,

    COUNT(*) AS customer_count,

    ROUND(
        AVG(recency_days),
        2
    ) AS average_recency_days,

    ROUND(
        AVG(total_orders),
        2
    ) AS average_orders,

    SUM(historical_revenue)
        AS historical_revenue,

    ROUND(
        COUNT(*) * 100.0 /
        SUM(COUNT(*)) OVER (),
        2
    ) AS customer_share_pct

FROM customer_status

GROUP BY activity_status

ORDER BY average_recency_days;

-- Query 20: Customer spending quintiles

WITH customer_spending AS (

    SELECT
        customer_key,

        COUNT(DISTINCT invoice)
            AS total_orders,

        SUM(revenue) AS total_spending

    FROM fact_sales

    WHERE customer_key <> 0

    GROUP BY customer_key

),

customer_quintiles AS (

    SELECT
        *,

        NTILE(5) OVER (

            ORDER BY
                total_spending DESC,
                customer_key

        ) AS spending_quintile

    FROM customer_spending

)

SELECT
    spending_quintile,

    CASE spending_quintile

        WHEN 1 THEN 'VIP Customers'

        WHEN 2 THEN 'High Value'

        WHEN 3 THEN 'Medium Value'

        WHEN 4 THEN 'Low Value'

        WHEN 5 THEN 'Very Low Value'

    END AS customer_segment,

    COUNT(*) AS customer_count,

    MIN(total_spending)
        AS minimum_spending,

    MAX(total_spending)
        AS maximum_spending,

    ROUND(
        AVG(total_spending),
        2
    ) AS average_spending,

    ROUND(
        AVG(total_orders),
        2
    ) AS average_orders,

    SUM(total_spending)
        AS segment_revenue,

    ROUND(
        SUM(total_spending) * 100.0 /
        SUM(SUM(total_spending)) OVER (),
        2
    ) AS revenue_share_pct

FROM customer_quintiles

GROUP BY spending_quintile

ORDER BY spending_quintile;