"""Доступ до сховища даних bakery_dwh.

Підключення налаштовується змінними середовища DWH_HOST, DWH_PORT, DWH_USER,
DWH_PASSWORD, DWH_DB (або DWH_SOCKET). Якщо СУБД недоступна, дані читаються
з CSV-вивантажень (dwh/data, ml_models/data) – так застосунок можна запустити
без MariaDB. Усі запити з параметрами користувача – параметризовані.
"""
import os
from functools import lru_cache
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CSV_DWH = ROOT / "dwh" / "data"
CSV_DEMAND = ROOT / "ml_models" / "data" / "daily_demand.csv"

DEMAND_SQL = """
SELECT d.full_date, p.product_code, p.product_name, p.category,
       COALESCE(SUM(s.qty_ordered), 0) AS qty_ordered
FROM dim_date d
CROSS JOIN dim_product p
LEFT JOIN fact_sales s ON s.date_key = d.date_key AND s.product_key = p.product_key
WHERE d.full_date <= (SELECT MAX(d2.full_date) FROM fact_sales s2
                      JOIN dim_date d2 ON d2.date_key = s2.date_key)
GROUP BY d.full_date, p.product_code, p.product_name, p.category
ORDER BY p.product_code, d.full_date
"""

SALES_SQL = """
SELECT d.full_date, SUM(s.qty_delivered) AS qty_delivered, SUM(s.qty_returned) AS qty_returned,
       SUM(s.revenue_amount) AS revenue
FROM fact_sales s
JOIN dim_date d ON d.date_key = s.date_key
JOIN dim_product p ON p.product_key = s.product_key
WHERE p.product_code = %s AND d.full_date BETWEEN %s AND %s
GROUP BY d.full_date
ORDER BY d.full_date
"""

MONTHLY_SQL = """
SELECT CONCAT(d.year_num, '-', LPAD(d.month_num, 2, '0')) AS period, p.category,
       SUM(s.revenue_amount) AS revenue,
       SUM(s.revenue_amount) - SUM(s.cost_amount) AS gross_profit
FROM fact_sales s
JOIN dim_date d ON d.date_key = s.date_key
JOIN dim_product p ON p.product_key = s.product_key
GROUP BY d.year_num, d.month_num, p.category
ORDER BY period, p.category
"""


def _connect():
    import pymysql
    kw = dict(user=os.getenv("DWH_USER", "root"), password=os.getenv("DWH_PASSWORD", ""),
              database=os.getenv("DWH_DB", "bakery_dwh"), charset="utf8mb4", connect_timeout=3)
    sock = os.getenv("DWH_SOCKET")
    if sock:
        return pymysql.connect(unix_socket=sock, **kw)
    return pymysql.connect(host=os.getenv("DWH_HOST", "127.0.0.1"),
                           port=int(os.getenv("DWH_PORT", "3306")), **kw)


def _query(sql: str, params=None) -> pd.DataFrame:
    con = _connect()
    try:
        with con.cursor() as cur:
            cur.execute(sql, params)
            return pd.DataFrame(cur.fetchall(), columns=[c[0] for c in cur.description])
    finally:
        con.close()


@lru_cache(maxsize=1)
def source() -> str:
    """'mariadb', якщо сховище доступне, інакше 'csv'."""
    if os.getenv("DWH_FORCE_CSV") == "1":
        return "csv"
    try:
        _query("SELECT 1")
        return "mariadb"
    except Exception:
        return "csv"


def load_daily_demand() -> pd.DataFrame:
    if source() == "mariadb":
        df = _query(DEMAND_SQL)
    else:
        df = pd.read_csv(CSV_DEMAND)[["full_date", "product_code", "product_name", "category", "qty_ordered"]]
    df["full_date"] = pd.to_datetime(df["full_date"])
    df["qty_ordered"] = df["qty_ordered"].astype(float)
    return df


def products() -> pd.DataFrame:
    if source() == "mariadb":
        return _query("SELECT product_code, product_name, category, shelf_life_h, base_price, unit_cost "
                      "FROM dim_product ORDER BY product_key")
    return pd.read_csv(CSV_DWH / "dim_product.csv")[
        ["product_code", "product_name", "category", "shelf_life_h", "base_price", "unit_cost"]]


def _csv_sales() -> pd.DataFrame:
    s = pd.read_csv(CSV_DWH / "fact_sales.csv")
    d = pd.read_csv(CSV_DWH / "dim_date.csv", usecols=["date_key", "full_date"])
    d["year_month"] = d.full_date.str[:7]
    p = pd.read_csv(CSV_DWH / "dim_product.csv", usecols=["product_key", "product_code", "category"])
    return s.merge(d, on="date_key").merge(p, on="product_key")


def sales_by_period(product_code: str, date_from, date_to) -> pd.DataFrame:
    """Щоденні продажі продукту за період (параметризований запит)."""
    date_from, date_to = str(pd.Timestamp(date_from).date()), str(pd.Timestamp(date_to).date())
    if source() == "mariadb":
        df = _query(SALES_SQL, (product_code, date_from, date_to))
    else:
        s = _csv_sales()
        s = s[(s.product_code == product_code) & (s.full_date >= date_from) & (s.full_date <= date_to)]
        df = (s.groupby("full_date", as_index=False)
              .agg(qty_delivered=("qty_delivered", "sum"), qty_returned=("qty_returned", "sum"),
                   revenue=("revenue_amount", "sum")))
    if not df.empty:
        df["full_date"] = pd.to_datetime(df["full_date"])
        for c in ("qty_delivered", "qty_returned", "revenue"):
            df[c] = df[c].astype(float)
    return df


def monthly_revenue() -> pd.DataFrame:
    if source() == "mariadb":
        df = _query(MONTHLY_SQL)
    else:
        s = _csv_sales()
        s["gp"] = s.revenue_amount - s.cost_amount
        df = (s.groupby(["year_month", "category"], as_index=False)
              .agg(revenue=("revenue_amount", "sum"), gross_profit=("gp", "sum"))
              .rename(columns={"year_month": "period"}))
    df["revenue"] = df["revenue"].astype(float)
    df["gross_profit"] = df["gross_profit"].astype(float)
    return df
