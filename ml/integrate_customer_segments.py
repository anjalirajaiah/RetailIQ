
import sys
import json
from pathlib import Path

import pandas as pd
import numpy as np
import joblib

from sqlalchemy import text

BASE_DIR = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(BASE_DIR / "pipelines"))

from db_config import get_engine

REPORT_DIR = BASE_DIR / "reports" / "ml"
MODEL_DIR = BASE_DIR / "models"

print("=" * 65)
print("RetailIQ - ML Segmentation Integration")
print("=" * 65)

# ==================================================
# 1. LOAD EXISTING ML RESULTS
# ==================================================

df = pd.read_csv(
    REPORT_DIR / "customer_ml_segments.csv"
)

profiles = pd.read_csv(
    REPORT_DIR / "cluster_profiles.csv"
)

report_path = (
    REPORT_DIR / "customer_segmentation_report.json"
)

with open(report_path, encoding="utf-8") as file:
    report = json.load(file)

assert report["validation_status"] == "PASSED"
assert len(df) == 5878
assert df["customer_key"].is_unique
assert set(df["cluster"].unique()) == {0, 1}

# ==================================================
# 2. ASSIGN BUSINESS SEGMENT NAMES
# ==================================================

segment_mapping = {
    0: "Low Engagement Customers",
    1: "High Value Engaged Customers"
}

df["ml_segment"] = df["cluster"].map(
    segment_mapping
)

profiles["ml_segment"] = profiles["cluster"].map(
    segment_mapping
)

assert df["ml_segment"].notna().all()

# ==================================================
# 3. PREPARE DATABASE RECORDS
# ==================================================

db_df = df[
    [
        "customer_key",
        "recency",
        "frequency",
        "monetary",
        "rfm_segment",
        "cluster",
        "ml_segment",
        "pca_1",
        "pca_2"
    ]
].copy()

records = db_df.to_dict(orient="records")

engine = get_engine()

# ==================================================
# 4. CREATE POSTGRESQL TABLE
# ==================================================

create_table_sql = """
CREATE TABLE IF NOT EXISTS customer_ml_segments (
    customer_key INTEGER PRIMARY KEY
        REFERENCES dim_customer(customer_key),

    recency INTEGER NOT NULL,
    frequency INTEGER NOT NULL,
    monetary NUMERIC(18,2) NOT NULL,

    rfm_segment VARCHAR(100) NOT NULL,
    cluster INTEGER NOT NULL,
    ml_segment VARCHAR(100) NOT NULL,

    pca_1 DOUBLE PRECISION,
    pca_2 DOUBLE PRECISION,

    analysis_date DATE NOT NULL,

    CHECK (recency >= 0),
    CHECK (frequency > 0),
    CHECK (monetary > 0)
);
"""

insert_sql = """
INSERT INTO customer_ml_segments (
    customer_key,
    recency,
    frequency,
    monetary,
    rfm_segment,
    cluster,
    ml_segment,
    pca_1,
    pca_2,
    analysis_date
)
VALUES (
    :customer_key,
    :recency,
    :frequency,
    :monetary,
    :rfm_segment,
    :cluster,
    :ml_segment,
    :pca_1,
    :pca_2,
    DATE '2011-12-10'
);
"""

# ==================================================
# 5. CREATE DASHBOARD VIEW
# ==================================================

view_sql = """
CREATE OR REPLACE VIEW vw_ml_cluster_profiles AS
SELECT
    cluster,
    ml_segment,
    COUNT(*) AS customers,

    ROUND(AVG(recency), 2)
        AS average_recency,

    ROUND(AVG(frequency), 2)
        AS average_frequency,

    ROUND(AVG(monetary), 2)
        AS average_monetary,

    SUM(monetary)
        AS total_revenue,

    ROUND(
        100.0 * COUNT(*)
        / SUM(COUNT(*)) OVER (),
        2
    ) AS customer_share_pct,

    ROUND(
        100.0 * SUM(monetary)
        / SUM(SUM(monetary)) OVER (),
        2
    ) AS revenue_share_pct

FROM customer_ml_segments

GROUP BY
    cluster,
    ml_segment;
"""

# ==================================================
# 6. LOAD AND VALIDATE DATABASE
# ==================================================

with engine.begin() as connection:

    connection.execute(text(create_table_sql))

    connection.execute(
        text("TRUNCATE TABLE customer_ml_segments")
    )

    connection.execute(
        text(insert_sql),
        records
    )

    connection.execute(text(view_sql))

    connection.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_ml_segment
        ON customer_ml_segments(ml_segment);
    """))

    result = connection.execute(text("""
        SELECT
            COUNT(*) AS customers,
            COUNT(DISTINCT customer_key)
                AS unique_customers,
            COUNT(DISTINCT cluster)
                AS clusters,
            SUM(monetary)
                AS historical_revenue
        FROM customer_ml_segments;
    """)).mappings().one()

    assert result["customers"] == 5878
    assert result["unique_customers"] == 5878
    assert result["clusters"] == 2

    assert np.isclose(
        float(result["historical_revenue"]),
        17374804.25,
        atol=0.01,
        rtol=0
    )

    summary = pd.read_sql(
        text("""
            SELECT *
            FROM vw_ml_cluster_profiles
            ORDER BY cluster;
        """),
        connection
    )

engine.dispose()

# ==================================================
# 7. UPDATE LOCAL MODEL ARTIFACTS
# ==================================================

df.to_csv(
    REPORT_DIR / "customer_ml_segments.csv",
    index=False
)

profiles.to_csv(
    REPORT_DIR / "cluster_profiles.csv",
    index=False
)

joblib.dump(
    segment_mapping,
    MODEL_DIR / "customer_segment_mapping.joblib"
)

comparison = pd.crosstab(
    df["rfm_segment"],
    df["ml_segment"],
    margins=True
)

comparison.to_csv(
    REPORT_DIR / "rfm_ml_comparison.csv"
)

report["segment_mapping"] = segment_mapping
report["analysis_date"] = "2011-12-10"
report["database_table"] = "customer_ml_segments"
report["database_view"] = "vw_ml_cluster_profiles"
report["database_validation"] = "PASSED"

with open(
    report_path,
    "w",
    encoding="utf-8"
) as file:
    json.dump(report, file, indent=4)

# ==================================================
# 8. FINAL OUTPUT
# ==================================================

print("\nDatabase cluster profiles:")

print(summary.to_string(index=False))

print("\nTotal customers:", result["customers"])

print(
    "Unique customers:",
    result["unique_customers"]
)

print("Total clusters:", result["clusters"])

print(
    "Historical revenue:",
    f"£{result['historical_revenue']:,.2f}"
)

print("\nDatabase table: customer_ml_segments")
print("Database view: vw_ml_cluster_profiles")

print("\nDatabase validation: PASSED")
print("Business segment naming: COMPLETED")
print("ML integration: COMPLETED")
