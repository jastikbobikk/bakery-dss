"""Генерація тестових даних для сховища даних ТОВ «Хлібний дім».

Дані синтетичні (seed = 2026): відтворюють типові закономірності продажів
хлібобулочних виробів — тижневу сезонність, свята, Великдень, зростання цін.
Результат: CSV-файли у dwh/data та SQL-скрипт 02_load_data.sql.
"""
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 2026
START, END_FACTS, END_DIM = date(2025, 1, 1), date(2026, 11, 30), date(2026, 12, 31)
OUT = Path(__file__).parent
rng = np.random.default_rng(SEED)

PRODUCTS = [
    # код, назва, категорія, вага г, термін зберігання год, ціна грн, собівартість грн
    ("BR-UKR", "Хліб «Український»", "Хліб", 950, 72, 38.0, 22.5),
    ("BR-DAR", "Хліб «Дарницький»", "Хліб", 700, 72, 32.0, 18.9),
    ("BR-PSH", "Хліб пшеничний формовий", "Хліб", 600, 48, 30.0, 17.2),
    ("BR-BOR", "Хліб «Бородинський»", "Хліб", 400, 96, 36.0, 21.0),
    ("BT-NAR", "Батон «Нарізний»", "Батони", 500, 48, 31.0, 17.6),
    ("BT-STU", "Батон «Студентський»", "Батони", 400, 48, 28.0, 15.8),
    ("BT-BAG", "Багет французький", "Батони", 300, 24, 33.0, 17.9),
    ("BL-MAK", "Булочка з маком", "Булочки", 100, 48, 14.0, 7.4),
    ("BL-KRU", "Круасан вершковий", "Булочки", 70, 48, 22.0, 11.9),
    ("BL-ROD", "Здобна булочка з родзинками", "Булочки", 120, 48, 16.0, 8.6),
    ("ZD-PLT", "Плетінка з повидлом", "Здоба", 350, 72, 45.0, 25.1),
    ("ZD-PAS", "Паска святкова", "Здоба", 500, 120, 120.0, 61.0),
]
CUSTOMER_TYPES = {
    "Торговельна мережа": dict(n=6, scale=(35, 90), p_order=1.00, disc=(0.05, 0.08)),
    "Магазин": dict(n=12, scale=(8, 30), p_order=0.86, disc=(0.0, 0.03)),
    "Заклад харчування": dict(n=6, scale=(4, 16), p_order=0.72, disc=(0.0, 0.05)),
}
CITIES = [("Київ", "Дарницький"), ("Київ", "Оболонський"), ("Київ", "Голосіївський"),
          ("Київ", "Шевченківський"), ("Бровари", "—"), ("Бориспіль", "—"), ("Ірпінь", "—")]
EASTER = {2025: date(2025, 4, 20), 2026: date(2026, 4, 12)}
HOLIDAYS = {
    date(2025, 1, 1): "Новий рік", date(2025, 3, 8): "Міжнародний жіночий день",
    date(2025, 4, 20): "Великдень", date(2025, 6, 8): "Трійця",
    date(2025, 6, 28): "День Конституції", date(2025, 8, 24): "День Незалежності",
    date(2025, 10, 1): "День захисників і захисниць", date(2025, 12, 25): "Різдво",
    date(2026, 1, 1): "Новий рік", date(2026, 3, 8): "Міжнародний жіночий день",
    date(2026, 4, 12): "Великдень", date(2026, 5, 31): "Трійця",
    date(2026, 6, 28): "День Конституції", date(2026, 8, 24): "День Незалежності",
    date(2026, 10, 1): "День захисників і захисниць", date(2026, 12, 25): "Різдво",
}
DOW_FACTOR = [0.95, 0.95, 1.00, 1.00, 1.15, 1.25, 0.90]
MONTHS = ["Січень", "Лютий", "Березень", "Квітень", "Травень", "Червень", "Липень",
          "Серпень", "Вересень", "Жовтень", "Листопад", "Грудень"]
DAYS = ["Понеділок", "Вівторок", "Середа", "Четвер", "П'ятниця", "Субота", "Неділя"]


def season(m: int) -> str:
    return ["Зима", "Зима", "Весна", "Весна", "Весна", "Літо", "Літо", "Літо",
            "Осінь", "Осінь", "Осінь", "Зима"][m - 1]


def price_index(d: date) -> float:
    return 1.07 if d >= date(2026, 3, 1) else 1.0


def demand_factor(d: date, category: str, code: str, ctype: str) -> float:
    f = DOW_FACTOR[d.weekday()]
    if ctype == "Заклад харчування" and d.weekday() >= 5:
        f *= 1.15
    f *= {12: 1.05, 1: 1.03, 2: 1.03, 6: 0.92, 7: 0.88, 8: 0.90}.get(d.month, 1.0)
    f *= 1 + 0.05 * (d - START).days / 365
    if (d.month == 12 and d.day >= 29) or (d.month == 12 and 22 <= d.day <= 24):
        f *= 1.35 if category in ("Хліб", "Батони") else 1.5
    days_to_easter = (EASTER.get(d.year, date(1900, 1, 1)) - d).days
    if code == "ZD-PAS":
        return 0.0 if not 0 <= days_to_easter <= 13 else 6.0 + 3.0 * (13 - days_to_easter)
    if 0 <= days_to_easter <= 6 and category == "Здоба":
        f *= 1.4
    return f


def main() -> None:
    (OUT / "data").mkdir(exist_ok=True)
    # ---------- dim_date ----------
    dates = [START + timedelta(i) for i in range((END_DIM - START).days + 1)]
    dim_date = pd.DataFrame({
        "date_key": [int(d.strftime("%Y%m%d")) for d in dates],
        "full_date": dates,
        "day_of_month": [d.day for d in dates],
        "day_of_week": [d.isoweekday() for d in dates],
        "day_name": [DAYS[d.weekday()] for d in dates],
        "is_weekend": [int(d.weekday() >= 5) for d in dates],
        "week_of_year": [d.isocalendar()[1] for d in dates],
        "month_num": [d.month for d in dates],
        "month_name": [MONTHS[d.month - 1] for d in dates],
        "quarter_num": [(d.month - 1) // 3 + 1 for d in dates],
        "year_num": [d.year for d in dates],
        "season": [season(d.month) for d in dates],
        "is_holiday": [int(d in HOLIDAYS) for d in dates],
        "holiday_name": [HOLIDAYS.get(d, None) for d in dates],
    })
    # ---------- dim_product ----------
    dim_product = pd.DataFrame(PRODUCTS, columns=["product_code", "product_name", "category",
                                                  "weight_g", "shelf_life_h", "base_price", "unit_cost"])
    dim_product.insert(0, "product_key", range(1, len(PRODUCTS) + 1))
    # ---------- dim_customer ----------
    rows, key = [], 1
    for ctype, cfg in CUSTOMER_TYPES.items():
        prefix = {"Торговельна мережа": "Мережа «Смачний кошик»",
                  "Магазин": "Магазин «Колосок»", "Заклад харчування": "Кав'ярня «Ранок»"}[ctype]
        for i in range(cfg["n"]):
            city, district = CITIES[rng.integers(len(CITIES))]
            rows.append(dict(customer_key=key, customer_code=f"C{key:03d}",
                             customer_name=f"{prefix} №{i + 1}", customer_type=ctype,
                             city=city, district=district,
                             contract_discount=round(float(rng.uniform(*cfg["disc"])), 3)))
            key += 1
    dim_customer = pd.DataFrame(rows)

    # асортимент і базовий попит клієнтів
    assort = {}
    for c in dim_customer.itertuples():
        cfg = CUSTOMER_TYPES[c.customer_type]
        for p in dim_product.itertuples():
            prob = {"Торговельна мережа": 0.95, "Магазин": 0.6,
                    "Заклад харчування": 0.75 if p.category in ("Булочки", "Батони") else 0.25}[c.customer_type]
            if p.product_code == "ZD-PAS":
                prob = 0.9 if c.customer_type != "Заклад харчування" else 0.2
            if rng.random() < prob:
                base = rng.uniform(*cfg["scale"])
                if p.category in ("Булочки",) and c.customer_type == "Заклад харчування":
                    base *= 1.8
                assort[(c.customer_key, p.product_key)] = base

    # ---------- fact_sales ----------
    sales = []
    fact_days = [d for d in dates if d <= END_FACTS]
    prod_by_key = dim_product.set_index("product_key")
    cust_by_key = dim_customer.set_index("customer_key")
    for d in fact_days:
        dk = int(d.strftime("%Y%m%d"))
        pidx = price_index(d)
        for (ck, pk), base in assort.items():
            c = cust_by_key.loc[ck]
            if rng.random() > CUSTOMER_TYPES[c.customer_type]["p_order"]:
                continue
            p = prod_by_key.loc[pk]
            lam = base * demand_factor(d, p.category, p.product_code, c.customer_type)
            if p.product_code == "ZD-PAS":
                lam = base / 25 * demand_factor(d, p.category, p.product_code, c.customer_type)
            if lam <= 0:
                continue
            ordered = int(rng.poisson(lam))
            if ordered == 0:
                continue
            delivered = ordered if rng.random() > 0.01 else int(ordered * rng.uniform(0.8, 0.95))
            ret_rate = {"Хліб": 0.03, "Батони": 0.035}.get(p.category, 0.02) if c.customer_type == "Магазин" else 0.0
            returned = int(rng.binomial(delivered, ret_rate)) if ret_rate else 0
            price = round(p.base_price * pidx, 2)
            gross = (delivered - returned) * price
            disc = round(gross * c.contract_discount, 2)
            sales.append((dk, pk, ck, ordered, delivered, returned, price,
                          round(gross - disc, 2), disc, round((delivered - returned) * p.unit_cost * pidx, 2)))
    fact_sales = pd.DataFrame(sales, columns=["date_key", "product_key", "customer_key", "qty_ordered",
                                              "qty_delivered", "qty_returned", "unit_price",
                                              "revenue_amount", "discount_amount", "cost_amount"])
    fact_sales.insert(0, "sales_id", range(1, len(fact_sales) + 1))

    # ---------- fact_production ----------
    daily = fact_sales.groupby(["date_key", "product_key"], as_index=False)["qty_delivered"].sum()
    prod_rows = []
    for r in daily.itertuples():
        p = prod_by_key.loc[r.product_key]
        d = pd.to_datetime(str(r.date_key)).date()
        planned = int(round(r.qty_delivered * 1.03))
        produced = int(round(planned * rng.normal(1.0, 0.012)))
        defect_p = 0.012 + (0.01 if d.month in (7, 8) else 0) + (0.008 if p.category == "Здоба" else 0)
        defect = int(rng.binomial(produced, defect_p))
        batch_size = 240 if p.category in ("Хліб", "Батони") else 400
        batches = max(1, int(np.ceil(produced / batch_size)))
        raw = round(produced * p.unit_cost * price_index(d) * 0.68, 2)
        energy = round(batches * (410 if d < date(2025, 10, 1) else 455), 2)
        prod_rows.append((r.date_key, r.product_key, planned, produced, defect, batches, raw, energy))
    fact_production = pd.DataFrame(prod_rows, columns=["date_key", "product_key", "qty_planned",
                                                       "qty_produced", "qty_defect", "batches_count",
                                                       "raw_material_cost", "energy_cost"])
    fact_production.insert(0, "production_id", range(1, len(fact_production) + 1))

    tables = dict(dim_date=dim_date, dim_product=dim_product, dim_customer=dim_customer,
                  fact_sales=fact_sales, fact_production=fact_production)
    for name, df in tables.items():
        df.to_csv(OUT / "data" / f"{name}.csv", index=False)
    write_sql(tables)
    for name, df in tables.items():
        print(f"{name:16s} {len(df):7d} rows")


def sql_value(v) -> str:
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "NULL"
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    if isinstance(v, (float, np.floating)):
        return repr(round(float(v), 4))
    return "'" + str(v).replace("\\", "\\\\").replace("'", "''") + "'"


def write_sql(tables: dict) -> None:
    lines = ["-- Наповнення сховища даних bakery_dwh тестовими даними (згенеровано generate_data.py)",
             "USE bakery_dwh;", "SET FOREIGN_KEY_CHECKS = 0;", "SET autocommit = 0;"]
    for name, df in tables.items():
        lines.append(f"TRUNCATE TABLE {name};")
        cols = ", ".join(df.columns)
        recs = df.astype(object).where(df.notna(), None).values.tolist()
        for i in range(0, len(recs), 1000):
            chunk = ",\n".join("(" + ", ".join(sql_value(v) for v in r) + ")" for r in recs[i:i + 1000])
            lines.append(f"INSERT INTO {name} ({cols}) VALUES\n{chunk};")
    lines += ["COMMIT;", "SET FOREIGN_KEY_CHECKS = 1;", "SET autocommit = 1;"]
    (OUT / "02_load_data.sql").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
