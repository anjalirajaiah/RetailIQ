"""Read-only RetailIQ dashboard queries and presentation helpers."""
from csv import DictReader
from functools import lru_cache
from pathlib import Path
import json
from django.conf import settings
from django.db import connection

PAGES = [
    ("overview", "Executive overview", "Business intelligence"),
    ("sales", "Sales performance", "Business intelligence"),
    ("products", "Product intelligence", "Business intelligence"),
    ("customers", "Customer intelligence", "Business intelligence"),
    ("segmentation", "RFM & ML segmentation", "Data science"),
    ("retention", "Cohort retention", "Data science"),
    ("basket", "Market basket analysis", "Data science"),
    ("risk", "Returns & anomalies", "Business intelligence"),
    ("forecast", "Demand forecasting", "Data science"),
]

def query(sql, params=()):
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        keys = [col[0] for col in cursor.description]
        return [dict(zip(keys, row)) for row in cursor.fetchall()]

def number(value, kind="int"):
    if value is None or value == "":
        return "—"
    if kind == "text":
        return str(value)
    if kind == "date":
        return str(value)[:10]
    try:
        val = float(value)
        if kind == "money":
            return f"£{val:,.2f}"
        if kind == "pct":
            return f"{val:,.2f}%"
        if kind == "ratio":
            return f"{val * 100:,.2f}%"
        if kind == "decimal":
            return f"{val:,.2f}"
        return f"{val:,.0f}"
    except (ValueError, TypeError):
        return str(value)

def card(label, value, kind="int", detail=""):
    return {"label": label, "value": number(value, kind), "detail": detail}

def table(title, rows, columns, note=""):
    return {"title": title, "note": note, "headers": [c[0] for c in columns],
            "rows": [[number(r.get(k), f) for _, k, f in columns] for r in rows]}

def chart(title, rows, label, value, kind="int", mode="bar", note=""):
    items = []
    for r in rows:
        if r.get(value) is not None:
            try:
                v = float(r[value])
            except (ValueError, TypeError):
                continue
            items.append({"label": str(r.get(label, "")), "value": v, "display": number(v, kind)})
    maximum = max((abs(x["value"]) for x in items), default=1) or 1
    for x in items:
        x["width"] = round(abs(x["value"]) / maximum * 100, 2)
    return {"title": title, "items": items, "mode": mode, "note": note}

def context(cards=(), charts=(), tables=(), note="", **kwargs):
    return dict(cards=cards, charts=charts, tables=tables, note=note, **kwargs)

def monthly():
    return query("SELECT * FROM vw_monthly_sales ORDER BY sales_month")

def overview(q):
    k = query("SELECT * FROM vw_executive_kpis")[0]
    m = monthly()
    countries = query("SELECT * FROM vw_country_performance ORDER BY gross_revenue DESC LIMIT 8")
    return context(
        [card("Gross revenue", k["gross_revenue"], "money", "Positive sales before returns"),
         card("Total orders", k["total_orders"]), card("Identified customers", k["total_customers"]),
         card("Average order value", k["average_order_value"], "money"), card("Units sold", k["total_units"]),
         card("Countries", k["total_countries"])],
        [chart("Monthly gross revenue", m, "sales_month", "gross_revenue", "money", "line", "December 2011 is partial."),
         chart("Leading markets", countries, "country_name", "gross_revenue", "money")],
        [table("Monthly performance", m, MONTH_COLS)],
        "Historical analysis · UCI Online Retail II · Dec 2009 – Dec 2011. Gross sales includes positive non-merchandise lines.")

MONTH_COLS = [("Month","sales_month","date"),("Revenue","gross_revenue","money"),("Orders","total_orders","int"),("Units","total_units","int"),("AOV","average_order_value","money")]

def sales(q):
    m = monthly()
    countries = query("SELECT * FROM vw_country_performance ORDER BY gross_revenue DESC")
    weekdays = query("""SELECT d.day_name, SUM(s.revenue) AS revenue, COUNT(DISTINCT s.invoice) AS orders
        FROM fact_sales s JOIN dim_date d ON s.date_key=d.date_key
        GROUP BY d.day_name ORDER BY MIN(EXTRACT(ISODOW FROM d.full_date))""")
    hours = query("""SELECT EXTRACT(HOUR FROM invoice_date)::int AS hour, SUM(revenue) AS revenue,
        COUNT(DISTINCT invoice) AS orders FROM fact_sales GROUP BY 1 ORDER BY 1""")
    complete = [r for r in m if not r.get("is_partial_month")]
    newest = complete[-1] if complete else {}
    return context(
        [card("Latest complete month", newest.get("sales_month"),"date"), card("Monthly revenue",newest.get("gross_revenue"),"money"),
         card("Monthly orders",newest.get("total_orders")), card("Markets",len(countries))],
        [chart("Monthly sales",m,"sales_month","gross_revenue","money","line","Last month may be incomplete."),
         chart("Revenue by weekday",weekdays,"day_name","revenue","money"),
         chart("Revenue by hour",hours,"hour","revenue","money"),chart("Top countries",countries[:10],"country_name","gross_revenue","money")],
        [table("Monthly performance",m,MONTH_COLS), table("Country performance",countries,[("Country","country_name","text"),("Revenue","gross_revenue","money"),("Orders","total_orders","int"),("Units","total_units","int"),("AOV","average_order_value","money")])],
        "Sales timestamps are historical. No live order stream is connected.")

def products(q):
    totals = query("""SELECT COUNT(DISTINCT s.product_key) AS products, SUM(s.revenue) AS revenue,
        SUM(s.quantity) AS units, COUNT(DISTINCT s.invoice) AS orders FROM fact_sales s
        JOIN dim_product p ON p.product_key=s.product_key WHERE p.stock_category='Merchandise Candidate'""")[0]
    top = query("SELECT * FROM vw_product_performance ORDER BY gross_revenue DESC LIMIT 10")
    rows = query("""SELECT * FROM vw_product_performance
        WHERE stock_code ILIKE %s OR description ILIKE %s ORDER BY gross_revenue DESC LIMIT 100""", (f"%{q}%",f"%{q}%"))
    abc = query("""WITH ordered AS (
          SELECT gross_revenue, SUM(gross_revenue) OVER (ORDER BY gross_revenue DESC, stock_code ROWS UNBOUNDED PRECEDING) AS running,
          SUM(gross_revenue) OVER () AS total FROM vw_product_performance
        ), classified AS (
          SELECT CASE WHEN (running-gross_revenue)/NULLIF(total,0)<0.8 THEN 'A'
          WHEN (running-gross_revenue)/NULLIF(total,0)<0.95 THEN 'B' ELSE 'C' END AS abc, gross_revenue FROM ordered
        ) SELECT abc, COUNT(*) AS products, SUM(gross_revenue) AS revenue FROM classified GROUP BY abc ORDER BY abc""")
    return context([card("Merchandise products",totals["products"]),card("Merchandise revenue",totals["revenue"],"money"),
        card("Merchandise units",totals["units"]),card("Merchandise orders",totals["orders"])],
        [chart("Top 10 products by gross revenue",top,"stock_code","gross_revenue","money"),chart("ABC revenue distribution",abc,"abc","revenue","money")],
        [table("ABC classification",abc,[("Class","abc","text"),("Products","products","int"),("Revenue","revenue","money")],
               "Threshold-crossing products are included in the preceding class."),
         table("Product catalog · up to 100 results",rows,[("Stock code","stock_code","text"),("Description","description","text"),("Revenue","gross_revenue","money"),("Units","total_units","int"),("Orders","total_orders","int")])],
        "Only merchandise candidates are included. Gross product revenue can include later-reversed purchases.", searchable=True)

def customers(q):
    metrics = query("""SELECT COUNT(*) AS customers, SUM(monetary) AS revenue,
       COUNT(*) FILTER (WHERE frequency>1) AS repeat_customers, AVG(monetary) AS avg_spend
       FROM vw_customer_rfm""")[0]
    freq = query("""WITH f AS (SELECT CASE WHEN frequency=1 THEN 'One-time' WHEN frequency<=5 THEN 'Occasional'
        WHEN frequency<=10 THEN 'Regular' WHEN frequency<=20 THEN 'Frequent' ELSE 'Highly frequent' END AS segment,
        monetary FROM vw_customer_rfm)
        SELECT segment, COUNT(*) AS customers, SUM(monetary) AS revenue FROM f GROUP BY segment ORDER BY MIN(CASE segment
        WHEN 'One-time' THEN 1 WHEN 'Occasional' THEN 2 WHEN 'Regular' THEN 3 WHEN 'Frequent' THEN 4 ELSE 5 END)""")
    rows = query("SELECT * FROM vw_customer_rfm WHERE customer_id::text ILIKE %s ORDER BY monetary DESC LIMIT 100",(f"%{q}%",))
    n=metrics["customers"] or 0
    return context([card("Identified customers",n),card("Identified revenue",metrics["revenue"],"money"),
        card("Repeat customers",metrics["repeat_customers"]),card("Repeat customer rate",metrics["repeat_customers"]/n if n else None,"ratio"),
        card("Average customer spending",metrics["avg_spend"],"money")],
        [chart("Purchase frequency",freq,"segment","customers"),chart("Revenue by frequency",freq,"segment","revenue","money")],
        [table("Customer directory · up to 100 results",rows,[("Customer ID","customer_id","text"),("Gross spending","monetary","money"),
            ("Orders","frequency","int"),("Recency (days)","recency","int"),("First purchase","first_purchase","date"),("Last purchase","last_purchase","date")])],
        "Unknown customer IDs are excluded from customer-level metrics.",searchable=True)

def segmentation(q):
    rfm=query("""SELECT customer_segment, COUNT(*) AS customers, SUM(monetary) AS revenue,
        AVG(recency) AS recency, AVG(frequency) AS frequency, AVG(monetary) AS monetary
        FROM vw_customer_segments GROUP BY customer_segment ORDER BY revenue DESC""")
    ml=query("SELECT * FROM vw_ml_cluster_profiles ORDER BY cluster")
    cross=query("""SELECT rfm_segment,ml_segment,COUNT(*) AS customers FROM customer_ml_segments
        GROUP BY rfm_segment,ml_segment ORDER BY rfm_segment,ml_segment""")
    return context([card("RFM customers",sum(r["customers"] for r in rfm)),card("RFM segments",len(rfm)),
        card("K-Means clusters",len(ml)),card("ML classified customers",sum(r["customers"] for r in ml))],
        [chart("RFM segment revenue",rfm,"customer_segment","revenue","money"),chart("ML cluster revenue",ml,"ml_segment","total_revenue","money")],
        [table("RFM profiles",rfm,[("Segment","customer_segment","text"),("Customers","customers","int"),("Gross revenue","revenue","money"),("Mean recency","recency","decimal"),("Mean frequency","frequency","decimal"),("Mean spend","monetary","money")]),
         table("ML cluster profiles",ml,[("Cluster","ml_segment","text"),("Customers","customers","int"),("Mean recency","average_recency","decimal"),("Mean frequency","average_frequency","decimal"),("Mean spend","average_monetary","money"),("Revenue","total_revenue","money")]),
         table("RFM vs ML cross-tab",cross,[("RFM segment","rfm_segment","text"),("ML cluster","ml_segment","text"),("Customers","customers","int")])],
        "K-Means uses log-transformed, standardized RFM features. Clusters describe historical behavior; they are not future churn predictions.")

def retention(q):
    # Build from the established sales warehouse. December 2011 is excluded as a partial month.
    rows=query("""WITH activity AS (
        SELECT DISTINCT s.customer_key,date_trunc('month',s.invoice_date)::date AS activity_month
        FROM fact_sales s JOIN vw_customer_rfm c ON c.customer_key=s.customer_key
        WHERE s.invoice_date < date '2011-12-01'
    ), firsts AS (SELECT customer_key,MIN(activity_month) AS cohort_month FROM activity GROUP BY customer_key),
    sizes AS (SELECT cohort_month,COUNT(*) AS cohort_size FROM firsts GROUP BY cohort_month),
    returns AS (SELECT f.cohort_month,a.activity_month,COUNT(*) AS active_customers
        FROM activity a JOIN firsts f USING(customer_key) GROUP BY 1,2)
    SELECT z.cohort_month, ((EXTRACT(YEAR FROM g.month)-EXTRACT(YEAR FROM z.cohort_month))*12
        +EXTRACT(MONTH FROM g.month)-EXTRACT(MONTH FROM z.cohort_month))::int AS month_number,
        z.cohort_size,COALESCE(r.active_customers,0) AS active_customers
    FROM sizes z CROSS JOIN LATERAL generate_series(z.cohort_month::timestamp,timestamp '2011-11-01',interval '1 month') AS g(month)
        LEFT JOIN returns r ON r.cohort_month=z.cohort_month AND r.activity_month=g.month::date
    ORDER BY 1,2""")
    cohorts={}
    offsets={}
    for r in rows:
        key=str(r["cohort_month"])[:7]
        offset=r["month_number"]
        size=r["cohort_size"]
        active=r["active_customers"]
        cohorts.setdefault(key,{"label":key,"size":size,"cells":{}})["cells"][offset]=active/size
        agg=offsets.setdefault(offset,[0,0]); agg[0]+=active; agg[1]+=size
    max_month=max(offsets,default=0)
    heatmap=[]
    for row in cohorts.values():
        heatmap.append({"label":row["label"],"size":row["size"],"cells":[{"label":number(row["cells"][i],"ratio"),"alpha":round(0.12+row["cells"][i]*0.78,2)} if i in row["cells"] else {"label":"—","alpha":0} for i in range(max_month+1)]})
    curve=[{"month":f"M{i}","retention":100*a/b if b else 0,"returning":a,"eligible":b} for i,(a,b) in sorted(offsets.items())]
    def rate(i):
        a,b=offsets.get(i,(0,0));return a/b if b else None
    return context([card("Cohorts",len(cohorts)),card("Cohort customers",sum(x["size"] for x in cohorts.values())),
        card("Month 1 retention",rate(1),"ratio"),card("Month 3 retention",rate(3),"ratio"),card("Month 12 retention",rate(12),"ratio")],
        [chart("Weighted cohort retention curve",curve,"month","retention","pct","line")],
        [table("Retention by cohort age",curve,[("Month","month","text"),("Eligible customers","eligible","int"),("Returning customers","returning","int"),("Retention","retention","pct")])],
        "Only complete months through November 2011 are included. Returning customers are active in that particular month, not cumulative.",
        heatmap=heatmap,heatmap_headers=list(range(max_month+1)))

@lru_cache(maxsize=8)
def read_csv_cached(path, stamp):
    with open(path,encoding="utf-8-sig",newline="") as f:
        return list(DictReader(f))

def csv_rows(name):
    path=Path(settings.BASE_DIR)/"reports"/"analytics"/name
    return read_csv_cached(str(path),path.stat().st_mtime_ns)

def basket(q):
    sizes=csv_rows("basket_size_analysis.csv")
    rules=csv_rows("association_rules.csv")
    with (Path(settings.BASE_DIR)/"reports"/"analytics"/"frequent_product_pairs.csv").open(encoding="utf-8-sig",newline="") as stream:
        from itertools import islice
        pairs=list(islice(DictReader(stream),10))
    report_path=Path(settings.BASE_DIR)/"reports"/"market_basket_report.json"
    with report_path.open(encoding="utf-8-sig") as stream:
        report=json.load(stream)
    baskets=sum(int(r["total_orders"]) for r in sizes)
    multi=baskets-next((int(r["total_orders"]) for r in sizes if r["basket_type"]=="Single Product"),0)
    weighted=sum(int(r["total_orders"])*float(r["average_unique_products"]) for r in sizes)/baskets if baskets else None
    def matches(r):
        return not q or q.casefold() in " ".join(r.get(k,"") for k in ("antecedent","antecedent_code","consequent","consequent_code")).casefold()
    selected=[r for r in rules if matches(r)][:100]
    top_pairs=[{**x,"pair":x["product_a_code"]+" + "+x["product_b_code"]} for x in pairs[:10]]
    return context([card("Total baskets",baskets),card("Multi-product baskets",multi/baskets if baskets else None,"ratio"),
        card("Average basket size",weighted,"decimal"),card("Product pairs",report["unique_product_pairs"]),
        card("Qualified rules",len(rules)),card("High-confidence rules",sum(float(r["confidence"])>=0.6 for r in rules))],
        [chart("Basket sizes",sizes,"basket_type","total_orders"),chart("Most frequent product pairs",top_pairs,"pair","pair_orders")],
        [table("Qualified association rules · up to 100 results",selected,[("Rank","rule_rank","int"),("If purchased","antecedent","text"),
            ("Also purchased","consequent","text"),("Orders","pair_orders","int"),("Support","support","ratio"),("Confidence","confidence","ratio"),("Lift","lift","decimal")])],
        "Historical full-period basket metrics; association is not causation. Search matches either product name or stock code. High confidence: at least 60%.",searchable=True)

def risk(q):
    k=query("SELECT * FROM vw_executive_kpis")[0]
    groups=query("""SELECT anomaly_status,COUNT(*) AS orders,SUM(order_revenue) AS revenue
        FROM vw_order_anomalies GROUP BY anomaly_status ORDER BY orders DESC""")
    flagged=[r for r in groups if r["anomaly_status"]!="Normal"]
    monthly_returns=query("SELECT * FROM vw_monthly_returns ORDER BY sales_month")
    top=query("SELECT * FROM vw_order_anomalies WHERE anomaly_status <> 'Normal' ORDER BY order_revenue DESC LIMIT 50")
    return context([card("Gross sales",k["gross_revenue"],"money"),card("Negative transaction value",k["negative_transaction_value"],"money"),
        card("Adjusted revenue estimate",k["adjusted_revenue_estimate"],"money"),card("Negative value ratio",k["negative_value_ratio_pct"],"pct"),
        card("Flagged orders",sum(r["orders"] for r in flagged)),card("Flagged gross revenue",sum(r["revenue"] for r in flagged),"money")],
        [chart("Monthly negative transaction value",monthly_returns,"sales_month","negative_transaction_value","money","line","December 2011 is partial."),
         chart("Order anomaly classifications",groups,"anomaly_status","orders")],
        [table("Monthly returns and cancellations",monthly_returns,[("Month","sales_month","date"),("Gross revenue","gross_revenue","money"),("Negative value","negative_transaction_value","money"),("Adjusted estimate","adjusted_revenue_estimate","money"),("Negative ratio","negative_value_ratio_pct","pct")]),
         table("Largest flagged orders",top,[("Invoice","invoice","text"),("Date","order_date","date"),("Revenue","order_revenue","money"),("Units","total_units","int"),("Classification","anomaly_status","text")])],
        "IQR outliers are review candidates, not confirmed fraud. Adjusted revenue is a reconciliation estimate, not audited net revenue.")

def forecast(q):
    weeks=query("SELECT * FROM vw_weekly_forecast_summary ORDER BY week_start")
    models=query("SELECT * FROM forecast_model_metrics ORDER BY wape_pct")
    recommendations=query("SELECT * FROM vw_inventory_recommendations ORDER BY four_week_forecast_units DESC")
    selected=next((r for r in models if r["is_selected"]),{})
    rows=[r for r in recommendations if not q or q.casefold() in (str(r.get("stock_code",""))+" "+str(r.get("description",""))).casefold()]
    forecasts=query("SELECT * FROM vw_demand_forecasts WHERE stock_code ILIKE %s OR description ILIKE %s ORDER BY week_start, stock_code LIMIT 200",(f"%{q}%",f"%{q}%"))
    return context([card("Products forecasted",len(recommendations)),card("Forecast horizon",len(weeks),"int","Weeks"),
        card("Forecast units",sum(r["total_forecast_units"] for r in weeks)),card("Selected model",selected.get("model"),"text"),
        card("Validation WAPE",selected.get("wape_pct"),"pct"),card("Planning stock target",sum(r["planning_stock_target"] for r in recommendations))],
        [chart("Forecasted weekly units",weeks,"week_start","total_forecast_units","int","line"),
         chart("Model evaluation · WAPE (lower is better)",models,"model","wape_pct","pct")],
        [table("Chronological validation metrics",models,[("Model","model","text"),("MAE","mae","decimal"),("RMSE","rmse","decimal"),("WAPE","wape_pct","pct"),("Selected","is_selected","text")]),
         table("Inventory planning scenarios",rows,[("Stock code","stock_code","text"),("Product","description","text"),("4-week forecast","four_week_forecast_units","int"),("Safety stock","estimated_safety_stock","int"),("Reorder point","estimated_reorder_point","int"),("Planning target","planning_stock_target","int"),("Priority","demand_priority","text")]),
         table("Product-level forecasts",forecasts,[("Week","week_start","date"),("Stock code","stock_code","text"),("Product","description","text"),("Forecast units","forecast_units","int"),("Model","model_name","text")])],
        "Historical forecasting exercise for December 2011, not today's demand. Moving Average won on WAPE; absolute error remains substantial. Stock targets are illustrative and depend on assumed lead time and service factor, not live inventory.",searchable=True)

BUILDERS={"overview":overview,"sales":sales,"products":products,"customers":customers,"segmentation":segmentation,
          "retention":retention,"basket":basket,"risk":risk,"forecast":forecast}
