
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from pathlib import Path
import json

# ==========================================
# 1. CONFIGURE FILE PATHS
# ==========================================

BASE_DIR = Path(__file__).resolve().parents[1]

DATA_FILE = (
    BASE_DIR / "data" / "processed" / "valid_sales.csv"
)

REPORT_DIR = BASE_DIR / "reports"
CHART_DIR = REPORT_DIR / "charts"
ANALYTICS_DIR = REPORT_DIR / "analytics"

CHART_DIR.mkdir(parents=True, exist_ok=True)
ANALYTICS_DIR.mkdir(parents=True, exist_ok=True)

sns.set_theme(style="whitegrid")

# ==========================================
# 2. LOAD CLEANED DATASET
# ==========================================

print("Loading cleaned dataset...")

df = pd.read_csv(
    DATA_FILE,
    parse_dates=["invoice_date"],
    dtype={
        "invoice": "string",
        "stock_code": "string",
        "customer_id": "Int64"
    }
)

print(f"Records loaded: {len(df):,}")

# ==========================================
# 3. HELPER FUNCTION TO SAVE CHARTS
# ==========================================

def save_chart(filename):

    plt.tight_layout()

    plt.savefig(
        CHART_DIR / filename,
        dpi=200,
        bbox_inches="tight"
    )

    plt.close()

    print(f"Chart saved: {filename}")


# ==========================================
# 4. CALCULATE BUSINESS KPIs
# ==========================================

total_revenue = df["revenue"].sum()

total_orders = df["invoice"].nunique()

total_units = df["quantity"].sum()

total_customers = df["customer_id"].nunique()

total_stock_codes = df["stock_code"].nunique()

average_order_value = total_revenue / total_orders

customer_orders = (
    df.dropna(subset=["customer_id"])
    .groupby("customer_id")["invoice"]
    .nunique()
)

repeat_customers = (customer_orders > 1).sum()

repeat_customer_rate = (
    repeat_customers / total_customers * 100
)

kpis = {
    "total_revenue": round(float(total_revenue), 2),
    "total_orders": int(total_orders),
    "total_units_sold": int(total_units),
    "total_customers": int(total_customers),
    "total_stock_codes": int(total_stock_codes),
    "average_order_value": round(
        float(average_order_value), 2
    ),
    "repeat_customers": int(repeat_customers),
    "repeat_customer_rate": round(
        float(repeat_customer_rate), 2
    )
}

print("\n--- BUSINESS KPIs ---")

for key, value in kpis.items():

    print(
        f"{key.replace('_', ' ').title()}: "
        f"{value:,}"
    )

with open(
    REPORT_DIR / "business_kpis.json",
    "w"
) as file:

    json.dump(kpis, file, indent=4)


# ==========================================
# 5. MONTHLY REVENUE ANALYSIS
# ==========================================

monthly_sales = (
    df.groupby("year_month")
    .agg(
        revenue=("revenue", "sum"),
        orders=("invoice", "nunique"),
        units_sold=("quantity", "sum")
    )
    .reset_index()
    .sort_values("year_month")
)

monthly_sales["revenue_growth_pct"] = (
    monthly_sales["revenue"]
    .pct_change() * 100
)

# Final month is incomplete in this dataset
last_date = df["invoice_date"].max()

monthly_sales["is_partial_month"] = (
    monthly_sales["year_month"]
    == last_date.strftime("%Y-%m")
)

monthly_sales.to_csv(
    ANALYTICS_DIR / "monthly_sales.csv",
    index=False
)

plt.figure(figsize=(14, 6))

plt.plot(
    monthly_sales["year_month"],
    monthly_sales["revenue"],
    marker="o",
    color="#2563eb"
)

plt.title("Monthly Revenue Trend")
plt.xlabel("Month")
plt.ylabel("Gross Revenue (£)")
plt.xticks(rotation=45)
plt.ticklabel_format(style="plain", axis="y")

save_chart("monthly_revenue.png")


# ==========================================
# 6. STOCK CODE PERFORMANCE
# ==========================================

product_sales = (
    df.groupby("stock_code")
    .agg(
        description=("description", "first"),
        revenue=("revenue", "sum"),
        units_sold=("quantity", "sum"),
        orders=("invoice", "nunique")
    )
    .reset_index()
    .sort_values("revenue", ascending=False)
)

product_sales.to_csv(
    ANALYTICS_DIR / "product_performance.csv",
    index=False
)

top_products = product_sales.head(10)

plt.figure(figsize=(12, 7))

sns.barplot(
    data=top_products,
    x="revenue",
    y="description",
    color="#2563eb"
)

plt.title("Top 10 Stock Codes by Revenue")
plt.xlabel("Gross Revenue (£)")
plt.ylabel("Description")

save_chart("top_products_revenue.png")


# ==========================================
# 7. COUNTRY PERFORMANCE
# ==========================================

country_sales = (
    df.groupby("country")
    .agg(
        revenue=("revenue", "sum"),
        orders=("invoice", "nunique"),
        customers=("customer_id", "nunique")
    )
    .reset_index()
    .sort_values("revenue", ascending=False)
)

country_sales["revenue_share_pct"] = (
    country_sales["revenue"] / total_revenue * 100
)

country_sales.to_csv(
    ANALYTICS_DIR / "country_performance.csv",
    index=False
)

plt.figure(figsize=(12, 6))

sns.barplot(
    data=country_sales.head(10),
    x="revenue",
    y="country",
    color="#0d9488"
)

plt.title("Top 10 Countries by Revenue")
plt.xlabel("Gross Revenue (£)")
plt.ylabel("Country")
plt.ticklabel_format(style="plain", axis="x")

save_chart("country_revenue.png")


# ==========================================
# 8. WEEKDAY SALES ANALYSIS
# ==========================================

weekday_order = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday"
]

weekday_sales = (
    df.groupby("day_name")["revenue"]
    .sum()
    .reindex(weekday_order, fill_value=0)
    .reset_index()
)

weekday_sales.to_csv(
    ANALYTICS_DIR / "weekday_sales.csv",
    index=False
)

plt.figure(figsize=(10, 5))

sns.barplot(
    data=weekday_sales,
    x="day_name",
    y="revenue",
    color="#7c3aed"
)

plt.title("Total Revenue by Day of Week")
plt.xlabel("Day")
plt.ylabel("Gross Revenue (£)")
plt.xticks(rotation=30)
plt.ticklabel_format(style="plain", axis="y")

save_chart("weekday_revenue.png")


# ==========================================
# 9. HOURLY SALES ANALYSIS
# ==========================================

hourly_sales = (
    df.groupby("hour")
    .agg(
        revenue=("revenue", "sum"),
        orders=("invoice", "nunique")
    )
    .reset_index()
)

hourly_sales.to_csv(
    ANALYTICS_DIR / "hourly_sales.csv",
    index=False
)

plt.figure(figsize=(12, 5))

sns.barplot(
    data=hourly_sales,
    x="hour",
    y="revenue",
    color="#0891b2"
)

plt.title("Revenue by Hour of Day")
plt.xlabel("Hour")
plt.ylabel("Gross Revenue (£)")
plt.ticklabel_format(style="plain", axis="y")

save_chart("hourly_revenue.png")


# ==========================================
# 10. CUSTOMER PERFORMANCE
# ==========================================

customer_sales = (
    df.dropna(subset=["customer_id"])
    .groupby("customer_id")
    .agg(
        total_spending=("revenue", "sum"),
        total_orders=("invoice", "nunique"),
        total_units=("quantity", "sum"),
        first_purchase=("invoice_date", "min"),
        last_purchase=("invoice_date", "max")
    )
    .reset_index()
    .sort_values("total_spending", ascending=False)
)

customer_sales.to_csv(
    ANALYTICS_DIR / "customer_performance.csv",
    index=False
)

top_customers = customer_sales.head(10).copy()

top_customers["customer_id"] = (
    top_customers["customer_id"].astype(str)
)

plt.figure(figsize=(12, 6))

sns.barplot(
    data=top_customers,
    x="total_spending",
    y="customer_id",
    color="#d97706"
)

plt.title("Top 10 Customers by Gross Spending")
plt.xlabel("Gross Spending (£)")
plt.ylabel("Customer ID")

save_chart("top_customers.png")


# ==========================================
# 11. REPEAT CUSTOMER ANALYSIS
# ==========================================

one_time_customers = (
    total_customers - repeat_customers
)

plt.figure(figsize=(7, 7))

plt.pie(
    [one_time_customers, repeat_customers],
    labels=[
        "One-time Customers",
        "Repeat Customers"
    ],
    autopct="%1.1f%%",
    colors=["#94a3b8", "#2563eb"],
    startangle=90,
    wedgeprops={"width": 0.4}
)

plt.title("Customer Purchase Behavior")

save_chart("repeat_customers.png")


# ==========================================
# 12. PARETO ANALYSIS
# ==========================================

product_sales["cumulative_revenue_pct"] = (
    product_sales["revenue"].cumsum()
    / total_revenue * 100
)

product_sales["cumulative_product_pct"] = (
    range(1, len(product_sales) + 1)
)

product_sales["cumulative_product_pct"] = (
    product_sales["cumulative_product_pct"]
    / len(product_sales) * 100
)

products_for_80_pct = (
    product_sales["cumulative_revenue_pct"]
    .lt(80)
    .sum() + 1
)

product_sales.to_csv(
    ANALYTICS_DIR / "pareto_analysis.csv",
    index=False
)

plt.figure(figsize=(10, 6))

plt.plot(
    product_sales["cumulative_product_pct"],
    product_sales["cumulative_revenue_pct"],
    color="#2563eb"
)

plt.axhline(
    80,
    color="red",
    linestyle="--",
    label="80% Revenue"
)

plt.xlabel("Cumulative Stock Codes (%)")
plt.ylabel("Cumulative Revenue (%)")
plt.title("Revenue Concentration - Pareto Analysis")
plt.legend()

save_chart("pareto_analysis.png")


# ==========================================
# 13. DISPLAY BUSINESS INSIGHTS
# ==========================================

print("\n--- MONTHLY PERFORMANCE ---")

print(
    monthly_sales[
        ["year_month", "revenue", "orders",
         "is_partial_month"]
    ].to_string(index=False)
)

print("\n--- TOP 5 STOCK CODES ---")

print(
    product_sales[
        ["stock_code", "description", "revenue"]
    ].head().to_string(index=False)
)

print("\n--- TOP 5 COUNTRIES ---")

print(
    country_sales[
        ["country", "revenue", "revenue_share_pct"]
    ].head().to_string(index=False)
)

print("\n--- TOP 5 CUSTOMERS ---")

print(
    customer_sales[
        ["customer_id", "total_spending",
         "total_orders"]
    ].head().to_string(index=False)
)

print("\n--- PARETO ANALYSIS ---")

print(
    f"Stock codes generating 80% of revenue: "
    f"{products_for_80_pct:,}"
)

print(
    f"Percentage of stock codes: "
    f"{products_for_80_pct / len(product_sales) * 100:.2f}%"
)

print("\nEDA completed successfully!")
print(f"Charts saved in: {CHART_DIR}")
print(f"Analytics saved in: {ANALYTICS_DIR}")
