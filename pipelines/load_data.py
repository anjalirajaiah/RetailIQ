
import pandas as pd
from pathlib import Path
from io import StringIO
from decimal import Decimal
import time
import json

from db_config import get_engine

# ==========================================
# 1. CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parents[1]

PROCESSED_DIR = BASE_DIR / "data" / "processed"
REPORT_DIR = BASE_DIR / "reports"

REPORT_DIR.mkdir(parents=True, exist_ok=True)

SALES_FILE = PROCESSED_DIR / "classified_sales.csv"
EXCEPTIONS_FILE = PROCESSED_DIR / "exceptions.csv"

EXPECTED_SALES = 1007913
EXPECTED_EXCEPTIONS = 59458
EXPECTED_REVENUE = Decimal("20476260.43")

CHUNK_SIZE = 100000

start_time = time.perf_counter()

# ==========================================
# 2. LOAD SOURCE DATA
# ==========================================

print("Loading processed datasets...")

sales = pd.read_csv(
    SALES_FILE,
    parse_dates=["invoice_date"],
    dtype={
        "invoice": "string",
        "stock_code": "string",
        "customer_id": "Int64"
    }
)

exceptions = pd.read_csv(
    EXCEPTIONS_FILE,
    parse_dates=["invoice_date"],
    dtype={
        "invoice": "string",
        "stock_code": "string",
        "customer_id": "Int64"
    }
)

print(f"Sales records: {len(sales):,}")
print(f"Exception records: {len(exceptions):,}")

# ==========================================
# 3. SOURCE DATA VALIDATION
# ==========================================

assert len(sales) == EXPECTED_SALES
assert len(exceptions) == EXPECTED_EXCEPTIONS

assert sales["transaction_id"].is_unique
assert exceptions["transaction_id"].is_unique

assert not sales["transaction_id"].isin(
    exceptions["transaction_id"]
).any()

assert sales["invoice_date"].notna().all()
assert sales["stock_code"].notna().all()
assert sales["country"].notna().all()

assert (sales["quantity"] > 0).all()
assert (sales["unit_price"] > 0).all()
assert (sales["revenue"] >= 0).all()

source_revenue = Decimal(
    str(round(sales["revenue"].sum(), 2))
)

assert source_revenue == EXPECTED_REVENUE

print("Source data validation passed.")

# ==========================================
# 4. CREATE CUSTOMER DIMENSION
# ==========================================

print("\nCreating dimension datasets...")

customer_ids = (
    sales["customer_id"]
    .dropna()
    .drop_duplicates()
    .sort_values()
    .reset_index(drop=True)
)

dim_customer = pd.DataFrame({
    "customer_key": range(
        1, len(customer_ids) + 1
    ),
    "customer_id": customer_ids,
    "is_unknown": False
})

# Reserve key 0 for unidentified customers

unknown_customer = pd.DataFrame({
    "customer_key": [0],
    "customer_id": pd.array(
        [pd.NA], dtype="Int64"
    ),
    "is_unknown": [True]
})

dim_customer = pd.concat(
    [unknown_customer, dim_customer],
    ignore_index=True
)

# ==========================================
# 5. CREATE PRODUCT DIMENSION
# ==========================================

# Verify that each stock code has
# only one business classification.

category_counts = (
    sales.groupby("stock_code")["stock_category"]
    .nunique()
)

assert (category_counts == 1).all()

# Select the most frequently observed
# description for each stock code.

product_counts = (
    sales.groupby(
        [
            "stock_code",
            "description",
            "stock_category"
        ],
        dropna=False
    )
    .size()
    .reset_index(name="frequency")
)

dim_product = (
    product_counts.sort_values(
        [
            "stock_code",
            "frequency",
            "description"
        ],
        ascending=[True, False, True]
    )
    .drop_duplicates("stock_code")
    .reset_index(drop=True)
)

dim_product = dim_product[
    [
        "stock_code",
        "description",
        "stock_category"
    ]
].copy()

dim_product.insert(
    0,
    "product_key",
    range(1, len(dim_product) + 1)
)

# ==========================================
# 6. CREATE COUNTRY DIMENSION
# ==========================================

countries = (
    sales["country"]
    .dropna()
    .drop_duplicates()
    .sort_values()
    .reset_index(drop=True)
)

dim_country = pd.DataFrame({
    "country_key": range(
        1, len(countries) + 1
    ),
    "country_name": countries
})

# ==========================================
# 7. CREATE DATE DIMENSION
# ==========================================

start_date = (
    sales["invoice_date"].min().normalize()
)

end_date = (
    sales["invoice_date"].max().normalize()
)

dates = pd.date_range(
    start=start_date,
    end=end_date,
    freq="D"
)

dim_date = pd.DataFrame({
    "full_date": dates
})

dim_date["date_key"] = (
    dim_date["full_date"]
    .dt.strftime("%Y%m%d")
    .astype(int)
)

dim_date["year"] = (
    dim_date["full_date"].dt.year
)

dim_date["quarter"] = (
    dim_date["full_date"].dt.quarter
)

dim_date["month"] = (
    dim_date["full_date"].dt.month
)

dim_date["month_name"] = (
    dim_date["full_date"].dt.month_name()
)

dim_date["day"] = (
    dim_date["full_date"].dt.day
)

dim_date["day_name"] = (
    dim_date["full_date"].dt.day_name()
)

dim_date["week_of_year"] = (
    dim_date["full_date"]
    .dt.isocalendar().week
    .astype(int)
)

dim_date["is_weekend"] = (
    dim_date["full_date"].dt.day_of_week >= 5
)

dim_date["full_date"] = (
    dim_date["full_date"].dt.date
)

dim_date = dim_date[
    [
        "date_key",
        "full_date",
        "year",
        "quarter",
        "month",
        "month_name",
        "day",
        "day_name",
        "week_of_year",
        "is_weekend"
    ]
]

print(f"Customers: {len(dim_customer):,}")
print(f"Stock codes: {len(dim_product):,}")
print(f"Countries: {len(dim_country):,}")
print(f"Calendar days: {len(dim_date):,}")

# ==========================================
# 8. GENERATE FOREIGN KEY MAPPINGS
# ==========================================

print("\nMapping foreign keys...")

customer_map = (
    dim_customer.loc[
        ~dim_customer["is_unknown"]
    ]
    .set_index("customer_id")["customer_key"]
)

product_map = (
    dim_product
    .set_index("stock_code")["product_key"]
)

country_map = (
    dim_country
    .set_index("country_name")["country_key"]
)

sales["customer_key"] = (
    sales["customer_id"]
    .map(customer_map)
    .fillna(0)
    .astype(int)
)

sales["product_key"] = (
    sales["stock_code"].map(product_map)
)

sales["country_key"] = (
    sales["country"].map(country_map)
)

sales["date_key"] = (
    sales["invoice_date"]
    .dt.strftime("%Y%m%d")
    .astype(int)
)

assert sales["product_key"].notna().all()
assert sales["country_key"].notna().all()

assert sales.loc[
    sales["customer_id"].notna(),
    "customer_key"
].ne(0).all()

assert sales["date_key"].isin(
    dim_date["date_key"]
).all()

sales["product_key"] = (
    sales["product_key"].astype(int)
)

sales["country_key"] = (
    sales["country_key"].astype(int)
)

# ==========================================
# 9. PREPARE FACT SALES
# ==========================================

fact_sales = sales[
    [
        "transaction_id",
        "invoice",
        "customer_key",
        "product_key",
        "country_key",
        "date_key",
        "invoice_date",
        "quantity",
        "unit_price",
        "revenue"
    ]
].copy()

# ==========================================
# 10. PREPARE FACT EXCEPTIONS
# ==========================================

fact_exceptions = exceptions[
    [
        "transaction_id",
        "invoice",
        "stock_code",
        "description",
        "customer_id",
        "country",
        "invoice_date",
        "quantity",
        "unit_price",
        "line_amount",
        "is_duplicate",
        "is_cancelled",
        "is_negative_quantity",
        "is_zero_quantity",
        "is_zero_price",
        "is_negative_price",
        "is_customer_missing",
        "is_invalid_date"
    ]
].copy()

print("Foreign key mapping completed.")

# ==========================================
# 11. POSTGRESQL COPY FUNCTION
# ==========================================

def copy_dataframe(
    cursor,
    dataframe,
    table_name,
    chunk_size=CHUNK_SIZE
):

    columns = ", ".join(dataframe.columns)

    copy_sql = (
        f"COPY {table_name} ({columns}) "
        "FROM STDIN WITH "
        "(FORMAT CSV, NULL '\\N', "
        "ENCODING 'UTF8')"
    )

    total_rows = len(dataframe)

    print(f"\nLoading {table_name}...")

    for start in range(
        0, total_rows, chunk_size
    ):

        chunk = dataframe.iloc[
            start:start + chunk_size
        ]

        buffer = StringIO()

        chunk.to_csv(
            buffer,
            index=False,
            header=False,
            na_rep="\\N"
        )

        buffer.seek(0)

        cursor.copy_expert(
            copy_sql,
            buffer
        )

        buffer.close()

        loaded = min(
            start + chunk_size,
            total_rows
        )

        print(
            f"  {loaded:,}/{total_rows:,} "
            "records loaded"
        )

    print(
        f"{table_name} loaded successfully."
    )

# ==========================================
# 12. CONNECT TO DATABASE
# ==========================================

engine = get_engine()

connection = engine.raw_connection()
cursor = connection.cursor()

try:

    cursor.execute(
        "SET client_encoding TO 'UTF8';"
    )

    # Protect against accidental loading
    # into the wrong database.

    cursor.execute(
        "SELECT current_database();"
    )

    database_name = cursor.fetchone()[0]

    if database_name != "retailiq_db":
        raise RuntimeError(
            "Unexpected database. Loading stopped."
        )

    print("\nConnected to retailiq_db.")

    # ======================================
    # 13. ENSURE TARGET TABLES ARE EMPTY
    # ======================================

    datasets = {
        "dim_customer": dim_customer,
        "dim_product": dim_product,
        "dim_country": dim_country,
        "dim_date": dim_date,
        "fact_sales": fact_sales,
        "fact_exceptions": fact_exceptions
    }

    for table_name in datasets:

        cursor.execute(
            f"SELECT COUNT(*) FROM {table_name};"
        )

        existing_rows = cursor.fetchone()[0]

        if existing_rows != 0:
            raise RuntimeError(
                f"{table_name} already contains "
                f"{existing_rows:,} records. "
                "Loading stopped to avoid duplicates."
            )

    # ======================================
    # 14. LOAD DIMENSIONS AND FACT TABLES
    # ======================================

    for table_name, dataframe in datasets.items():

        copy_dataframe(
            cursor,
            dataframe,
            table_name
        )

    # ======================================
    # 15. SYNCHRONIZE IDENTITY SEQUENCES
    # ======================================

    identity_tables = {
        "dim_customer": "customer_key",
        "dim_product": "product_key",
        "dim_country": "country_key"
    }

    for table, column in identity_tables.items():

        cursor.execute(
            f"""
            SELECT setval(
                pg_get_serial_sequence(
                    '{table}', '{column}'
                ),
                (SELECT MAX({column}) FROM {table}),
                true
            );
            """
        )

    # ======================================
    # 16. VALIDATE DATABASE RECORD COUNTS
    # ======================================

    print("\n--- DATABASE VALIDATION ---")

    report = {}

    for table_name, dataframe in datasets.items():

        cursor.execute(
            f"SELECT COUNT(*) FROM {table_name};"
        )

        actual_count = cursor.fetchone()[0]
        expected_count = len(dataframe)

        assert actual_count == expected_count, (
            f"Count mismatch in {table_name}"
        )

        report[table_name] = actual_count

        print(
            f"{table_name}: "
            f"{actual_count:,} records"
        )

    # ======================================
    # 17. REVENUE RECONCILIATION
    # ======================================

    cursor.execute(
        "SELECT SUM(revenue) FROM fact_sales;"
    )

    database_revenue = cursor.fetchone()[0]

    assert database_revenue == EXPECTED_REVENUE

    print(
        f"\nDatabase revenue: "
        f"{database_revenue:,.2f}"
    )

    print(
        f"Expected revenue: "
        f"{EXPECTED_REVENUE:,.2f}"
    )

    print("Revenue reconciliation passed.")

    # ======================================
    # 18. VALIDATE BUSINESS KPIs
    # ======================================

    cursor.execute("""
        SELECT
            COUNT(DISTINCT invoice),
            SUM(quantity)
        FROM fact_sales;
    """)

    orders, units = cursor.fetchone()

    assert orders == 40077
    assert units == 11205148

    cursor.execute("""
        SELECT COUNT(DISTINCT customer_key)
        FROM fact_sales
        WHERE customer_key <> 0;
    """)

    identified_customers = cursor.fetchone()[0]

    assert identified_customers == 5878

    cursor.execute("""
        SELECT COUNT(*)
        FROM fact_sales
        WHERE customer_key = 0;
    """)

    unknown_customer_sales = cursor.fetchone()[0]

    assert unknown_customer_sales == 228488

    report["gross_revenue"] = str(
        database_revenue
    )

    report["total_orders"] = orders
    report["total_units"] = units

    report["identified_customers"] = (
        identified_customers
    )

    report["unknown_customer_sales"] = (
        unknown_customer_sales
    )

    # ======================================
    # 19. UPDATE QUERY PLANNER STATISTICS
    # ======================================

    for table_name in datasets:

        cursor.execute(
            f"ANALYZE {table_name};"
        )

    # ======================================
    # 20. COMMIT TRANSACTION
    # ======================================

    connection.commit()

    print("\nDatabase transaction committed.")

except Exception as error:

    connection.rollback()

    print("\nData loading failed!")
    print("Database transaction rolled back.")
    print("Error:", error)

    raise

finally:

    cursor.close()
    connection.close()
    engine.dispose()

# ==========================================
# 21. GENERATE ETL REPORT
# ==========================================

elapsed_time = round(
    time.perf_counter() - start_time,
    2
)

report["execution_time_seconds"] = elapsed_time

report["validation_status"] = "Passed"

with open(
    REPORT_DIR / "database_load_report.json",
    "w",
    encoding="utf-8"
) as file:

    json.dump(report, file, indent=4)

print("\n--- FINAL ETL SUMMARY ---")

for key, value in report.items():

    print(
        f"{key.replace('_', ' ').title()}: "
        f"{value}"
    )

print("\nData warehouse loading completed!")
print(f"Total execution time: {elapsed_time} seconds")