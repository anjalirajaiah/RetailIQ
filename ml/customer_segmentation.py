
import os

# Limit CPU thread usage for resource efficiency
os.environ["OMP_NUM_THREADS"] = "2"
os.environ["MKL_NUM_THREADS"] = "2"
os.environ["OPENBLAS_NUM_THREADS"] = "2"

import sys
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import joblib

from sqlalchemy import text
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import silhouette_score
from sklearn.decomposition import PCA
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer


# ==================================================
# 1. PROJECT CONFIGURATION
# ==================================================

START_TIME = time.time()

BASE_DIR = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(BASE_DIR / "pipelines"))

from db_config import get_engine

MODEL_DIR = BASE_DIR / "models"
REPORT_DIR = BASE_DIR / "reports" / "ml"
CHART_DIR = BASE_DIR / "reports" / "charts" / "ml"

for directory in [MODEL_DIR, REPORT_DIR, CHART_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

RANDOM_STATE = 42

FEATURES = [
    "recency",
    "frequency",
    "monetary"
]

print("=" * 65)
print("RetailIQ - ML Customer Segmentation")
print("=" * 65)


# ==================================================
# 2. EXTRACT RFM DATA FROM POSTGRESQL
# ==================================================

engine = get_engine()

query = """
SELECT
    customer_key,
    customer_id,
    recency,
    frequency,
    monetary,
    customer_segment
FROM vw_customer_segments
ORDER BY customer_key;
"""

with engine.connect() as connection:
    df = pd.read_sql(text(query), connection)

engine.dispose()

df = df.rename(
    columns={
        "customer_segment": "rfm_segment"
    }
)

print("\nOriginal customer records:", len(df))

for column in FEATURES:
    df[column] = pd.to_numeric(
        df[column],
        errors="coerce"
    )


# ==================================================
# 3. DATA VALIDATION
# ==================================================

valid_mask = (
    df[FEATURES].notna().all(axis=1)
    & np.isfinite(df[FEATURES]).all(axis=1)
    & (df["recency"] >= 0)
    & (df["frequency"] > 0)
    & (df["monetary"] > 0)
    & df["customer_id"].notna()
)

invalid_records = int((~valid_mask).sum())

df = df.loc[valid_mask].copy()

df = df.reset_index(drop=True)

assert df["customer_key"].is_unique
assert df["customer_id"].is_unique
assert len(df) == 5878, "Unexpected customer count"

print("Valid customers:", len(df))
print("Invalid records:", invalid_records)

print("\nRFM descriptive statistics:")

print(
    df[FEATURES]
    .describe()
    .round(2)
    .to_string()
)


# ==================================================
# 4. FEATURE PREPROCESSING
# ==================================================

X = df[FEATURES].astype(float)

preprocessor = Pipeline([
    (
        "log_transform",
        FunctionTransformer(
            np.log1p,
            validate=True
        )
    ),
    (
        "scaler",
        StandardScaler()
    )
])

X_scaled = preprocessor.fit_transform(X)

assert np.isfinite(X_scaled).all()

print("\nFeature preprocessing completed.")
print("Transformed feature shape:", X_scaled.shape)


# ==================================================
# 5. EVALUATE DIFFERENT CLUSTER COUNTS
# ==================================================

evaluation_results = []

print("\nEvaluating K-Means models:")

for k in range(2, 11):

    model = KMeans(
        n_clusters=k,
        random_state=RANDOM_STATE,
        n_init=10,
        max_iter=300
    )

    labels = model.fit_predict(X_scaled)

    score = silhouette_score(
        X_scaled,
        labels,
        sample_size=min(3000, len(df)),
        random_state=RANDOM_STATE
    )

    evaluation_results.append({
        "k": k,
        "inertia": float(model.inertia_),
        "silhouette_score": float(score)
    })

    print(
        f"K={k:2d} | "
        f"Inertia={model.inertia_:10.2f} | "
        f"Silhouette={score:.4f}"
    )

evaluation_df = pd.DataFrame(evaluation_results)

evaluation_df.to_csv(
    REPORT_DIR / "cluster_evaluation.csv",
    index=False
)

best_row = evaluation_df.loc[
    evaluation_df["silhouette_score"].idxmax()
]

best_k = int(best_row["k"])

best_score = float(
    best_row["silhouette_score"]
)

print("\nSelected cluster count:", best_k)
print("Best silhouette score:", round(best_score, 4))


# ==================================================
# 6. ELBOW AND SILHOUETTE CHARTS
# ==================================================

fig, ax = plt.subplots(figsize=(9, 5))

ax.plot(
    evaluation_df["k"],
    evaluation_df["inertia"],
    marker="o",
    color="#0D9488"
)

ax.set_title("RetailIQ - K-Means Elbow Analysis")
ax.set_xlabel("Number of Clusters")
ax.set_ylabel("Inertia")
ax.set_xticks(evaluation_df["k"])
ax.grid(alpha=0.2)

fig.tight_layout()

fig.savefig(
    CHART_DIR / "elbow_analysis.png",
    dpi=150
)

plt.close(fig)


fig, ax = plt.subplots(figsize=(9, 5))

ax.plot(
    evaluation_df["k"],
    evaluation_df["silhouette_score"],
    marker="o",
    color="#2563EB"
)

ax.axvline(
    best_k,
    color="#DC2626",
    linestyle="--",
    label=f"Selected K = {best_k}"
)

ax.set_title("RetailIQ - Silhouette Analysis")
ax.set_xlabel("Number of Clusters")
ax.set_ylabel("Silhouette Score")
ax.set_xticks(evaluation_df["k"])
ax.legend()
ax.grid(alpha=0.2)

fig.tight_layout()

fig.savefig(
    CHART_DIR / "silhouette_analysis.png",
    dpi=150
)

plt.close(fig)


# ==================================================
# 7. TRAIN FINAL K-MEANS MODEL
# ==================================================

final_model = KMeans(
    n_clusters=best_k,
    random_state=RANDOM_STATE,
    n_init=10,
    max_iter=300
)

df["cluster"] = final_model.fit_predict(X_scaled)

print("\nFinal K-Means model trained.")


# ==================================================
# 8. CLUSTER PROFILING
# ==================================================

cluster_summary = (
    df.groupby("cluster")
    .agg(
        customers=("customer_key", "count"),
        average_recency=("recency", "mean"),
        median_recency=("recency", "median"),
        average_frequency=("frequency", "mean"),
        median_frequency=("frequency", "median"),
        average_monetary=("monetary", "mean"),
        median_monetary=("monetary", "median"),
        total_revenue=("monetary", "sum")
    )
    .reset_index()
)

cluster_summary["customer_share_pct"] = (
    cluster_summary["customers"]
    / len(df)
    * 100
)

cluster_summary["revenue_share_pct"] = (
    cluster_summary["total_revenue"]
    / df["monetary"].sum()
    * 100
)

# Neutral labels until actual profiles are interpreted

cluster_summary["ml_segment"] = (
    "Cluster "
    + cluster_summary["cluster"].astype(str)
)

segment_mapping = dict(
    zip(
        cluster_summary["cluster"],
        cluster_summary["ml_segment"]
    )
)

df["ml_segment"] = df["cluster"].map(
    segment_mapping
)

print("\nCluster profiles:")

print(
    cluster_summary.round(2).to_string(
        index=False
    )
)


# ==================================================
# 9. PCA CLUSTER VISUALIZATION
# ==================================================

pca = PCA(n_components=2)

coordinates = pca.fit_transform(X_scaled)

df["pca_1"] = coordinates[:, 0]
df["pca_2"] = coordinates[:, 1]

fig, ax = plt.subplots(figsize=(10, 7))

for cluster_id in sorted(df["cluster"].unique()):

    subset = df[df["cluster"] == cluster_id]

    ax.scatter(
        subset["pca_1"],
        subset["pca_2"],
        s=12,
        alpha=0.55,
        label=f"Cluster {cluster_id}"
    )

ax.set_title("RetailIQ - ML Customer Segments")
ax.set_xlabel("Principal Component 1")
ax.set_ylabel("Principal Component 2")
ax.legend()
ax.grid(alpha=0.15)

fig.tight_layout()

fig.savefig(
    CHART_DIR / "customer_clusters_pca.png",
    dpi=150
)

plt.close(fig)


# ==================================================
# 10. CLUSTER DISTRIBUTION CHART
# ==================================================

fig, ax = plt.subplots(figsize=(9, 5))

bars = ax.bar(
    cluster_summary["ml_segment"],
    cluster_summary["customers"],
    color="#0D9488"
)

ax.bar_label(bars, padding=3)

ax.set_title("RetailIQ - Customer Cluster Distribution")
ax.set_ylabel("Customers")
ax.set_xlabel("ML Segment")

fig.tight_layout()

fig.savefig(
    CHART_DIR / "cluster_distribution.png",
    dpi=150
)

plt.close(fig)


# ==================================================
# 11. COMPARE RFM AND ML SEGMENTS
# ==================================================

comparison = pd.crosstab(
    df["rfm_segment"],
    df["ml_segment"],
    margins=True
)

comparison.to_csv(
    REPORT_DIR / "rfm_ml_comparison.csv"
)

print("\nRFM vs ML segmentation:")

print(comparison.to_string())


# ==================================================
# 12. SAVE MODEL ARTIFACTS
# ==================================================

model_pipeline = Pipeline([
    ("preprocessor", preprocessor),
    ("kmeans", final_model)
])

joblib.dump(
    model_pipeline,
    MODEL_DIR / "customer_segmentation.joblib"
)

joblib.dump(
    pca,
    MODEL_DIR / "customer_pca.joblib"
)

joblib.dump(
    segment_mapping,
    MODEL_DIR / "customer_segment_mapping.joblib"
)


# ==================================================
# 13. FINAL VALIDATION
# ==================================================

total_customers = len(df)

classified_customers = int(
    cluster_summary["customers"].sum()
)

total_revenue = float(df["monetary"].sum())

classified_revenue = float(
    cluster_summary["total_revenue"].sum()
)

assert total_customers == classified_customers

assert df["cluster"].notna().all()

assert df["cluster"].nunique() == best_k

assert np.isclose(
    total_revenue,
    classified_revenue,
    atol=0.01,
    rtol=0
)

assert np.isclose(
    total_revenue,
    17374804.25,
    atol=0.01,
    rtol=0
)

assert np.isclose(
    cluster_summary["customer_share_pct"].sum(),
    100
)

assert np.isclose(
    cluster_summary["revenue_share_pct"].sum(),
    100
)

assert np.array_equal(
    model_pipeline.predict(X),
    df["cluster"].to_numpy()
)


# ==================================================
# 14. EXPORT RESULTS
# ==================================================

df.to_csv(
    REPORT_DIR / "customer_ml_segments.csv",
    index=False
)

cluster_summary.round(4).to_csv(
    REPORT_DIR / "cluster_profiles.csv",
    index=False
)

report = {
    "algorithm": "K-Means",
    "features": FEATURES,
    "preprocessing": [
        "Log1p transformation",
        "StandardScaler"
    ],
    "total_customers": total_customers,
    "invalid_records": invalid_records,
    "classified_customers": classified_customers,
    "selected_clusters": best_k,
    "silhouette_score": round(best_score, 6),
    "silhouette_sample_size": min(3000, len(df)),
    "total_historical_revenue": round(total_revenue, 2),
    "classified_revenue": round(classified_revenue, 2),
    "pca_explained_variance_pct": round(
        float(
            pca.explained_variance_ratio_.sum()
            * 100
        ),
        2
    ),
    "random_state": RANDOM_STATE,
    "execution_seconds": round(
        time.time() - START_TIME,
        2
    ),
    "validation_status": "PASSED"
}

with open(
    REPORT_DIR / "customer_segmentation_report.json",
    "w",
    encoding="utf-8"
) as file:
    json.dump(report, file, indent=4)

print("\n" + "=" * 65)
print("FINAL CUSTOMER SEGMENTATION REPORT")
print("=" * 65)

print(json.dumps(report, indent=4))

print("\nModel artifacts saved successfully.")
print("Customer segmentation completed.")
