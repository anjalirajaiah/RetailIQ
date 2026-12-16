
import pandas as pd
from pathlib import Path
import json

# ==========================================
# 1. CONFIGURE FILE PATHS
# ==========================================

BASE_DIR = Path(__file__).resolve().parents[1]

RAW_FILE = (
    BASE_DIR / "data" / "raw" / "online_retail_II.xlsx"
)

PROCESSED_DIR = BASE_DIR / "data" / "processed"
REPORT_DIR = BASE_DIR / "reports"

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR.mkdir(parents=True, exist_ok=True)

# ==========================================
# 2. LOAD DATASET
# ==========================================

print("Loading dataset...")

sheets = pd.read_excel(
    RAW_FILE,
    sheet_name=None,
    dtype={
        "Invoice": "string",
        "StockCode": "string"
    }
)

df = pd.concat(sheets.values(), ignore_index=True)

original_rows = len(df)

print(f"Original records: {original_rows:,}")

# ==========================================
# 3. STANDARDIZE COLUMN NAMES
# ==========================================

df.columns = (
    df.columns
    .str.strip()
    .str.lower()
    .str.replace(" ", "_")
)

df = df.rename(
    columns={
        "stockcode": "stock_code",
        "invoicedate": "invoice_date",
        "price": "unit_price"
    }
)

# ==========================================
# 4. IDENTIFY EXACT DUPLICATES
# ==========================================

df["is_duplicate"] = df.duplicated()

duplicate_count = int(df["is_duplicate"].sum())

# Unique identifier for each source record
df["transaction_id"] = range(1, len(df) + 1)

# ==========================================
# 5. STANDARDIZE DATA TYPES
# ==========================================

df["invoice"] = df["invoice"].str.strip().str.upper()

df["stock_code"] = (
    df["stock_code"].str.strip().str.upper()
)

df["description"] = (
    df["description"].astype("string").str.strip()
)

df["country"] = (
    df["country"].astype("string").str.strip()
)

df["customer_id"] = df["customer_id"].astype("Int64")

df["invoice_date"] = pd.to_datetime(
    df["invoice_date"],
    errors="coerce"
)

# ==========================================
# 6. HANDLE MISSING DESCRIPTIONS
# ==========================================

missing_descriptions_before = int(
    df["description"].isna().sum()
)

df["description_was_missing"] = (
    df["description"].isna()
)

# Find the most frequent description
# from positive-price, positive-quantity sales

reference = df.loc[
    df["description"].notna()
    & (df["quantity"] > 0)
    & (df["unit_price"] > 0)
    & ~df["invoice"].str.startswith("C", na=False)
    & ~df["is_duplicate"],
    ["stock_code", "description"]
]

description_counts = (
    reference
    .groupby(["stock_code", "description"])
    .size()
    .reset_index(name="count")
)

description_map = (
    description_counts
    .sort_values(
        ["stock_code", "count", "description"],
        ascending=[True, False, True]
    )
    .drop_duplicates("stock_code")
    .set_index("stock_code")["description"]
)

df["description"] = df["description"].fillna(
    df["stock_code"].map(description_map)
)

missing_descriptions_after = int(
    df["description"].isna().sum()
)

df["description"] = df["description"].fillna(
    "Unknown Product"
)

# ==========================================
# 7. CREATE DATA QUALITY FLAGS
# ==========================================

df["is_cancelled"] = df["invoice"].str.startswith(
    "C", na=False
)

df["is_negative_quantity"] = df["quantity"] < 0

df["is_zero_quantity"] = df["quantity"] == 0

df["is_zero_price"] = df["unit_price"] == 0

df["is_negative_price"] = df["unit_price"] < 0

df["is_customer_missing"] = df["customer_id"].isna()

df["is_invalid_date"] = df["invoice_date"].isna()

# ==========================================
# 8. FEATURE ENGINEERING
# ==========================================

df["line_amount"] = (
    df["quantity"] * df["unit_price"]
).round(2)

df["year"] = df["invoice_date"].dt.year

df["month"] = df["invoice_date"].dt.month

df["month_name"] = df["invoice_date"].dt.month_name()

df["day"] = df["invoice_date"].dt.day

df["day_name"] = df["invoice_date"].dt.day_name()

df["hour"] = df["invoice_date"].dt.hour

df["year_month"] = (
    df["invoice_date"].dt.strftime("%Y-%m")
)

# ==========================================
# 9. CREATE VALID SALES DATASET
# ==========================================

valid_sales_mask = (
    ~df["is_duplicate"]
    & ~df["is_cancelled"]
    & ~df["is_invalid_date"]
    & (df["quantity"] > 0)
    & (df["unit_price"] > 0)
)

valid_sales = df.loc[valid_sales_mask].copy()

valid_sales["revenue"] = valid_sales["line_amount"]

# ==========================================
# 10. CREATE CUSTOMER ANALYTICS DATASET
# ==========================================

customer_sales = valid_sales.loc[
    valid_sales["customer_id"].notna()
].copy()

# ==========================================
# 11. CREATE RETURNS DATASET
# ==========================================

returns = df.loc[
    ~df["is_duplicate"]
    & (
        df["is_cancelled"]
        | df["is_negative_quantity"]
    )
].copy()

# ==========================================
# 12. CREATE EXCEPTIONS DATASET
# ==========================================

exceptions = df.loc[~valid_sales_mask].copy()

# ==========================================
# 13. VALIDATE CLEANED DATA
# ==========================================

assert len(df) == original_rows

assert len(valid_sales) + len(exceptions) == len(df)

assert (valid_sales["quantity"] > 0).all()

assert (valid_sales["unit_price"] > 0).all()

assert not valid_sales["is_cancelled"].any()

assert not valid_sales["is_duplicate"].any()

assert customer_sales["customer_id"].notna().all()

print("Data validation passed.")

# ==========================================
# 14. SAVE PROCESSED DATASETS
# ==========================================

print("Saving processed datasets...")

df.to_csv(
    PROCESSED_DIR / "cleaned_master.csv",
    index=False
)

valid_sales.to_csv(
    PROCESSED_DIR / "valid_sales.csv",
    index=False
)

customer_sales.to_csv(
    PROCESSED_DIR / "customer_sales.csv",
    index=False
)

returns.to_csv(
    PROCESSED_DIR / "returns.csv",
    index=False
)

exceptions.to_csv(
    PROCESSED_DIR / "exceptions.csv",
    index=False
)

# ==========================================
# 15. GENERATE DATA QUALITY REPORT
# ==========================================

report = {
    "original_records": original_rows,

    "master_records": len(df),

    "duplicate_records": duplicate_count,

    "missing_customer_ids": int(
        df["is_customer_missing"].sum()
    ),

    "missing_descriptions_before":
        missing_descriptions_before,

    "descriptions_recovered":
        missing_descriptions_before
        - missing_descriptions_after,

    "unresolved_descriptions":
        missing_descriptions_after,

    "cancelled_records": int(
        df["is_cancelled"].sum()
    ),

    "negative_quantity_records": int(
        df["is_negative_quantity"].sum()
    ),

    "zero_price_records": int(
        df["is_zero_price"].sum()
    ),

    "negative_price_records": int(
        df["is_negative_price"].sum()
    ),

    "valid_sales_records": len(valid_sales),

    "customer_sales_records": len(customer_sales),

    "return_or_cancellation_records": len(returns),

    "exception_records": len(exceptions),

    "gross_sales_revenue": round(
        float(valid_sales["revenue"].sum()), 2
    ),

    "unique_valid_orders": int(
        valid_sales["invoice"].nunique()
    ),

    "unique_identified_customers": int(
        customer_sales["customer_id"].nunique()
    ),

    "valid_sales_percentage": round(
        len(valid_sales) / original_rows * 100, 2
    )
}

with open(
    REPORT_DIR / "data_quality_report.json",
    "w",
    encoding="utf-8"
) as file:

    json.dump(report, file, indent=4)

# ==========================================
# 16. DISPLAY FINAL SUMMARY
# ==========================================

print("\n--- DATA CLEANING SUMMARY ---")

for key, value in report.items():
    label = key.replace("_", " ").title()
    print(f"{label}: {value:,}")

print("\nAll processed datasets saved successfully!")

print("Data quality report generated successfully!")

print("\nData cleaning completed!")
