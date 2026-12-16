# RetailIQ — Django dashboard integration

This is an **overlay**, not a new Django project. It is designed to be extracted into the existing RetailIQ project root (the directory containing manage.py). It does not replace config/settings.py, .env, config/urls.py, dashboard/views.py, databases, report files, Power BI files or ML pipelines. It introduces namespaced URLs and app-local templates and static assets.

## 1. Install

1. Stop the running Django development server with Ctrl+C (or Ctrl+Break).
2. Download the ZIP. Extract the contents into:
   `C:\Users\LENOVO\Desktop\retail_project\retailiq`
3. Confirm you see dashboard/retailiq_views.py, dashboard/retailiq_urls.py and dashboard/analytics_service.py in the existing dashboard folder. No additional pip packages are needed.

## 2. Connect the routes

Open config/urls.py in VS Code. Make sure django.urls imports both **include** and **path**. Add this single line to your existing urlpatterns list (do not delete the existing routes):

```python
path("retailiq/", include("dashboard.retailiq_urls")),
```

Example for a project that only has the admin route:

```python
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("retailiq/", include("dashboard.retailiq_urls")),
]
```

If the file already contains a home route, keep it. Put the new path before any generic/catch-all URL pattern.

## 3. Run

From the activated virtual environment, in the project root:

```powershell
python manage.py check
python manage.py runserver
```

Open **http://127.0.0.1:8000/retailiq/**.

The existing / route remains unchanged. The new dashboard can also be mounted at the root by replacing your existing root route with path("", include("dashboard.retailiq_urls")) after all pages are working.

The settings should have dashboard in INSTALLED_APPS and the DjangoTemplates APP_DIRS option set to True. django.contrib.staticfiles should also be in INSTALLED_APPS. These are standard Django startproject/startapp settings except that dashboard must be registered.

## 4. Verify each page

In PowerShell (from the project root, with the same environment and while the server is either running or stopped):

```powershell
python manage.py shell -c "from django.test import Client; c=Client(HTTP_HOST='localhost'); pages=['overview','sales','products','customers','segmentation','retention','basket','risk','forecast']; [(print(p,c.get('/retailiq/'+p+'/').status_code)) for p in pages]"
```

Expected result: all nine routes return HTTP 200. This query may take a little time on a local laptop. Do not start several concurrent copies.

If a route returns 503, read the traceback in the terminal. That page's table or view may use a different column name, or a CSV may be missing. The other pages remain available. Use psql's \d view_name to inspect the precise schema; send the error and relevant schema for a targeted fix.

## Expected full-period checks (reported by your existing pipelines)

- Overview: gross revenue £20,476,260.43; 40,077 orders; 5,878 identified customers; 11,205,148 units
- Products: 4,725 merchandise candidates; £19,643,861.62 gross merchandise revenue
- Customers: 4,255 repeat customers (72.39%); £17,374,804.25 identified-customer gross spending
- Segmentation: 7 RFM segments; 2 K-Means clusters; 5,878 customers
- Retention: 24 complete-month cohorts, 5,850 customers; first-month weighted retention 23.45%
- Basket: 39,516 baskets; 134,349 pairs; 6,861 qualified rules
- Risk: £1,462,424.18 negative transaction value; 3,545 flagged orders
- Forecast: 50 products; 4 weeks; 89,062 units; Moving Average; validation WAPE 60.72%

## 5. Data sources

The dashboard is read-only. It uses Django's configured PostgreSQL connection, not a separate password or hardcoded KPI numbers. It expects the existing fact/dimension tables and views already created in your SQL and ML integration phases. Market basket uses the existing reports/analytics CSVs and reports/market_basket_report.json. The retention page computes complete-month cohorts from the existing warehouse. No sales data is included or duplicated in this bundle.

The code uses plain HTML templates, CSS and vanilla JavaScript (Canvas charts), with no external CDN, React or Bootstrap. Chart data values remain available as text. Search is provided for products, customers, basket rules and forecasts; charts on these pages retain their overall context. Tables are deliberately capped where the result set is large.

## 6. Portfolio accuracy and limitations

- This is for local development/demo, not authenticated public deployment. Do not expose Django runserver or commit .env, passwords, private settings or database dumps.
- Rotate any credentials previously shared in chat or source snippets before publishing.
- Dates are historical, and the final month is incomplete. Gross revenue is not equivalent to profit or realized net revenue. Outlier flags are not proof of fraud.
- ML segmentation describes historical RFM behavior; it is not a churn prediction model.
- Demand forecasts start in December 2011 and are a historical exercise. Moving Average beat Random Forest by WAPE on the validation window, but the 60.72% WAPE indicates limited accuracy. Inventory values depend on assumptions, not live inventory.
- This bundle is written for the database schema visible in your previous results. It has not been tested against your local PostgreSQL instance. Run the above route checks after installation.
