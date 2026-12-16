
import pandas as pd
from pathlib import Path
import json

# ==========================================
# 1. CONFIGURE PATHS
# ==========================================

BASE_DIR = Path(__file__).resolve().parents[1]

PROCESSED_DIR = BASE_DIR / "data" / "processed"
REPORT_DIR = BASE_DIR / "reports"
ANALYTICS_DIR = REPORT_DIR / "analytics"

ANALYTICS_DIR.mkdir(parents=True, exist_ok=True)

# ==========================================
# 2. LOAD VALID SALES
# ==========================================

print("Loading valid sales dataset...")

df = pd.read_csv(
    PROCESSED_DIR / "valid_sales.csv",
    parse_dates=["invoice_date"],
    dtype={
        "invoice": "string",
        "stock_code": "string",
        "customer_id": "Int64"
    }
)

print(f"Total records: {len(df):,}")

# ==========================================
# 3. INSPECT UNUSUAL STOCK CODES
# ==========================================

# Standard merchandise codes commonly
# begin with five digits, optionally
# followed by letters or other characters.

standard_pattern = df["stock_code"].str.match(
    r"^\d{5}",
    na=False
)

unusual_codes = df.loc[~standard_pattern].copy()

code_summary = (
    unusual_codes.groupby("stock_code")
    .agg(
        description=("description", "first"),
        records=("invoice", "size"),
        revenue=("revenue", "sum"),
        units=("quantity", "sum")
    )
    .reset_index()
    .sort_values("revenue", ascending=False)
)

print("\n--- UNUSUAL STOCK CODES ---")

print(code_summary.to_string(index=False))

code_summary.to_csv(
    ANALYTICS_DIR / "unusual_stock_codes.csv",
    index=False
)


# ==========================================
# 4. PROVISIONAL BUSINESS CLASSIFICATION
# ==========================================

# Known or suspected non-merchandise codes.
# These classifications require review.

non_merchandise_codes = {
    "M": "Manual Charge",
    "DOT": "Postage",
    "POST": "Postage",
    "D": "Discount",
    "BANK CHARGES": "Bank Charges",
    "AMAZONFEE": "Marketplace Fee",
    "CRUK": "Charity Related",
    "C2": "Carriage",
    "S": "Samples",
    "B": "Accounting Adjustment",
    "ADJUST": "Accounting Adjustment",
    "ADJUST2": "Accounting Adjustment",
    "TEST001": "Test Transaction",
    "TEST002": "Test Transaction"
}

df["stock_category"] = "Needs Review"

df.loc[
    standard_pattern,
    "stock_category"
] = "Merchandise Candidate"

for code, category in non_merchandise_codes.items():

    df.loc[
        df["stock_code"] == code,
        "stock_category"
    ] = category


# Identify gift vouchers

gift_voucher_mask = df["stock_code"].str.startswith(
    "GIFT_", na=False
)

df.loc[
    gift_voucher_mask,
    "stock_category"
] = "Gift Voucher"


# Identify additional physical products
# based on the reviewed descriptions

additional_merchandise = (
    df["stock_code"].str.startswith("DCGS", na=False)
    | df["stock_code"].isin(["SP1002", "PADS"])
)

df.loc[
    additional_merchandise,
    "stock_category"
] = "Merchandise Candidate"

# ==========================================
# 5. SEPARATE ANALYTICAL DATASETS
# ==========================================

merchandise_sales = df.loc[
    df["stock_category"] == "Merchandise Candidate"
].copy()

non_merchandise_sales = df.loc[
    ~df["stock_category"].isin([
        "Merchandise Candidate",
        "Needs Review"
    ])
].copy()

review_sales = df.loc[
    df["stock_category"] == "Needs Review"
].copy()

# ==========================================
# 6. VALIDATE RECORD COUNTS
# ==========================================

assert (
    len(merchandise_sales)
    + len(non_merchandise_sales)
    + len(review_sales)
    == len(df)
)

# ==========================================
# 7. REVENUE RECONCILIATION
# ==========================================

gross_revenue = df["revenue"].sum()

merchandise_revenue = (
    merchandise_sales["revenue"].sum()
)

non_merchandise_revenue = (
    non_merchandise_sales["revenue"].sum()
)

review_revenue = review_sales["revenue"].sum()

reconciled_revenue = (
    merchandise_revenue
    + non_merchandise_revenue
    + review_revenue
)

assert abs(
    gross_revenue - reconciled_revenue
) < 0.01

# ==========================================
# 8. CATEGORY SUMMARY
# ==========================================

category_summary = (
    df.groupby("stock_category")
    .agg(
        records=("invoice", "size"),
        revenue=("revenue", "sum"),
        stock_codes=("stock_code", "nunique")
    )
    .reset_index()
    .sort_values("revenue", ascending=False)
)

print("\n--- STOCK CATEGORY SUMMARY ---")

print(category_summary.to_string(index=False))

category_summary.to_csv(
    ANALYTICS_DIR / "stock_category_summary.csv",
    index=False
)

# ==========================================
# 9. SAVE CLASSIFIED DATASETS
# ==========================================

df.to_csv(
    PROCESSED_DIR / "classified_sales.csv",
    index=False
)

merchandise_sales.to_csv(
    PROCESSED_DIR / "merchandise_candidates.csv",
    index=False
)

non_merchandise_sales.to_csv(
    PROCESSED_DIR / "non_merchandise_sales.csv",
    index=False
)

review_sales.to_csv(
    PROCESSED_DIR / "stock_codes_needing_review.csv",
    index=False
)

# ==========================================
# 10. GENERATE VALIDATION REPORT
# ==========================================

report = {
    "total_sales_records": len(df),

    "merchandise_candidate_records":
        len(merchandise_sales),

    "non_merchandise_records":
        len(non_merchandise_sales),

    "records_needing_review":
        len(review_sales),

    "gross_revenue":
        round(float(gross_revenue), 2),

    "merchandise_candidate_revenue":
        round(float(merchandise_revenue), 2),

    "non_merchandise_revenue":
        round(float(non_merchandise_revenue), 2),

    "revenue_needing_review":
        round(float(review_revenue), 2),

    "merchandise_candidate_stock_codes":
        int(merchandise_sales["stock_code"].nunique()),

    "stock_codes_needing_review":
        int(review_sales["stock_code"].nunique())
}

with open(
    REPORT_DIR / "business_validation_report.json",
    "w",
    encoding="utf-8"
) as file:

    json.dump(report, file, indent=4)

print("\n--- ZERO REVENUE INVESTIGATION ---")

zero_revenue = df.loc[
    df["revenue"] == 0,
    [
        "invoice",
        "stock_code",
        "description",
        "quantity",
        "unit_price",
        "revenue"
    ]
]

print("Zero revenue records:", len(zero_revenue))

print(zero_revenue.head(20).to_string(index=False))

print("\n--- BUSINESS VALIDATION REPORT ---")

for key, value in report.items():

    print(
        f"{key.replace('_', ' ').title()}: "
        f"{value:,}"
    )

print("\nRevenue reconciliation passed.")
print("Business validation completed successfully!")
