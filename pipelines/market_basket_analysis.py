
import gc
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from scipy.sparse import csr_matrix
from sqlalchemy import text

from db_config import get_engine


# =====================================================
# Configuration
# =====================================================

BASE_DIR = Path(__file__).resolve().parents[1]

REPORT_DIR = BASE_DIR / "reports" / "analytics"
REPORT_DIR.mkdir(parents=True, exist_ok=True)

MIN_PRODUCT_ORDERS = 50
MIN_PAIR_ORDERS = 50
MIN_SUPPORT = 0.002
MIN_CONFIDENCE = 0.30
MIN_LIFT = 1.0

BLOCK_SIZE = 256

EXPECTED_SQL_PAIRS = 134349

start_time = time.perf_counter()

engine = get_engine()

print("=" * 65)
print("RetailIQ - Optimized Market Basket Analysis")
print("=" * 65)


# =====================================================
# STEP 1: Extract merchandise basket items
# =====================================================

print("\n[1/8] Extracting basket data from PostgreSQL...")

basket_query = """
SELECT DISTINCT
    s.invoice,
    s.product_key
FROM fact_sales AS s
JOIN dim_product AS p
    ON s.product_key = p.product_key
WHERE p.stock_category = 'Merchandise Candidate'
"""

product_query = """
SELECT
    product_key,
    stock_code,
    description
FROM dim_product
WHERE stock_category = 'Merchandise Candidate'
"""

with engine.connect() as connection:

    basket_items = pd.read_sql(
        text(basket_query),
        connection
    )

    products = pd.read_sql(
        text(product_query),
        connection
    )

engine.dispose()

total_baskets = basket_items["invoice"].nunique()
total_basket_items = len(basket_items)
total_products = basket_items["product_key"].nunique()

print(f"Total baskets: {total_baskets:,}")
print(f"Distinct basket items: {total_basket_items:,}")
print(f"Total products: {total_products:,}")


# =====================================================
# STEP 2: Basket size analysis
# =====================================================

print("\n[2/8] Analyzing shopping basket sizes...")

basket_sizes = (
    basket_items
    .groupby("invoice")
    .size()
    .reset_index(name="unique_products")
)

basket_sizes["basket_type"] = pd.cut(
    basket_sizes["unique_products"],
    bins=[0, 1, 5, 10, 20, np.inf],
    labels=[
        "Single Product",
        "Small Basket",
        "Medium Basket",
        "Large Basket",
        "Very Large Basket"
    ]
)

basket_summary = (
    basket_sizes
    .groupby("basket_type", observed=True)
    .agg(
        total_orders=("unique_products", "size"),
        average_unique_products=("unique_products", "mean"),
        minimum_products=("unique_products", "min"),
        maximum_products=("unique_products", "max")
    )
    .reset_index()
)

basket_summary["order_share_pct"] = (
    basket_summary["total_orders"]
    / total_baskets * 100
).round(2)

basket_summary["average_unique_products"] = (
    basket_summary["average_unique_products"].round(2)
)

print(basket_summary.to_string(index=False))

basket_summary.to_csv(
    REPORT_DIR / "basket_size_analysis.csv",
    index=False
)


# =====================================================
# STEP 3: Filter frequent products
# =====================================================

print("\n[3/8] Identifying frequent products...")

product_counts = (
    basket_items
    .groupby("product_key")
    .size()
)

frequent_counts = product_counts[
    product_counts >= MIN_PRODUCT_ORDERS
].sort_index()

frequent_keys = frequent_counts.index.to_numpy(
    dtype=np.int32
)

frequent_items = basket_items[
    basket_items["product_key"].isin(frequent_keys)
].copy()

print(f"Frequent products: {len(frequent_keys):,}")
print(f"Filtered basket items: {len(frequent_items):,}")

filtered_sizes = (
    frequent_items.groupby("invoice").size()
)

estimated_pairs = int(
    (filtered_sizes * (filtered_sizes - 1) // 2).sum()
)

print(f"Estimated pair combinations: {estimated_pairs:,}")

del basket_items
del basket_sizes
del product_counts
del filtered_sizes

gc.collect()


# =====================================================
# STEP 4: Construct sparse basket-product matrix
# =====================================================

print("\n[4/8] Constructing sparse matrix...")

row_indices, invoice_labels = pd.factorize(
    frequent_items["invoice"],
    sort=False
)

column_indices = np.searchsorted(
    frequent_keys,
    frequent_items["product_key"].to_numpy()
)

matrix = csr_matrix(
    (
        np.ones(len(frequent_items), dtype=np.int32),
        (
            row_indices.astype(np.int32),
            column_indices.astype(np.int32)
        )
    ),
    shape=(
        len(invoice_labels),
        len(frequent_keys)
    ),
    dtype=np.int32
)

matrix.sort_indices()

assert matrix.nnz == len(frequent_items)

matrix_memory_mb = (
    matrix.data.nbytes
    + matrix.indices.nbytes
    + matrix.indptr.nbytes
) / (1024 ** 2)

print(f"Matrix shape: {matrix.shape}")
print(f"Non-zero entries: {matrix.nnz:,}")
print(f"CSR storage: {matrix_memory_mb:.2f} MB")

del frequent_items
del row_indices
del column_indices
del invoice_labels

gc.collect()


# =====================================================
# STEP 5: Calculate product pairs in blocks
# =====================================================

print("\n[5/8] Calculating product co-occurrences...")

pair_start_time = time.perf_counter()

n_products = matrix.shape[1]

matrix_csc = matrix.tocsc()

pair_frames = []

for start in range(0, n_products, BLOCK_SIZE):

    end = min(
        start + BLOCK_SIZE,
        n_products
    )

    block = matrix_csc[:, start:end]

    cooccurrence = (
        block.T @ matrix
    ).tocoo()

    global_rows = cooccurrence.row + start

    mask = (
        (global_rows < cooccurrence.col)
        & (cooccurrence.data >= MIN_PAIR_ORDERS)
    )

    pair_frames.append(
        pd.DataFrame({
            "product_a": frequent_keys[
                global_rows[mask]
            ],
            "product_b": frequent_keys[
                cooccurrence.col[mask]
            ],
            "pair_orders": cooccurrence.data[mask]
        })
    )

    print(
        f"Processed products {end:,}/{n_products:,}",
        flush=True
    )

    del block
    del cooccurrence
    del global_rows
    del mask

pairs = pd.concat(
    pair_frames,
    ignore_index=True
)

pair_elapsed = time.perf_counter() - pair_start_time

print(f"\nUnique product pairs: {len(pairs):,}")
print(f"Pair calculation time: {pair_elapsed:.2f} seconds")

del pair_frames
del matrix
del matrix_csc

gc.collect()


# =====================================================
# STEP 6: Product pair analysis
# =====================================================

print("\n[6/8] Preparing product pair report...")

pairs["support"] = (
    pairs["pair_orders"] / total_baskets
)

product_lookup = products.set_index("product_key")

pairs["product_a_code"] = pairs["product_a"].map(
    product_lookup["stock_code"]
)

pairs["product_a_name"] = pairs["product_a"].map(
    product_lookup["description"]
)

pairs["product_b_code"] = pairs["product_b"].map(
    product_lookup["stock_code"]
)

pairs["product_b_name"] = pairs["product_b"].map(
    product_lookup["description"]
)

pairs["support_pct"] = (
    pairs["support"] * 100
).round(4)

pairs = pairs.sort_values(
    ["pair_orders", "product_a", "product_b"],
    ascending=[False, True, True]
).reset_index(drop=True)

pairs["pair_rank"] = (
    pairs["pair_orders"]
    .rank(method="dense", ascending=False)
    .astype(int)
)

pairs.to_csv(
    REPORT_DIR / "frequent_product_pairs.csv",
    index=False
)

print(
    pairs[
        [
            "product_a_code",
            "product_b_code",
            "pair_orders",
            "support_pct"
        ]
    ].head(20).to_string(index=False)
)


# =====================================================
# STEP 7: Generate directional association rules
# =====================================================

print("\n[7/8] Generating association rules...")

forward_rules = pairs[
    ["product_a", "product_b", "pair_orders"]
].rename(
    columns={
        "product_a": "antecedent_key",
        "product_b": "consequent_key"
    }
)

reverse_rules = pairs[
    ["product_b", "product_a", "pair_orders"]
].rename(
    columns={
        "product_b": "antecedent_key",
        "product_a": "consequent_key"
    }
)

rules = pd.concat(
    [forward_rules, reverse_rules],
    ignore_index=True
)

rules["antecedent_orders"] = rules[
    "antecedent_key"
].map(frequent_counts)

rules["consequent_orders"] = rules[
    "consequent_key"
].map(frequent_counts)

rules["total_orders"] = total_baskets

rules["support"] = (
    rules["pair_orders"] / total_baskets
)

rules["confidence"] = (
    rules["pair_orders"]
    / rules["antecedent_orders"]
)

rules["lift"] = (
    rules["confidence"]
    / (
        rules["consequent_orders"]
        / total_baskets
    )
)

invalid_rules = rules[
    (rules["support"] < 0)
    | (rules["support"] > 1)
    | (rules["confidence"] < 0)
    | (rules["confidence"] > 1)
    | (rules["lift"] <= 0)
    | (~np.isfinite(rules["lift"]))
    | (
        rules["pair_orders"]
        > rules["antecedent_orders"]
    )
    | (
        rules["pair_orders"]
        > rules["consequent_orders"]
    )
    | (
        rules["antecedent_key"]
        == rules["consequent_key"]
    )
]

qualified_rules = rules[
    (rules["support"] >= MIN_SUPPORT)
    & (rules["confidence"] >= MIN_CONFIDENCE)
    & (rules["lift"] > MIN_LIFT)
].copy()

qualified_rules["antecedent_code"] = (
    qualified_rules["antecedent_key"]
    .map(product_lookup["stock_code"])
)

qualified_rules["antecedent"] = (
    qualified_rules["antecedent_key"]
    .map(product_lookup["description"])
)

qualified_rules["consequent_code"] = (
    qualified_rules["consequent_key"]
    .map(product_lookup["stock_code"])
)

qualified_rules["consequent"] = (
    qualified_rules["consequent_key"]
    .map(product_lookup["description"])
)

qualified_rules["support_pct"] = (
    qualified_rules["support"] * 100
).round(4)

qualified_rules["confidence_pct"] = (
    qualified_rules["confidence"] * 100
).round(2)

qualified_rules = qualified_rules.sort_values(
    [
        "lift",
        "confidence",
        "pair_orders",
        "antecedent_key",
        "consequent_key"
    ],
    ascending=[
        False,
        False,
        False,
        True,
        True
    ]
).reset_index(drop=True)

qualified_rules.insert(
    0,
    "rule_rank",
    np.arange(1, len(qualified_rules) + 1)
)

qualified_rules.to_csv(
    REPORT_DIR / "association_rules.csv",
    index=False
)

top_rules = qualified_rules[
    [
        "rule_rank",
        "antecedent",
        "consequent",
        "pair_orders",
        "support_pct",
        "confidence_pct",
        "lift"
    ]
].head(25).copy()

top_rules["lift"] = top_rules["lift"].round(4)

print("\nTOP 25 ASSOCIATION RULES")
print(top_rules.to_string(index=False))

top_rules.to_csv(
    REPORT_DIR / "top_25_association_rules.csv",
    index=False
)


# =====================================================
# STEP 8: Validation and performance benchmarking
# =====================================================

print("\n[8/8] Validating results...")

assert len(invalid_rules) == 0, "Invalid rules detected"

assert len(rules) == 2 * len(pairs), (
    "Directional rule count mismatch"
)

assert not pairs.duplicated(
    ["product_a", "product_b"]
).any(), "Duplicate product pairs detected"

assert pairs["pair_orders"].min() >= MIN_PAIR_ORDERS

assert int(basket_summary["total_orders"].sum()) == total_baskets

sql_pair_count_matches = (
    len(pairs) == EXPECTED_SQL_PAIRS
)

total_elapsed = time.perf_counter() - start_time

report = {
    "total_baskets": int(total_baskets),
    "total_basket_items": int(total_basket_items),
    "total_products": int(total_products),
    "frequent_products": int(len(frequent_keys)),
    "estimated_pair_combinations": estimated_pairs,
    "unique_product_pairs": int(len(pairs)),
    "directional_rules": int(len(rules)),
    "qualified_rules": int(len(qualified_rules)),
    "invalid_rules": int(len(invalid_rules)),
    "sql_expected_pairs": EXPECTED_SQL_PAIRS,
    "sql_pair_count_matches": bool(sql_pair_count_matches),
    "sparse_matrix_storage_mb": round(matrix_memory_mb, 2),
    "pair_calculation_seconds": round(pair_elapsed, 2),
    "total_execution_seconds": round(total_elapsed, 2),
    "minimum_product_orders": MIN_PRODUCT_ORDERS,
    "minimum_pair_orders": MIN_PAIR_ORDERS,
    "minimum_support": MIN_SUPPORT,
    "minimum_confidence": MIN_CONFIDENCE,
    "lift_must_exceed": MIN_LIFT,
    "validation_status": (
        "PASSED" if sql_pair_count_matches
        else "REVIEW_REQUIRED"
    )
}

report_path = (
    BASE_DIR
    / "reports"
    / "market_basket_report.json"
)

with open(report_path, "w", encoding="utf-8") as file:
    json.dump(report, file, indent=4)

print("\n" + "=" * 65)
print("MARKET BASKET ANALYSIS REPORT")
print("=" * 65)

for key, value in report.items():
    print(f"{key}: {value}")

if not sql_pair_count_matches:
    raise ValueError(
        "Python pair count does not match SQL benchmark."
    )

print("\nMarket Basket Analysis completed successfully!")
print(f"Reports saved to: {REPORT_DIR}")
