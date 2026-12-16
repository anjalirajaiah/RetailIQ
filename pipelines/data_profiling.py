
import pandas as pd
from pathlib import Path

# 1. Locate the dataset
BASE_DIR = Path(__file__).resolve().parents[1]

file_path = (
    BASE_DIR / "data" / "raw" / "online_retail_II.xlsx"
)

# 2. Load both worksheets
print("Loading dataset...")

sheets = pd.read_excel(
    file_path,
    sheet_name=None,
    dtype={
        "Invoice": "string",
        "StockCode": "string"
    }
)

# 3. Display individual worksheet sizes
print("\n--- WORKSHEET DETAILS ---")

for sheet_name, sheet_data in sheets.items():
    print(f"{sheet_name}: {len(sheet_data):,} rows")

# 4. Combine both worksheets
df = pd.concat(
    sheets.values(),
    ignore_index=True
)

# 5. Standardize column names
df.columns = (
    df.columns
    .str.strip()
    .str.lower()
    .str.replace(" ", "_")
)

# 6. Dataset dimensions
print("\n--- DATASET SHAPE ---")
print("Total rows:", df.shape[0])
print("Total columns:", df.shape[1])

# 7. Dataset information
print("\n--- DATASET INFORMATION ---")
df.info()

# 8. Missing values
print("\n--- MISSING VALUES ---")
print(df.isnull().sum())

# 9. Missing value percentages
print("\n--- MISSING VALUE PERCENTAGE ---")
print(
    (df.isnull().mean() * 100).round(2)
)

# 10. Duplicate records
print("\n--- DUPLICATE RECORDS ---")
print(df.duplicated().sum())

# 11. Statistical summary
print("\n--- STATISTICAL SUMMARY ---")
print(df[["quantity", "price"]].describe())

# 12. Negative and zero quantities
print("\n--- QUANTITY ANALYSIS ---")
print("Negative quantities:",
      (df["quantity"] < 0).sum())

print("Zero quantities:",
      (df["quantity"] == 0).sum())

# 13. Invalid or unusual prices
print("\n--- PRICE ANALYSIS ---")
print("Negative prices:",
      (df["price"] < 0).sum())

print("Zero prices:",
      (df["price"] == 0).sum())

# 14. Cancelled invoices
print("\n--- CANCELLED INVOICES ---")

cancelled = df["invoice"].str.startswith(
    "C", na=False
)

print("Cancelled transaction rows:",
      cancelled.sum())

print("Unique cancelled invoices:",
      df.loc[cancelled, "invoice"].nunique())

# 15. Unique business entities
print("\n--- UNIQUE VALUES ---")
print("Invoices:", df["invoice"].nunique())
print("Products:", df["stockcode"].nunique())
print("Customers:", df["customer_id"].nunique())
print("Countries:", df["country"].nunique())

# 16. Transaction date range
print("\n--- DATE RANGE ---")
print("Start date:", df["invoicedate"].min())
print("End date:", df["invoicedate"].max())

# 17. Country distribution
print("\n--- TOP 10 COUNTRIES BY RECORD COUNT ---")
print(df["country"].value_counts().head(10))

print("\nData profiling completed successfully!")
