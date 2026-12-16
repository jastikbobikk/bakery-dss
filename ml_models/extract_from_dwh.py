"""Вивантаження денного попиту за продуктами зі сховища даних bakery_dwh.

Параметри підключення задаються змінними середовища:
DWH_HOST (за замовчуванням 127.0.0.1), DWH_PORT (3306), DWH_USER (root), DWH_PASSWORD, DWH_DB (bakery_dwh).
Результат: ml_models/data/daily_demand.csv
"""
import os
from pathlib import Path

import pandas as pd
import pymysql

QUERY = """
SELECT d.full_date, p.product_code, p.product_name, p.category,
       COALESCE(SUM(f.qty_ordered), 0) AS qty_ordered,
       d.day_of_week, d.month_num, d.is_weekend, d.is_holiday
FROM dim_date d
CROSS JOIN dim_product p
LEFT JOIN fact_sales f ON f.date_key = d.date_key AND f.product_key = p.product_key
WHERE d.full_date <= (SELECT MAX(dd.full_date) FROM fact_sales fs JOIN dim_date dd ON dd.date_key = fs.date_key)
GROUP BY d.full_date, p.product_code, p.product_name, p.category, d.day_of_week, d.month_num, d.is_weekend, d.is_holiday
ORDER BY p.product_code, d.full_date
"""


def connect():
    kw = dict(user=os.getenv("DWH_USER", "root"), password=os.getenv("DWH_PASSWORD", ""),
              database=os.getenv("DWH_DB", "bakery_dwh"), charset="utf8mb4")
    sock = os.getenv("DWH_SOCKET")
    if sock:
        return pymysql.connect(unix_socket=sock, **kw)
    return pymysql.connect(host=os.getenv("DWH_HOST", "127.0.0.1"), port=int(os.getenv("DWH_PORT", "3306")), **kw)


def main():
    with connect() as con, con.cursor() as cur:
        cur.execute(QUERY)
        df = pd.DataFrame(cur.fetchall(), columns=[c[0] for c in cur.description])
    out = Path(__file__).parent / "data"
    out.mkdir(exist_ok=True)
    df.to_csv(out / "daily_demand.csv", index=False)
    print(f"Вивантажено {len(df)} рядків ({df.product_code.nunique()} продуктів, "
          f"{df.full_date.min()} – {df.full_date.max()})")


if __name__ == "__main__":
    main()
