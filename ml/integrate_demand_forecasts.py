
import sys
import json
from pathlib import Path

import pandas as pd
import numpy as np

from sqlalchemy import text

# ==================================================
# 1. CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(BASE_DIR / "pipelines"))

from db_config import get_engine

REPORT_DIR = BASE_DIR / "reports" / "ml"

print("=" * 65)
print("RetailIQ - Forecasting Database Integration")
print("=" * 65)

# ==================================================
# 2. LOAD GENERATED RESULTS
# ==================================================

forecasts = pd.read_csv(
    REPORT_DIR / "demand_forecasts.csv",
    dtype={"stock_code": str}
)

inventory = pd.read_csv(
    REPORT_DIR / "inventory_recommendations.csv",
    dtype={"stock_code": str}
)

metrics = pd.read_csv(
    REPORT_DIR / "forecast_model_metrics.csv"
)

report_path = (
    REPORT_DIR / "demand_forecasting_report.json"
)

with open(report_path, encoding="utf-8") as file:
    report = json.load(file)

selected_model = report["selected_model"]

print("\nForecast records:", len(forecasts))
print("Inventory records:", len(inventory))
print("Model evaluation records:", len(metrics))
print("Selected model:", selected_model)

# ==================================================
# 3. SOURCE VALIDATION
# ==================================================

assert report["validation_status"] == "PASSED"

assert len(forecasts) == 200
assert len(inventory) == 50
assert len(metrics) == 3

assert forecasts["product_key"].nunique() == 50

assert forecasts["week_start"].nunique() == 4

assert inventory["product_key"].is_unique

assert not forecasts.duplicated(
    ["product_key", "week_start"]
).any()

assert (forecasts["forecast_units"] >= 0).all()

assert forecasts["model_name"].eq(
    selected_model
).all()

assert forecasts["forecast_units"].sum() == 89062

assert inventory[
    "four_week_forecast_units"
].sum() == 89062

assert set(forecasts["product_key"]) == set(
    inventory["product_key"]
)

# Validate inventory totals for each product

forecast_totals = (
    forecasts.groupby("product_key")
    ["forecast_units"].sum()
    .sort_index()
)

inventory_totals = (
    inventory.set_index("product_key")
    ["four_week_forecast_units"]
    .sort_index()
)

assert np.array_equal(
    forecast_totals.to_numpy(),
    inventory_totals.to_numpy()
)

assert selected_model == metrics.loc[
    metrics["wape_pct"].idxmin(),
    "model"
]

print("Source validation: PASSED")

# ==================================================
# 4. PREPARE DATABASE RECORDS
# ==================================================

forecasts["week_start"] = pd.to_datetime(
    forecasts["week_start"]
).dt.date

forecasts["training_end_date"] = pd.to_datetime(
    forecasts["training_end_date"]
).dt.date

forecast_columns = [
    "product_key",
    "week_start",
    "forecast_units",
    "model_name",
    "training_end_date"
]

inventory_columns = [
    "product_key",
    "four_week_forecast_units",
    "average_weekly_forecast",
    "historical_weekly_std",
    "assumed_lead_time_weeks",
    "estimated_safety_stock",
    "estimated_reorder_point",
    "planning_stock_target"
]

metrics["is_selected"] = (
    metrics["model"] == selected_model
)

metric_columns = [
    "model",
    "mae",
    "rmse",
    "wape_pct",
    "is_selected"
]

forecast_records = forecasts[
    forecast_columns
].to_dict(orient="records")

inventory_records = inventory[
    inventory_columns
].to_dict(orient="records")

metric_records = metrics[
    metric_columns
].to_dict(orient="records")

# ==================================================
# 5. DATABASE SCHEMA
# ==================================================

create_forecasts_sql = """
CREATE TABLE IF NOT EXISTS demand_forecasts (

    product_key INTEGER NOT NULL
        REFERENCES dim_product(product_key),

    week_start DATE NOT NULL,

    forecast_units INTEGER NOT NULL
        CHECK (forecast_units >= 0),

    model_name VARCHAR(50) NOT NULL,

    training_end_date DATE NOT NULL,

    PRIMARY KEY (product_key, week_start),

    CHECK (week_start > training_end_date)
);
"""

create_inventory_sql = """
CREATE TABLE IF NOT EXISTS inventory_recommendations (

    product_key INTEGER PRIMARY KEY
        REFERENCES dim_product(product_key),

    four_week_forecast_units INTEGER NOT NULL
        CHECK (four_week_forecast_units >= 0),

    average_weekly_forecast NUMERIC(18,2)
        NOT NULL CHECK (average_weekly_forecast >= 0),

    historical_weekly_std NUMERIC(18,2)
        NOT NULL CHECK (historical_weekly_std >= 0),

    assumed_lead_time_weeks INTEGER
        NOT NULL CHECK (assumed_lead_time_weeks > 0),

    estimated_safety_stock INTEGER
        NOT NULL CHECK (estimated_safety_stock >= 0),

    estimated_reorder_point INTEGER
        NOT NULL CHECK (estimated_reorder_point >= 0),

    planning_stock_target INTEGER
        NOT NULL CHECK (planning_stock_target >= 0),

    CHECK (
        planning_stock_target =
        four_week_forecast_units + estimated_safety_stock
    )
);
"""

create_metrics_sql = """
CREATE TABLE IF NOT EXISTS forecast_model_metrics (

    model VARCHAR(50) PRIMARY KEY,

    mae NUMERIC(18,4) NOT NULL
        CHECK (mae >= 0),

    rmse NUMERIC(18,4) NOT NULL
        CHECK (rmse >= 0),

    wape_pct NUMERIC(18,4) NOT NULL
        CHECK (wape_pct >= 0),

    is_selected BOOLEAN NOT NULL
);
"""

# ==================================================
# 6. INSERT STATEMENTS
# ==================================================

insert_forecasts_sql = """
INSERT INTO demand_forecasts (
    product_key,
    week_start,
    forecast_units,
    model_name,
    training_end_date
)
VALUES (
    :product_key,
    :week_start,
    :forecast_units,
    :model_name,
    :training_end_date
);
"""

insert_inventory_sql = """
INSERT INTO inventory_recommendations (
    product_key,
    four_week_forecast_units,
    average_weekly_forecast,
    historical_weekly_std,
    assumed_lead_time_weeks,
    estimated_safety_stock,
    estimated_reorder_point,
    planning_stock_target
)
VALUES (
    :product_key,
    :four_week_forecast_units,
    :average_weekly_forecast,
    :historical_weekly_std,
    :assumed_lead_time_weeks,
    :estimated_safety_stock,
    :estimated_reorder_point,
    :planning_stock_target
);
"""

insert_metrics_sql = """
INSERT INTO forecast_model_metrics (
    model,
    mae,
    rmse,
    wape_pct,
    is_selected
)
VALUES (
    :model,
    :mae,
    :rmse,
    :wape_pct,
    :is_selected
);
"""

# ==================================================
# 7. DJANGO DASHBOARD VIEWS
# ==================================================

forecast_view_sql = """
CREATE OR REPLACE VIEW vw_demand_forecasts AS

SELECT
    f.product_key,
    p.stock_code,
    p.description,
    f.week_start,
    f.forecast_units,
    f.model_name,
    f.training_end_date

FROM demand_forecasts f

JOIN dim_product p
    ON f.product_key = p.product_key;
"""

weekly_view_sql = """
CREATE OR REPLACE VIEW vw_weekly_forecast_summary AS

SELECT
    week_start,
    COUNT(DISTINCT product_key) AS products,
    SUM(forecast_units) AS total_forecast_units,
    model_name

FROM demand_forecasts

GROUP BY
    week_start,
    model_name;
"""

inventory_view_sql = """
CREATE OR REPLACE VIEW vw_inventory_recommendations AS

SELECT
    i.product_key,
    p.stock_code,
    p.description,

    i.four_week_forecast_units,
    i.average_weekly_forecast,
    i.historical_weekly_std,
    i.assumed_lead_time_weeks,
    i.estimated_safety_stock,
    i.estimated_reorder_point,
    i.planning_stock_target,

    CASE
        WHEN i.four_week_forecast_units >= 3000
            THEN 'High Demand'

        WHEN i.four_week_forecast_units >= 1500
            THEN 'Medium Demand'

        ELSE 'Lower Demand'

    END AS demand_priority

FROM inventory_recommendations i

JOIN dim_product p
    ON i.product_key = p.product_key;
"""

# ==================================================
# 8. LOAD DATABASE
# ==================================================

engine = get_engine()

with engine.begin() as connection:

    print("\nCreating database tables...")

    for statement in [
        create_forecasts_sql,
        create_inventory_sql,
        create_metrics_sql
    ]:
        connection.execute(text(statement))

    # Replace only the generated forecast tables

    connection.execute(text("""
        TRUNCATE TABLE
            demand_forecasts,
            inventory_recommendations,
            forecast_model_metrics;
    """))

    print("Loading demand forecasts...")

    connection.execute(
        text(insert_forecasts_sql),
        forecast_records
    )

    print("Loading inventory recommendations...")

    connection.execute(
        text(insert_inventory_sql),
        inventory_records
    )

    print("Loading model evaluation metrics...")

    connection.execute(
        text(insert_metrics_sql),
        metric_records
    )

    print("Creating dashboard views...")

    for statement in [
        forecast_view_sql,
        weekly_view_sql,
        inventory_view_sql
    ]:
        connection.execute(text(statement))

    connection.execute(text("""
        CREATE INDEX IF NOT EXISTS
            idx_forecast_week
        ON demand_forecasts(week_start);
    """))

    # ==============================================
    # 9. DATABASE VALIDATION
    # ==============================================

    result = connection.execute(text("""
        SELECT
            COUNT(*) AS forecast_records,

            COUNT(DISTINCT product_key)
                AS products,

            COUNT(DISTINCT week_start)
                AS forecast_weeks,

            SUM(forecast_units)
                AS total_forecast_units,

            MIN(week_start)
                AS forecast_start,

            MAX(week_start)
                AS forecast_end_week_start

        FROM demand_forecasts;
    """)).mappings().one()

    inventory_result = connection.execute(text("""
        SELECT
            COUNT(*) AS inventory_records,

            SUM(four_week_forecast_units)
                AS total_forecast_units,

            SUM(estimated_safety_stock)
                AS total_safety_stock,

            SUM(planning_stock_target)
                AS total_planning_stock

        FROM inventory_recommendations;
    """)).mappings().one()

    metric_result = connection.execute(text("""
        SELECT
            COUNT(*) AS evaluated_models,

            COUNT(*) FILTER (
                WHERE is_selected = TRUE
            ) AS selected_models

        FROM forecast_model_metrics;
    """)).mappings().one()

    assert result["forecast_records"] == 200
    assert result["products"] == 50
    assert result["forecast_weeks"] == 4
    assert result["total_forecast_units"] == 89062

    assert inventory_result[
        "inventory_records"
    ] == 50

    assert inventory_result[
        "total_forecast_units"
    ] == result["total_forecast_units"]

    assert metric_result["evaluated_models"] == 3
    assert metric_result["selected_models"] == 1

    mismatch_count = connection.execute(text("""
        WITH forecast_totals AS (
            SELECT
                product_key,
                SUM(forecast_units) AS total_units
            FROM demand_forecasts
            GROUP BY product_key
        )
        SELECT COUNT(*)
        FROM forecast_totals f
        FULL JOIN inventory_recommendations i
            ON f.product_key = i.product_key
        WHERE f.total_units IS DISTINCT FROM
              i.four_week_forecast_units;
    """)).scalar_one()

    assert mismatch_count == 0

    selected_db_model = connection.execute(text("""
        SELECT model
        FROM forecast_model_metrics
        WHERE is_selected = TRUE;
    """)).scalar_one()

    assert selected_db_model == selected_model

    weekly_summary = pd.read_sql(
        text("""
            SELECT *
            FROM vw_weekly_forecast_summary
            ORDER BY week_start;
        """),
        connection
    )

    priority_summary = pd.read_sql(
        text("""
            SELECT
                demand_priority,
                COUNT(*) AS products,
                SUM(four_week_forecast_units)
                    AS forecast_units
            FROM vw_inventory_recommendations
            GROUP BY demand_priority
            ORDER BY forecast_units DESC;
        """),
        connection
    )

    model_summary = pd.read_sql(
        text("""
            SELECT *
            FROM forecast_model_metrics
            ORDER BY wape_pct;
        """),
        connection
    )

engine.dispose()

# ==================================================
# 10. EXPORT DATABASE VALIDATION REPORT
# ==================================================

integration_report = {
    "forecast_records": int(
        result["forecast_records"]
    ),
    "products": int(result["products"]),
    "forecast_weeks": int(
        result["forecast_weeks"]
    ),
    "total_forecast_units": int(
        result["total_forecast_units"]
    ),
    "inventory_records": int(
        inventory_result["inventory_records"]
    ),
    "total_safety_stock": int(
        inventory_result["total_safety_stock"]
    ),
    "total_planning_stock": int(
        inventory_result["total_planning_stock"]
    ),
    "evaluated_models": int(
        metric_result["evaluated_models"]
    ),
    "selected_model": selected_db_model,
    "product_forecast_mismatches": mismatch_count,
    "database_tables": [
        "demand_forecasts",
        "inventory_recommendations",
        "forecast_model_metrics"
    ],
    "database_views": [
        "vw_demand_forecasts",
        "vw_weekly_forecast_summary",
        "vw_inventory_recommendations"
    ],
    "validation_status": "PASSED"
}

with open(
    REPORT_DIR / "forecast_integration_report.json",
    "w",
    encoding="utf-8"
) as file:
    json.dump(integration_report, file, indent=4)

report["database_validation"] = "PASSED"

with open(
    report_path,
    "w",
    encoding="utf-8"
) as file:
    json.dump(report, file, indent=4)

# ==================================================
# 11. FINAL OUTPUT
# ==================================================

print("\nWeekly forecast summary:")

print(weekly_summary.to_string(index=False))

print("\nInventory demand priority:")

print(priority_summary.to_string(index=False))

print("\nModel performance comparison:")

print(model_summary.to_string(index=False))

print("\n" + "=" * 65)
print("FINAL FORECAST INTEGRATION REPORT")
print("=" * 65)

print(json.dumps(integration_report, indent=4))

print("\nDatabase validation: PASSED")
print("Forecast integration: COMPLETED")
print("Inventory integration: COMPLETED")
