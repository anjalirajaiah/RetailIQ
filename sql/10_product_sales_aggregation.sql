BEGIN;

DROP TABLE IF EXISTS agg_product_sales;

CREATE TABLE agg_product_sales AS
SELECT
    fs.product_key,
    fs.country_key,
    DATE_TRUNC('month', dd.full_date)::DATE
        AS sales_month,
    SUM(fs.revenue)::NUMERIC(18,2)
        AS merchandise_revenue,
    SUM(fs.quantity)::BIGINT
        AS merchandise_units,
    COUNT(*)::BIGINT
        AS transaction_lines
FROM fact_sales fs
JOIN dim_product dp
    ON fs.product_key = dp.product_key
JOIN dim_date dd
    ON fs.date_key = dd.date_key
WHERE dp.stock_category = 'Merchandise Candidate'
GROUP BY
    fs.product_key,
    fs.country_key,
    DATE_TRUNC('month', dd.full_date)::DATE;

ALTER TABLE agg_product_sales
ADD PRIMARY KEY (
    product_key,
    country_key,
    sales_month
);

CREATE INDEX idx_agg_product_sales_month
ON agg_product_sales(sales_month);

CREATE INDEX idx_agg_product_sales_country
ON agg_product_sales(country_key);

ANALYZE agg_product_sales;

COMMIT;