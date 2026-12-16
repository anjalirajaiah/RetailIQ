
import sys
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import joblib
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from sqlalchemy import text
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error
from sklearn.metrics import mean_squared_error

# ==================================================
# 1. CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(BASE_DIR / "pipelines"))

from db_config import get_engine

REPORT_DIR = BASE_DIR / "reports" / "ml"
MODEL_DIR = BASE_DIR / "models"
CHART_DIR = REPORT_DIR / "charts"

for directory in [REPORT_DIR, MODEL_DIR, CHART_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

TOP_PRODUCTS = 50
TEST_WEEKS = 8
FORECAST_WEEKS = 4
RANDOM_STATE = 42

start_time = time.time()

print("=" * 65)
print("RetailIQ - ML Demand Forecasting")
print("=" * 65)

# ==================================================
# 2. EXTRACT WEEKLY SALES
# ==================================================

engine = get_engine()

query = """
WITH bounds AS (
    SELECT
        MIN(invoice_date)::date AS first_date,
        MAX(invoice_date)::date AS last_date
    FROM fact_sales
),
weekly_sales AS (
    SELECT
        DATE_TRUNC('week', f.invoice_date)::date
            AS week_start,

        p.product_key,
        p.stock_code,
        p.description,

        SUM(f.quantity) AS units_sold

    FROM fact_sales f

    JOIN dim_product p
        ON f.product_key = p.product_key

    CROSS JOIN bounds b

    WHERE p.stock_category = 'Merchandise Candidate'

      AND DATE_TRUNC('week', f.invoice_date)::date
          >= b.first_date

      AND DATE_TRUNC('week', f.invoice_date)::date + 6
          <= b.last_date

    GROUP BY 1, 2, 3, 4
)
SELECT *
FROM weekly_sales
ORDER BY week_start, product_key;
"""

with engine.connect() as connection:
    raw = pd.read_sql(text(query), connection)

engine.dispose()

raw["week_start"] = pd.to_datetime(
    raw["week_start"]
)

raw["units_sold"] = raw["units_sold"].astype(float)

assert not raw.empty
assert (raw["units_sold"] >= 0).all()

first_week = raw["week_start"].min()
last_week = raw["week_start"].max()

all_weeks = pd.date_range(
    first_week,
    last_week,
    freq="W-MON"
)

test_start = all_weeks[-TEST_WEEKS]

print("\nWeekly source records:", len(raw))
print("First complete week:", first_week.date())
print("Last complete week:", last_week.date())
print("Total complete weeks:", len(all_weeks))
print("Validation starts:", test_start.date())

# ==================================================
# 3. SELECT TOP PRODUCTS USING TRAINING DATA ONLY
# ==================================================

training_raw = raw[
    raw["week_start"] < test_start
]

top_keys = (
    training_raw
    .groupby("product_key")["units_sold"]
    .sum()
    .sort_values(ascending=False)
    .head(TOP_PRODUCTS)
    .index
    .tolist()
)

assert len(top_keys) == TOP_PRODUCTS

product_info = (
    raw[raw["product_key"].isin(top_keys)]
    [["product_key", "stock_code", "description"]]
    .drop_duplicates("product_key")
    .set_index("product_key")
)

weekly = (
    raw[raw["product_key"].isin(top_keys)]
    .pivot_table(
        index="week_start",
        columns="product_key",
        values="units_sold",
        aggfunc="sum"
    )
    .reindex(
        index=all_weeks,
        columns=top_keys
    )
    .fillna(0)
    .astype(float)
)

weekly.index.name = "week_start"

print("\nSelected products:", len(top_keys))
print("Weekly demand matrix:", weekly.shape)

# ==================================================
# 4. FEATURE ENGINEERING
# ==================================================

FEATURES = [
    "lag_1",
    "lag_2",
    "lag_4",
    "lag_8",
    "rolling_mean_4",
    "rolling_mean_8",
    "rolling_std_4",
    "month",
    "week_sin",
    "week_cos"
]

PRODUCT_FEATURES = [
    f"product_{key}" for key in top_keys
]

ALL_FEATURES = FEATURES + PRODUCT_FEATURES


def make_features(history, date, product_key):

    values = np.asarray(history, dtype=float)

    week_number = int(date.isocalendar().week)

    features = {
        "lag_1": values[-1],
        "lag_2": values[-2],
        "lag_4": values[-4],
        "lag_8": values[-8],
        "rolling_mean_4": values[-4:].mean(),
        "rolling_mean_8": values[-8:].mean(),
        "rolling_std_4": values[-4:].std(),
        "month": date.month,
        "week_sin": np.sin(
            2 * np.pi * week_number / 52.18
        ),
        "week_cos": np.cos(
            2 * np.pi * week_number / 52.18
        )
    }

    for key in top_keys:
        features[f"product_{key}"] = int(
            key == product_key
        )

    return features


def build_training_data(matrix):

    records = []

    for key in top_keys:

        series = matrix[key].to_numpy()

        for i in range(8, len(series)):

            row = make_features(
                series[:i],
                matrix.index[i],
                key
            )

            row["target"] = series[i]

            records.append(row)

    dataset = pd.DataFrame(records)

    return (
        dataset[ALL_FEATURES],
        dataset["target"]
    )


train_matrix = weekly.loc[
    weekly.index < test_start
]

X_train, y_train = build_training_data(
    train_matrix
)

print("\nTraining feature shape:", X_train.shape)

# ==================================================
# 5. TRAIN RANDOM FOREST
# ==================================================

def create_model():

    return RandomForestRegressor(
        n_estimators=100,
        max_depth=12,
        min_samples_leaf=3,
        max_features=0.8,
        random_state=RANDOM_STATE,
        n_jobs=2
    )


model = create_model()

model.fit(X_train, y_train)

print("Random Forest training completed.")

# ==================================================
# 6. RECURSIVE MULTI-WEEK FORECAST FUNCTION
# ==================================================

def forecast_block(
    history_matrix,
    future_dates,
    method,
    trained_model=None
):

    histories = {
        key: history_matrix[key].tolist()
        for key in top_keys
    }

    results = []

    for date in future_dates:

        if method == "Random Forest":

            rows = [
                make_features(
                    histories[key],
                    date,
                    key
                )
                for key in top_keys
            ]

            feature_frame = pd.DataFrame(
                rows,
                columns=ALL_FEATURES
            )

            predictions = trained_model.predict(
                feature_frame
            )

        elif method == "Naive":

            predictions = [
                histories[key][-1]
                for key in top_keys
            ]

        elif method == "Moving Average":

            predictions = [
                np.mean(histories[key][-4:])
                for key in top_keys
            ]

        else:
            raise ValueError(
                f"Unknown model: {method}"
            )

        predictions = np.maximum(
            0,
            np.asarray(predictions)
        )

        for key, prediction in zip(
            top_keys,
            predictions
        ):

            prediction = float(prediction)

            results.append({
                "week_start": date,
                "product_key": key,
                "predicted_units": prediction
            })

            histories[key].append(prediction)

    return pd.DataFrame(results)


# ==================================================
# 7. TIME-BASED MODEL VALIDATION
# ==================================================

methods = [
    "Naive",
    "Moving Average",
    "Random Forest"
]

test_dates = weekly.index[-TEST_WEEKS:]

validation_results = []

print("\nEvaluating forecasting models:")

# Evaluate two consecutive four-week forecast blocks.
# Each block uses only history available at its start.

for method in methods:

    for offset in range(
        0,
        TEST_WEEKS,
        FORECAST_WEEKS
    ):

        block_dates = test_dates[
            offset:offset + FORECAST_WEEKS
        ]

        history = weekly.loc[
            weekly.index < block_dates[0]
        ]

        predictions = forecast_block(
            history,
            block_dates,
            method,
            model
        )

        predictions["actual_units"] = [
            weekly.loc[date, key]
            for date, key in zip(
                predictions["week_start"],
                predictions["product_key"]
            )
        ]

        predictions["model"] = method

        validation_results.append(predictions)


validation = pd.concat(
    validation_results,
    ignore_index=True
)

# ==================================================
# 8. EVALUATION METRICS
# ==================================================

metrics = []

for method in methods:

    subset = validation[
        validation["model"] == method
    ]

    actual = subset["actual_units"]
    predicted = subset["predicted_units"]

    mae = mean_absolute_error(
        actual,
        predicted
    )

    rmse = np.sqrt(
        mean_squared_error(actual, predicted)
    )

    absolute_error = np.abs(
        actual - predicted
    ).sum()

    wape = (
        absolute_error / actual.abs().sum() * 100
        if actual.abs().sum() > 0
        else np.nan
    )

    metrics.append({
        "model": method,
        "mae": round(float(mae), 4),
        "rmse": round(float(rmse), 4),
        "wape_pct": round(float(wape), 4)
    })

    print(
        f"{method:16s} | "
        f"MAE={mae:10.2f} | "
        f"RMSE={rmse:10.2f} | "
        f"WAPE={wape:7.2f}%"
    )


metrics_df = (
    pd.DataFrame(metrics)
    .sort_values("wape_pct")
    .reset_index(drop=True)
)

best_method = metrics_df.loc[0, "model"]

print("\nSelected forecasting model:", best_method)

# ==================================================
# 9. RETRAIN ML MODEL ON ALL COMPLETE WEEKS
# ==================================================

X_full, y_full = build_training_data(weekly)

final_model = create_model()

final_model.fit(X_full, y_full)

print("Final Random Forest model trained.")

# ==================================================
# 10. GENERATE NEXT FOUR WEEKS FORECAST
# ==================================================

future_dates = pd.date_range(
    last_week + pd.Timedelta(weeks=1),
    periods=FORECAST_WEEKS,
    freq="W-MON"
)

forecast = forecast_block(
    weekly,
    future_dates,
    best_method,
    final_model
)

forecast["forecast_units"] = (
    forecast["predicted_units"]
    .round()
    .astype(int)
)

forecast = forecast.drop(
    columns=["predicted_units"]
)

forecast = forecast.merge(
    product_info.reset_index(),
    on="product_key",
    how="left",
    validate="many_to_one"
)

forecast["model_name"] = best_method

forecast["training_end_date"] = (
    last_week + pd.Timedelta(days=6)
)

forecast = forecast[
    [
        "product_key",
        "stock_code",
        "description",
        "week_start",
        "forecast_units",
        "model_name",
        "training_end_date"
    ]
]

# ==================================================
# 11. INVENTORY PLANNING ESTIMATES
# ==================================================

inventory = (
    forecast
    .groupby("product_key", as_index=False)
    ["forecast_units"]
    .sum()
    .rename(columns={
        "forecast_units":
            "four_week_forecast_units"
    })
)

inventory = inventory.merge(
    product_info.reset_index(),
    on="product_key",
    how="left"
)

inventory["average_weekly_forecast"] = (
    inventory["four_week_forecast_units"] / 4
).round(2)

inventory["historical_weekly_std"] = (
    inventory["product_key"]
    .map(weekly.tail(8).std(ddof=0))
    .round(2)
)

# Illustrative assumptions:
# Lead time: 2 weeks
# Service-level factor: 1.65

LEAD_TIME_WEEKS = 2
SERVICE_FACTOR = 1.65

inventory["assumed_lead_time_weeks"] = (
    LEAD_TIME_WEEKS
)

inventory["estimated_safety_stock"] = np.ceil(
    SERVICE_FACTOR
    * inventory["historical_weekly_std"]
    * np.sqrt(LEAD_TIME_WEEKS)
).astype(int)

inventory["estimated_reorder_point"] = np.ceil(
    inventory["average_weekly_forecast"]
    * LEAD_TIME_WEEKS
    + inventory["estimated_safety_stock"]
).astype(int)

inventory["planning_stock_target"] = (
    inventory["four_week_forecast_units"]
    + inventory["estimated_safety_stock"]
)

inventory = inventory.sort_values(
    "four_week_forecast_units",
    ascending=False
)

# ==================================================
# 12. VALIDATION
# ==================================================

assert len(forecast) == (
    TOP_PRODUCTS * FORECAST_WEEKS
)

assert forecast["product_key"].nunique() == (
    TOP_PRODUCTS
)

assert forecast["week_start"].nunique() == (
    FORECAST_WEEKS
)

assert not forecast.duplicated(
    ["product_key", "week_start"]
).any()

assert (forecast["forecast_units"] >= 0).all()

assert forecast["week_start"].min() > last_week

assert forecast["description"].notna().all()

assert len(inventory) == TOP_PRODUCTS

assert len(validation) == (
    len(methods) * TOP_PRODUCTS * TEST_WEEKS
)

assert np.isfinite(
    metrics_df[["mae", "rmse", "wape_pct"]]
    .to_numpy()
).all()

# ==================================================
# 13. SAVE FORECASTING ARTIFACTS
# ==================================================

metrics_df.to_csv(
    REPORT_DIR / "forecast_model_metrics.csv",
    index=False
)

validation.to_csv(
    REPORT_DIR / "forecast_validation.csv",
    index=False
)

forecast.to_csv(
    REPORT_DIR / "demand_forecasts.csv",
    index=False
)

inventory.to_csv(
    REPORT_DIR / "inventory_recommendations.csv",
    index=False
)

weekly.to_csv(
    REPORT_DIR / "weekly_product_demand.csv"
)

joblib.dump(
    final_model,
    MODEL_DIR / "demand_forecast_model.joblib"
)

joblib.dump(
    {
        "features": ALL_FEATURES,
        "product_keys": top_keys,
        "selected_model": best_method,
        "forecast_weeks": FORECAST_WEEKS,
        "last_training_week": str(last_week.date())
    },
    MODEL_DIR / "forecast_metadata.joblib"
)

# ==================================================
# 14. MODEL COMPARISON CHART
# ==================================================

fig, ax = plt.subplots(figsize=(9, 5))

bars = ax.bar(
    metrics_df["model"],
    metrics_df["wape_pct"],
    color=["#0D9488", "#2563EB", "#94A3B8"]
)

ax.bar_label(
    bars,
    fmt="%.2f%%",
    padding=4
)

ax.set_title("Forecasting Model Comparison")
ax.set_ylabel("WAPE (%) - Lower is better")
ax.set_ylim(
    0,
    metrics_df["wape_pct"].max() * 1.2
)

fig.tight_layout()

fig.savefig(
    CHART_DIR / "forecast_model_comparison.png",
    dpi=150
)

plt.close(fig)

# ==================================================
# 15. ACTUAL VS PREDICTED CHART
# ==================================================

best_validation = validation[
    validation["model"] == best_method
]

comparison = (
    best_validation
    .groupby("week_start")[
        ["actual_units", "predicted_units"]
    ]
    .sum()
)

fig, ax = plt.subplots(figsize=(11, 5))

ax.plot(
    comparison.index,
    comparison["actual_units"],
    marker="o",
    label="Actual",
    color="#0D9488"
)

ax.plot(
    comparison.index,
    comparison["predicted_units"],
    marker="o",
    linestyle="--",
    label="Predicted",
    color="#2563EB"
)

ax.set_title(
    f"Actual vs Predicted Demand - {best_method}"
)

ax.set_ylabel("Units")
ax.legend()

fig.autofmt_xdate()
fig.tight_layout()

fig.savefig(
    CHART_DIR / "actual_vs_predicted.png",
    dpi=150
)

plt.close(fig)

# ==================================================
# 16. FUTURE DEMAND FORECAST CHART
# ==================================================

historical_total = weekly.sum(axis=1).tail(16)

forecast_total = (
    forecast
    .groupby("week_start")["forecast_units"]
    .sum()
)

fig, ax = plt.subplots(figsize=(12, 5))

ax.plot(
    historical_total.index,
    historical_total.values,
    label="Historical demand",
    color="#0D9488",
    marker="o"
)

ax.plot(
    forecast_total.index,
    forecast_total.values,
    label="Forecast demand",
    color="#D97706",
    marker="o",
    linestyle="--"
)

ax.axvline(
    last_week,
    color="#94A3B8",
    linestyle=":"
)

ax.set_title(
    "RetailIQ - Four Week Demand Forecast"
)

ax.set_ylabel("Units across selected products")
ax.legend()

fig.autofmt_xdate()
fig.tight_layout()

fig.savefig(
    CHART_DIR / "future_demand_forecast.png",
    dpi=150
)

plt.close(fig)

# ==================================================
# 17. FEATURE IMPORTANCE CHART
# ==================================================

importance = (
    pd.DataFrame({
        "feature": ALL_FEATURES,
        "importance": final_model.feature_importances_
    })
    .sort_values("importance", ascending=False)
)

importance.to_csv(
    REPORT_DIR / "forecast_feature_importance.csv",
    index=False
)

top_importance = importance.head(12).sort_values(
    "importance"
)

fig, ax = plt.subplots(figsize=(9, 6))

ax.barh(
    top_importance["feature"],
    top_importance["importance"],
    color="#0D9488"
)

ax.set_title("Random Forest Feature Importance")

fig.tight_layout()

fig.savefig(
    CHART_DIR / "forecast_feature_importance.png",
    dpi=150
)

plt.close(fig)

# ==================================================
# 18. FINAL REPORT
# ==================================================

report = {
    "forecast_granularity": "Weekly",
    "products_forecasted": TOP_PRODUCTS,
    "complete_historical_weeks": len(all_weeks),
    "training_weeks": len(train_matrix),
    "validation_weeks": TEST_WEEKS,
    "forecast_horizon_weeks": FORECAST_WEEKS,
    "validation_method":
        "Two chronological four-week forecast blocks",
    "first_complete_week": str(first_week.date()),
    "last_complete_week": str(last_week.date()),
    "forecast_start": str(future_dates.min().date()),
    "forecast_end_week_start":
        str(future_dates.max().date()),
    "selected_model": best_method,
    "model_metrics": metrics_df.to_dict(
        orient="records"
    ),
    "forecast_records": len(forecast),
    "total_forecast_units": int(
        forecast["forecast_units"].sum()
    ),
    "inventory_recommendations": len(inventory),
    "assumed_lead_time_weeks": LEAD_TIME_WEEKS,
    "assumed_service_factor": SERVICE_FACTOR,
    "random_state": RANDOM_STATE,
    "execution_seconds": round(
        time.time() - start_time,
        2
    ),
    "validation_status": "PASSED"
}

with open(
    REPORT_DIR / "demand_forecasting_report.json",
    "w",
    encoding="utf-8"
) as file:

    json.dump(report, file, indent=4)

print("\nTop 10 inventory planning recommendations:")

print(
    inventory[
        [
            "stock_code",
            "description",
            "four_week_forecast_units",
            "estimated_safety_stock",
            "estimated_reorder_point",
            "planning_stock_target"
        ]
    ].head(10).to_string(index=False)
)

print("\n" + "=" * 65)
print("FINAL DEMAND FORECASTING REPORT")
print("=" * 65)

print(json.dumps(report, indent=4))

print("\nForecasting artifacts saved successfully.")
print("Demand forecasting completed.")
