-- Query 21: Customer acquisition cohorts

WITH first_purchase AS (

    SELECT
        customer_key,

        MIN(invoice_date)::DATE
            AS first_purchase_date

    FROM fact_sales

    WHERE customer_key <> 0

    GROUP BY customer_key

),

monthly_cohorts AS (

    SELECT
        DATE_TRUNC(
            'month',
            first_purchase_date
        )::DATE AS cohort_month,

        COUNT(*) AS new_customers

    FROM first_purchase

    GROUP BY 1

)

SELECT
    cohort_month,

    new_customers,

    SUM(new_customers) OVER (

        ORDER BY cohort_month

        ROWS BETWEEN
            UNBOUNDED PRECEDING
            AND CURRENT ROW

    ) AS cumulative_customers,

    ROUND(
        new_customers * 100.0 /
        SUM(new_customers) OVER (),
        2
    ) AS acquisition_share_pct,

    CASE
        WHEN cohort_month = DATE '2009-12-01'
            THEN 'Initial Observation Month'

        WHEN cohort_month = DATE '2011-12-01'
            THEN 'Partial Month'

        ELSE 'Full Month'
    END AS period_status

FROM monthly_cohorts

ORDER BY cohort_month;

-- Query 22: Monthly cohort retention

WITH customer_months AS (

    SELECT DISTINCT
        customer_key,

        DATE_TRUNC(
            'month',
            invoice_date
        )::DATE AS purchase_month

    FROM fact_sales

    WHERE customer_key <> 0

      AND invoice_date < DATE '2011-12-01'

),

customer_cohorts AS (

    SELECT
        customer_key,

        MIN(purchase_month) AS cohort_month

    FROM customer_months

    GROUP BY customer_key

),

cohort_sizes AS (

    SELECT
        cohort_month,

        COUNT(*) AS cohort_size

    FROM customer_cohorts

    GROUP BY cohort_month

),

customer_activity AS (

    SELECT
        c.cohort_month,

        m.customer_key,

        (
            EXTRACT(YEAR FROM m.purchase_month)
            - EXTRACT(YEAR FROM c.cohort_month)
        ) * 12

        +

        (
            EXTRACT(MONTH FROM m.purchase_month)
            - EXTRACT(MONTH FROM c.cohort_month)
        ) AS month_number

    FROM customer_months AS m

    JOIN customer_cohorts AS c
        ON m.customer_key = c.customer_key

),

retention_counts AS (

    SELECT
        cohort_month,

        month_number,

        COUNT(DISTINCT customer_key)
            AS retained_customers

    FROM customer_activity

    GROUP BY
        cohort_month,
        month_number

),

cohort_calendar AS (

    SELECT
        c.cohort_month,

        c.cohort_size,

        g.month_number

    FROM cohort_sizes AS c

    CROSS JOIN GENERATE_SERIES(0, 11)
        AS g(month_number)

    WHERE
        c.cohort_month
        + g.month_number * INTERVAL '1 month'
        <= DATE '2011-11-01'

),

retention_rates AS (

    SELECT
        c.cohort_month,

        c.cohort_size,

        c.month_number,

        ROUND(
            COALESCE(r.retained_customers, 0)
            * 100.0 /
            NULLIF(c.cohort_size, 0),
            2
        ) AS retention_pct

    FROM cohort_calendar AS c

    LEFT JOIN retention_counts AS r

        ON c.cohort_month = r.cohort_month

        AND c.month_number = r.month_number

)

SELECT
    cohort_month,

    cohort_size,

    MAX(retention_pct)
        FILTER (WHERE month_number = 0) AS m0,

    MAX(retention_pct)
        FILTER (WHERE month_number = 1) AS m1,

    MAX(retention_pct)
        FILTER (WHERE month_number = 2) AS m2,

    MAX(retention_pct)
        FILTER (WHERE month_number = 3) AS m3,

    MAX(retention_pct)
        FILTER (WHERE month_number = 4) AS m4,

    MAX(retention_pct)
        FILTER (WHERE month_number = 5) AS m5,

    MAX(retention_pct)
        FILTER (WHERE month_number = 6) AS m6,

    MAX(retention_pct)
        FILTER (WHERE month_number = 7) AS m7,

    MAX(retention_pct)
        FILTER (WHERE month_number = 8) AS m8,

    MAX(retention_pct)
        FILTER (WHERE month_number = 9) AS m9,

    MAX(retention_pct)
        FILTER (WHERE month_number = 10) AS m10,

    MAX(retention_pct)
        FILTER (WHERE month_number = 11) AS m11

FROM retention_rates

GROUP BY
    cohort_month,
    cohort_size

ORDER BY cohort_month;

-- Query 23: Create RFM feature view

CREATE OR REPLACE VIEW vw_customer_rfm AS

WITH reference_date AS (

    SELECT
        MAX(invoice_date)::DATE + 1
            AS analysis_date

    FROM fact_sales

)

SELECT
    c.customer_key,

    c.customer_id,

    r.analysis_date,

    MIN(s.invoice_date)::DATE
        AS first_purchase,

    MAX(s.invoice_date)::DATE
        AS last_purchase,

    r.analysis_date -
        MAX(s.invoice_date)::DATE
        AS recency,

    COUNT(DISTINCT s.invoice)
        AS frequency,

    SUM(s.revenue)
        AS monetary

FROM fact_sales AS s

JOIN dim_customer AS c
    ON s.customer_key = c.customer_key

CROSS JOIN reference_date AS r

WHERE c.is_unknown = FALSE

GROUP BY
    c.customer_key,
    c.customer_id,
    r.analysis_date;


-- Display sample RFM records

SELECT *
FROM vw_customer_rfm
ORDER BY monetary DESC
LIMIT 20;


-- Validate RFM features

SELECT
    COUNT(*) AS total_customers,

    MIN(recency) AS minimum_recency,

    MAX(recency) AS maximum_recency,

    ROUND(AVG(recency), 2)
        AS average_recency,

    MIN(frequency) AS minimum_frequency,

    MAX(frequency) AS maximum_frequency,

    ROUND(AVG(frequency), 2)
        AS average_frequency,

    MIN(monetary) AS minimum_monetary,

    MAX(monetary) AS maximum_monetary,

    ROUND(AVG(monetary), 2)
        AS average_monetary,

    SUM(monetary) AS total_monetary

FROM vw_customer_rfm;

-- Query 24: RFM scoring

CREATE OR REPLACE VIEW vw_customer_rfm_scores AS

WITH rfm_percentiles AS (

    SELECT
        *,

        CUME_DIST() OVER (
            ORDER BY recency DESC
        ) AS recency_percentile,

        CUME_DIST() OVER (
            ORDER BY frequency ASC
        ) AS frequency_percentile,

        CUME_DIST() OVER (
            ORDER BY monetary ASC
        ) AS monetary_percentile

    FROM vw_customer_rfm

),

rfm_scores AS (

    SELECT
        *,

        CEIL(
            recency_percentile * 5
        )::INTEGER AS r_score,

        CEIL(
            frequency_percentile * 5
        )::INTEGER AS f_score,

        CEIL(
            monetary_percentile * 5
        )::INTEGER AS m_score

    FROM rfm_percentiles

)

SELECT
    customer_key,

    customer_id,

    analysis_date,

    first_purchase,

    last_purchase,

    recency,

    frequency,

    monetary,

    r_score,

    f_score,

    m_score,

    CONCAT(
        r_score,
        f_score,
        m_score
    ) AS rfm_code,

    r_score + f_score + m_score
        AS total_rfm_score

FROM rfm_scores;


-- Display top-scoring customers

SELECT *
FROM vw_customer_rfm_scores

ORDER BY
    total_rfm_score DESC,
    monetary DESC

LIMIT 20;


-- Score distribution

SELECT
    total_rfm_score,

    COUNT(*) AS customer_count,

    SUM(monetary) AS total_revenue

FROM vw_customer_rfm_scores

GROUP BY total_rfm_score

ORDER BY total_rfm_score DESC;

-- Query 25: RFM customer segmentation

CREATE OR REPLACE VIEW vw_customer_segments AS

SELECT
    *,

    CASE

        WHEN r_score >= 4
         AND f_score >= 4
         AND m_score >= 4
            THEN 'Champions'

        WHEN r_score >= 3
         AND f_score >= 4
            THEN 'Loyal Customers'

        WHEN r_score >= 4
         AND f_score <= 2
            THEN 'New / Promising Customers'

        WHEN r_score >= 3
         AND f_score >= 2
            THEN 'Potential Loyalists'

        WHEN r_score <= 2
         AND (
             f_score >= 4
             OR m_score >= 4
         )
            THEN 'At Risk'

        WHEN r_score <= 2
         AND f_score <= 2
         AND m_score <= 2
            THEN 'Lost / Dormant Customers'

        WHEN r_score <= 2
            THEN 'Hibernating Customers'

        ELSE 'Needs Attention'

    END AS customer_segment

FROM vw_customer_rfm_scores;


-- Customer segment summary

SELECT
    customer_segment,

    COUNT(*) AS customer_count,

    ROUND(
        AVG(recency),
        2
    ) AS average_recency,

    ROUND(
        AVG(frequency),
        2
    ) AS average_frequency,

    ROUND(
        AVG(monetary),
        2
    ) AS average_spending,

    SUM(monetary) AS segment_revenue,

    ROUND(
        COUNT(*) * 100.0 /
        SUM(COUNT(*)) OVER (),
        2
    ) AS customer_share_pct,

    ROUND(
        SUM(monetary) * 100.0 /
        SUM(SUM(monetary)) OVER (),
        2
    ) AS revenue_share_pct

FROM vw_customer_segments

GROUP BY customer_segment

ORDER BY segment_revenue DESC;


-- Validate segmentation

SELECT
    COUNT(*) AS total_customers,

    COUNT(DISTINCT customer_key)
        AS unique_customers,

    COUNT(DISTINCT customer_segment)
        AS total_segments,

    SUM(monetary) AS total_revenue

FROM vw_customer_segments;

