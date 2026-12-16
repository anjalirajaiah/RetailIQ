# RetailIQ — End-to-End Retail Analytics & Machine Learning

**Anjali Jella** · Data analytics, business intelligence, machine learning and Django development

RetailIQ transforms two years of online retail transactions into actionable business intelligence. It combines a Python ETL pipeline, a PostgreSQL dimensional warehouse, advanced SQL analysis, Power BI and a Django web application. Customer segmentation, market basket analysis and historical demand forecasting extend the descriptive analytics into data science.

## Project at a glance

| Metric | Result |
|---|---:|
| Raw transaction lines | 1,067,371 |
| Accepted positive sales lines | 1,007,913 |
| Exception lines | 59,458 |
| Historical gross sales revenue | £20,476,260.43 |
| Distinct sales invoices | 40,077 |
| Identified purchasing customers | 5,878 |
| Repeat customers | 4,255 (72.39%) |
| Units sold | 11,205,148 |
| Average order value | £510.92 |
| Countries | 43 |
| Qualified product association rules | 6,861 |
| Django dashboard pages | 9 |

Figures are based on the project's cleaning rules and historical dataset, not current business operations. Gross sales includes positive non-merchandise lines and does not subtract returns; it is not profit or audited net revenue.

## Business questions

- How do revenue, order volume and customer demand change over time?
- Which products and markets contribute most to sales?
- Which customers are loyal, high-value or at risk of disengagement?
- Which products tend to be purchased together?
- Which invoices are unusual and require review?
- What is the expected short-term demand for selected products under historical forecasting assumptions?

## System architecture

```mermaid
flowchart TD
    A["UCI Online Retail II workbook"] --> B["Python profiling, cleaning and validation"]
    B --> C["Clean sales and exceptions"]
    C --> D["PostgreSQL dimensional warehouse"]
    D --> E["SQL analytics and reporting views"]
    D --> F["RFM and ML segmentation"]
    D --> G["Sparse-matrix market basket analysis"]
    D --> H["Demand forecasting and inventory scenarios"]
    F --> I["ML result tables and views"]
    H --> I
    G --> J["CSV and JSON analytics reports"]
    E --> K["Power BI report"]
    J --> K
    E --> L["Django dashboard"]
    I --> L
    J --> L
```

## Technology stack

| Layer | Technologies |
|---|---|
| Data processing | Python, pandas, NumPy, openpyxl |
| Statistical and ML analysis | SciPy, scikit-learn |
| Warehouse | PostgreSQL, SQL, dimensional modeling |
| Visualization | Matplotlib, Power BI, Power Query, DAX |
| Web application | Django, HTML, CSS, vanilla JavaScript |
| Development | Git, VS Code, Python virtual environment |

## Dataset and data quality

**Source:** [UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online%2Bretail%2Bii), a UK-based online retailer's transactions from December 2009 to December 2011. The workbook contains 1,067,371 rows across two worksheets.

The pipeline profiles missing values, duplicate lines, cancellations, negative quantities and invalid prices. Descriptions are recovered from compatible product records where possible; unknown customer identifiers are retained for sales-level analysis but excluded from identified-customer metrics. Accepted sales and exceptions are loaded separately to preserve auditability.

| Data quality observation | Count |
|---|---:|
| Duplicate records | 34,335 |
| Missing customer identifiers | 243,007 |
| Initially missing descriptions | 4,382 |
| Descriptions recovered | 4,008 |
| Unresolved descriptions | 374 |
| Cancelled transaction lines | 19,494 |
| Negative quantity lines | 22,950 |
| Zero-price lines | 6,202 |
| Negative-price lines | 5 |

Quality flags can overlap; these counts should not be added together to calculate exclusions.

### PostgreSQL dimensional model

The core fact table uses transaction-line grain, with dimensions for customer, product, country and date. Exceptions are stored separately.

```mermaid
flowchart LR
    C["dim_customer"] --> S["fact_sales"]
    P["dim_product"] --> S
    N["dim_country"] --> S
    D["dim_date"] --> S
    X["fact_exceptions"] -. "separate audit / quality analysis" .-> V["Analytics views"]
    S --> V
```

| Core table | Purpose |
|---|---|
| `dim_customer` | Customer keys and identity attributes |
| `dim_product` | Stock codes, descriptions and product categories |
| `dim_country` | Geographical dimension |
| `dim_date` | Calendar attributes |
| `fact_sales` | Valid positive sales transactions |
| `fact_exceptions` | Excluded or flagged records |

SQL reports and views support business KPIs, revenue trends, product contribution, customer behavior, RFM, retention, returns and invoice anomalies.

## Analytics and machine learning

### 1. Executive and sales intelligence

Revenue trends, average order value, order volumes, country performance, seasonal patterns and time-of-day analysis. The final month is incomplete and is flagged rather than treated as a full month for growth comparisons.

![Monthly revenue chart](reports/charts/monthly_revenue.png)

### 2. Product and customer intelligence

Product performance, Pareto and ABC analysis, customer lifetime historical spending, repeat purchase rates and cohort retention.

- Gross merchandise revenue: £19,643,861.62.
- Identified-customer gross revenue: £17,374,804.25.
- Repeat customer rate: 72.39%.
- The United Kingdom contributed approximately 85.03% of gross sales revenue.

### 3. RFM and K-Means segmentation

Recency, frequency and monetary features are used for rule-based RFM segmentation and K-Means clustering. The clustering pipeline applies logarithmic transformation and standardization, compares candidate cluster counts and produces PCA-based visualization for interpretation.

- Customers analyzed: 5,878.
- Rule-based RFM segments: 7.
- Selected K-Means clusters: 2.
- Silhouette score: 0.4388 (rounded).

![Customer clusters](reports/charts/ml/customer_clusters_pca.png)

The clusters describe historical purchasing behavior; they are not supervised churn predictions.

### 4. Cohort retention

Customers are grouped by first observed purchase month. Subsequent activity measures the proportion of each eligible cohort returning in a particular month. December 2011 is excluded from the complete-month retention cohort window.

### 5. Market basket analysis

A sparse basket–product incidence matrix supports efficient pair co-occurrence calculation and association rule generation.

| Metric | Result |
|---|---:|
| Merchandise baskets | 39,516 |
| Merchandise products | 4,725 |
| Frequent products retained | 2,972 |
| Unique qualifying product pairs | 134,349 |
| Qualified directional association rules | 6,861 |
| CSR matrix memory | approximately 7.46 MB |
| Pair calculation time in local run | approximately 0.91 s |

Rules use support, confidence and lift. For example, bicycle puncture repair kits were strongly associated with classic bicycle clips. Association does not establish causality or guarantee future sales. Runtime is specific to the local execution and does not represent a general benchmark.

### 6. Returns and invoice anomalies

Cancellation and exception analysis, negative transaction value, adjusted revenue estimates and invoice-level IQR outlier classification.

- Negative transaction value: £1,462,424.18.
- Adjusted revenue estimate: £19,013,836.25.
- Flagged high or extreme-value orders: 3,545.

Outliers are candidates for review, not evidence of fraud.

### 7. Weekly demand forecasting

The project compares three methods using chronological validation over historical weekly demand, then generates four-week forecasts for 50 products and inventory-planning scenarios.

| Model | Validation WAPE |
|---|---:|
| Naive baseline | 84.10% |
| Random Forest | 61.91% |
| Moving Average (selected) | 60.72% |

WAPE is weighted absolute percentage error; lower is better. The selected moving-average model improved upon the naive baseline by approximately 23.38 percentage points. The project generated 200 product-week forecasts totaling 89,062 units for December 2011.

![Historical demand forecasts](reports/ml/charts/future_demand_forecast.png)

The WAPE remains high, and the selected model should not be presented as highly accurate. Forecasts are historical exercises, not current inventory predictions. Safety stock and reorder targets are estimates based on assumptions and are not linked to live stock availability.

## Interactive dashboards

- **Power BI:** Open `powerbi/RetailIQ.pbix` in Power BI Desktop. The report covers executive KPIs, sales, products, customers, segmentation, cohort retention, market basket analysis and exceptions. Refreshing may require reconfiguring the local PostgreSQL connection and source-file paths.
- **Django:** A nine-page dashboard queries PostgreSQL views and uses the generated analytics CSV/JSON reports. It uses plain HTML, CSS and JavaScript and requires no frontend framework or external chart CDN.

| Django dashboard | Main focus |
|---|---|
| Executive overview | Revenue, orders, units, customers and markets |
| Sales performance | Monthly, weekday, hourly and country trends |
| Product intelligence | Top products and ABC classification |
| Customer intelligence | Customer spending and order frequency |
| RFM & ML segmentation | Rule-based and K-Means cluster profiles |
| Cohort retention | Heatmap and retention curves |
| Market basket analysis | Product pairs and association rules |
| Returns & anomalies | Negative transaction values and outliers |
| Demand forecasting | Model comparison and inventory planning scenarios |

## Repository structure

```text
retailiq/
├── config/              # Django project settings and URL configuration
├── dashboard/           # Dashboard views, services, templates and CSS/JS
├── data/                # Local raw and processed datasets (ignored)
├── ml/                  # Segmentation, forecasting and database integration
├── models/              # Local trained model artifacts, if generated
├── pipelines/           # ETL, validation, EDA and market basket analysis
├── powerbi/             # Final Power BI report
├── reports/             # Charts, metrics and analytics exports
├── sql/                 # Warehouse schema, analytics queries and views
├── .env.example         # Placeholder configuration
├── .gitignore
├── manage.py
├── requirements.txt
├── RETAILIQ_WEB_SETUP.md
└── README.md
```

Raw and processed data, secrets, local databases, virtual environments, duplicate PBIX backups and generated model binaries are intentionally excluded.

## Getting started (Windows PowerShell)

### Prerequisites

- Python compatible with the pinned requirements
- PostgreSQL with the command-line client `psql`
- Power BI Desktop (optional, for the PBIX report)
- The UCI workbook downloaded separately

### 1. Create the local environment

From the cloned project directory:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip check
Copy-Item .env.example .env
```

Edit the new `.env` locally. Use your own database credentials and a newly generated Django secret key. Never commit the actual `.env` file.

Generate a fresh Django secret key after installing dependencies:

```powershell
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

### 2. Download the dataset and create the database

Download `online_retail_II.xlsx` from the [official dataset page](https://archive.ics.uci.edu/dataset/502/online%2Bretail%2Bii). Create `data/raw/` if necessary and place the workbook there. Verify the input filename and paths in the pipeline scripts; use the names expected by the code.

Create a fresh PostgreSQL database named `retailiq_db` using pgAdmin or psql, and grant your configured database user the permissions needed for the development setup. If you have an existing populated database, do not rerun table-creation/loading scripts until you have reviewed their behavior and backed it up.

### 3. Execute the Python data pipeline

```powershell
python pipelines/explore_data.py
python pipelines/data_profiling.py
python pipelines/clean_data.py
python pipelines/eda.py
python pipelines/business_validation.py
python pipelines/test_db_connection.py
python pipelines/create_tables.py
python pipelines/load_data.py
```

Inspect each step's logs and verify record counts and reconciliation totals before continuing. Create any missing output directories required by the scripts.

### 4. Build analytics views

Run SQL files using pgAdmin Query Tool or psql against `retailiq_db`. Start with the customer/RFM analytics, then the dashboard and retention views.

```powershell
psql -U postgres -h localhost -p 5432 -d retailiq_db -v ON_ERROR_STOP=1 -f sql/05_cohort_rfm_analytics.sql
psql -U postgres -h localhost -p 5432 -d retailiq_db -v ON_ERROR_STOP=1 -f sql/08_dashboard_views.sql
psql -U postgres -h localhost -p 5432 -d retailiq_db -v ON_ERROR_STOP=1 -f sql/09_cohort_retention_view.sql
```

Replace host, port, username and database with your configured values. Do not put passwords in commands or committed scripts.

The other SQL files contain executive, time-series, product, customer, return and anomaly analytics, as well as product-sales aggregation and validation. For a Power BI refresh, run the required aggregation views as appropriate. The SQL market basket exploration script (`06_market_basket_analytics.sql`) may be computationally expensive; prefer the optimized Python pipeline for the finalized basket outputs.

### 5. Run the data science pipelines

```powershell
python pipelines/market_basket_analysis.py
python ml/customer_segmentation.py
python ml/integrate_customer_segments.py
python ml/demand_forecasting.py
python ml/integrate_demand_forecasts.py
```

These scripts produce analytics reports, model artifacts and database results. Confirm successful validation messages before starting the Django application.

### 6. Start the Django application

```powershell
python manage.py migrate
python manage.py check
python manage.py runserver 8001
```

Open [http://127.0.0.1:8001/retailiq/](http://127.0.0.1:8001/retailiq/).

The dashboard uses the `retailiq/` URL prefix. See `RETAILIQ_WEB_SETUP.md` for route configuration and additional troubleshooting.

### 7. Smoke-test the dashboard

```powershell
python manage.py shell -c "from django.test import Client; c=Client(HTTP_HOST='localhost'); pages=['overview','sales','products','customers','segmentation','retention','basket','risk','forecast']; [(print(p,c.get('/retailiq/'+p+'/').status_code)) for p in pages]"
```

The expected response for each route is HTTP 200. The overview was also checked manually in the author's browser. HTTP 200 is a smoke test, not a complete correctness test. The documented setup order is based on the development process; a fresh clone should be tested independently before it is considered fully reproducible.

## Limitations and future improvements

- The dataset describes historical behavior, not a live retail business.
- Gross sales metrics must be interpreted separately from realized net revenue, profit and inventory availability.
- Customer-level analysis excludes unidentified customers.
- Returns are not fully linked back to original orders.
- Association rules and clusters are exploratory insights, not causal findings or tested intervention outcomes.
- Forecasting performance remains limited, particularly for heterogeneous and volatile product demand.
- The current web dashboard is a local development application; public deployment would require production settings, authentication, access control, secret management, static-file hosting and additional tests.
- A future version could introduce scheduled ETL, automated reconciliation tests, materialized views, richer filters, better forecasting and continuous integration.

## Dataset attribution

Chen, D. (2012). *Online Retail II* [Dataset]. UCI Machine Learning Repository. [https://doi.org/10.24432/C5CG6D](https://doi.org/10.24432/C5CG6D).

The dataset is available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). RetailIQ's cleaning, analyses, visualizations and forecasts are derived from the source dataset. The raw workbook is not bundled with this project. Attribution applies to derived data as well as the original dataset. The dataset license does not determine the license of the project's source code.

## Author

**Anjali Jella** — MCA graduate with a background in data science, Python, SQL, business intelligence and backend development.
