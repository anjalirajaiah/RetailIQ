-- =====================================================
-- RetailIQ: Market Basket Analysis
-- Module 7.6
-- =====================================================
\timing on
\echo 'Starting RetailIQ Market Basket Analysis'
DROP TABLE IF EXISTS pg_temp.tmp_basket_rules;
DROP TABLE IF EXISTS pg_temp.tmp_product_pairs;
DROP TABLE IF EXISTS pg_temp.tmp_frequent_basket_items;
DROP TABLE IF EXISTS pg_temp.tmp_frequent_items;
DROP TABLE IF EXISTS pg_temp.tmp_basket_items;

CREATE TEMP TABLE tmp_basket_items AS

SELECT DISTINCT
    s.invoice,
    s.product_key

FROM fact_sales AS s

JOIN dim_product AS p
    ON s.product_key = p.product_key

WHERE p.stock_category = 'Merchandise Candidate';


CREATE UNIQUE INDEX idx_basket_invoice_product
ON tmp_basket_items(invoice, product_key);

CREATE INDEX idx_basket_product
ON tmp_basket_items(product_key);

ANALYZE tmp_basket_items;

-- Query 26: Shopping basket size analysis

WITH basket_sizes AS (

    SELECT
        invoice,

        COUNT(*) AS unique_products

    FROM tmp_basket_items

    GROUP BY invoice

),

basket_segments AS (

    SELECT
        invoice,

        unique_products,

        CASE

            WHEN unique_products = 1
                THEN 'Single Product'

            WHEN unique_products BETWEEN 2 AND 5
                THEN 'Small Basket'

            WHEN unique_products BETWEEN 6 AND 10
                THEN 'Medium Basket'

            WHEN unique_products BETWEEN 11 AND 20
                THEN 'Large Basket'

            ELSE 'Very Large Basket'

        END AS basket_type

    FROM basket_sizes

)

SELECT
    basket_type,

    COUNT(*) AS total_orders,

    ROUND(
        AVG(unique_products),
        2
    ) AS average_unique_products,

    MIN(unique_products)
        AS minimum_products,

    MAX(unique_products)
        AS maximum_products,

    ROUND(
        COUNT(*) * 100.0 /
        SUM(COUNT(*)) OVER (),
        2
    ) AS order_share_pct

FROM basket_segments

GROUP BY basket_type

ORDER BY minimum_products;

-- =====================================================
-- Query 27: Optimized frequently purchased product pairs
-- =====================================================

-- Step 1: Identify frequent products

CREATE TEMP TABLE tmp_frequent_items AS

SELECT
    product_key,
    COUNT(*) AS product_orders

FROM tmp_basket_items

GROUP BY product_key

HAVING COUNT(*) >= 50;


CREATE UNIQUE INDEX idx_frequent_product
ON tmp_frequent_items(product_key);

ANALYZE tmp_frequent_items;


-- Step 2: Filter basket items BEFORE generating pairs

CREATE TEMP TABLE tmp_frequent_basket_items AS

SELECT
    b.invoice,
    b.product_key

FROM tmp_basket_items AS b

JOIN tmp_frequent_items AS f
    ON b.product_key = f.product_key;


CREATE UNIQUE INDEX idx_frequent_basket_invoice
ON tmp_frequent_basket_items(invoice, product_key);

ANALYZE tmp_frequent_basket_items;


-- Step 3: Estimate computational workload

WITH basket_sizes AS (

    SELECT
        invoice,
        COUNT(*) AS item_count

    FROM tmp_frequent_basket_items

    GROUP BY invoice

)

SELECT
    COUNT(*) AS baskets_with_frequent_items,

    MAX(item_count) AS largest_filtered_basket,

    SUM(
        item_count * (item_count - 1) / 2
    ) AS estimated_pair_combinations

FROM basket_sizes;


-- Step 4: Generate product pairs

CREATE TEMP TABLE tmp_product_pairs AS

SELECT
    a.product_key AS product_a,

    b.product_key AS product_b,

    COUNT(*) AS pair_orders

FROM tmp_frequent_basket_items AS a

JOIN tmp_frequent_basket_items AS b

    ON a.invoice = b.invoice

    AND a.product_key < b.product_key

GROUP BY
    a.product_key,
    b.product_key

HAVING COUNT(*) >= 50;


ANALYZE tmp_product_pairs;


-- Step 5: Display top 20 product pairs

WITH basket_total AS (

    SELECT
        COUNT(DISTINCT invoice) AS total_baskets

    FROM tmp_basket_items

)

SELECT
    DENSE_RANK() OVER (
        ORDER BY pp.pair_orders DESC
    ) AS pair_rank,

    pa.stock_code AS product_a_code,

    pa.description AS product_a,

    pb.stock_code AS product_b_code,

    pb.description AS product_b,

    pp.pair_orders,

    ROUND(
        pp.pair_orders * 100.0 /
        NULLIF(bt.total_baskets, 0),
        4
    ) AS support_pct

FROM tmp_product_pairs AS pp

JOIN dim_product AS pa
    ON pp.product_a = pa.product_key

JOIN dim_product AS pb
    ON pp.product_b = pb.product_key

CROSS JOIN basket_total AS bt

ORDER BY
    pp.pair_orders DESC,
    pp.product_a,
    pp.product_b

LIMIT 20;

-- Query 28: Association rule mining

CREATE TEMP TABLE tmp_basket_rules AS

WITH total_baskets AS (

    SELECT
        COUNT(DISTINCT invoice)
            AS total_orders

    FROM tmp_basket_items

),

directional_pairs AS (

    SELECT
        product_a AS antecedent_key,

        product_b AS consequent_key,

        pair_orders

    FROM tmp_product_pairs

    UNION ALL

    SELECT
        product_b AS antecedent_key,

        product_a AS consequent_key,

        pair_orders

    FROM tmp_product_pairs

)

SELECT
    dp.antecedent_key,

    dp.consequent_key,

    fa.product_orders
        AS antecedent_orders,

    fb.product_orders
        AS consequent_orders,

    dp.pair_orders,

    tb.total_orders,

    dp.pair_orders::NUMERIC /

        NULLIF(tb.total_orders, 0)

        AS support,

    dp.pair_orders::NUMERIC /

        NULLIF(fa.product_orders, 0)

        AS confidence,

    (
        dp.pair_orders::NUMERIC
        * tb.total_orders
    )

    /

    NULLIF(
        fa.product_orders::NUMERIC
        * fb.product_orders,
        0
    ) AS lift

FROM directional_pairs AS dp

JOIN tmp_frequent_items AS fa

    ON dp.antecedent_key = fa.product_key

JOIN tmp_frequent_items AS fb

    ON dp.consequent_key = fb.product_key

CROSS JOIN total_baskets AS tb;


-- Top 25 association rules

SELECT

    ROW_NUMBER() OVER (

        ORDER BY
            r.lift DESC,
            r.confidence DESC,
            r.pair_orders DESC,
            r.antecedent_key,
            r.consequent_key

    ) AS rule_rank,

    pa.stock_code AS antecedent_code,

    pa.description AS antecedent,

    pb.stock_code AS consequent_code,

    pb.description AS consequent,

    r.pair_orders,

    ROUND(
        r.support * 100,
        4
    ) AS support_pct,

    ROUND(
        r.confidence * 100,
        2
    ) AS confidence_pct,

    ROUND(
        r.lift,
        4
    ) AS lift

FROM tmp_basket_rules AS r

JOIN dim_product AS pa

    ON r.antecedent_key = pa.product_key

JOIN dim_product AS pb

    ON r.consequent_key = pb.product_key

WHERE r.support >= 0.002

  AND r.confidence >= 0.30

  AND r.lift > 1

ORDER BY rule_rank

LIMIT 25;

-- Market Basket Analysis validation

SELECT

    (
        SELECT COUNT(DISTINCT invoice)
        FROM tmp_basket_items
    ) AS total_baskets,

    (
        SELECT COUNT(DISTINCT product_key)
        FROM tmp_basket_items
    ) AS total_products,

    (
        SELECT COUNT(*)
        FROM tmp_frequent_items
    ) AS frequent_products,

    (
        SELECT COUNT(*)
        FROM tmp_product_pairs
    ) AS unique_product_pairs,

    COUNT(*) AS directional_rules,

    COUNT(*) FILTER (

        WHERE support >= 0.002

          AND confidence >= 0.30

          AND lift > 1

    ) AS qualified_rules,

    COUNT(*) FILTER (

        WHERE support < 0

           OR support > 1

           OR confidence < 0

           OR confidence > 1

           OR pair_orders > antecedent_orders

           OR pair_orders > consequent_orders

           OR antecedent_key = consequent_key

           OR lift <= 0

    ) AS invalid_rules

FROM tmp_basket_rules;

