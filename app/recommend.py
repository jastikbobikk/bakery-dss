"""Формування плану виробництва з прогнозу за правилами регламенту
(knowledge_base/01_planuvannia_vyrobnytstva.md, 02_sezonni_podii.md)."""
import math
from datetime import date

import pandas as pd

SAFETY_BASE = 0.03          # базовий страховий запас
SAFETY_PRE_HOLIDAY = 0.05   # за 3 дні до Нового року, Різдва, Великодня
SAFETY_SHORT_LIFE = 0.02    # продукція з терміном зберігання 24 год
BATCH = {"Хліб": 240, "Батони": 240, "Булочки": 400, "Здоба": 400}
CAPACITY = 42               # 3 печі × 14 партій
CAPACITY_WARN = 38          # 90 % потужності
EASTER = {2025: date(2025, 4, 20), 2026: date(2026, 4, 12), 2027: date(2027, 5, 2)}


def is_pre_holiday(d) -> bool:
    d = pd.Timestamp(d).date()
    targets = [date(d.year, 1, 1), date(d.year + 1, 1, 1), date(d.year, 12, 25)]
    if d.year in EASTER:
        targets.append(EASTER[d.year])
    return any(0 < (t - d).days <= 3 for t in targets)


def safety_rate(d, shelf_life_h: int) -> float:
    if shelf_life_h <= 24:
        return SAFETY_SHORT_LIFE
    return SAFETY_PRE_HOLIDAY if is_pre_holiday(d) else SAFETY_BASE


SEASONAL = {"ZD-PAS": 14}   # паска: лише 14 днів до Великодня включно


def in_season(product_code: str, d) -> bool:
    if product_code not in SEASONAL:
        return True
    d = pd.Timestamp(d).date()
    e = EASTER.get(d.year)
    return e is not None and 0 <= (e - d).days < SEASONAL[product_code]


def production_plan(fc: pd.DataFrame, products: pd.DataFrame) -> pd.DataFrame:
    """fc: full_date, product_code, forecast → план випуску і кількість партій."""
    p = products.set_index("product_code")
    df = fc.copy()
    df["forecast"] = [f if in_season(c, d) else 0 for c, d, f in zip(df.product_code, df.full_date, df.forecast)]
    df["category"] = df.product_code.map(p["category"])
    df["shelf_life_h"] = df.product_code.map(p["shelf_life_h"]).astype(int)
    df["safety_pct"] = [100 * safety_rate(d, s) for d, s in zip(df.full_date, df.shelf_life_h)]
    df["plan_qty"] = [math.ceil(f * (1 + r / 100)) for f, r in zip(df.forecast, df.safety_pct)]
    df["batch_size"] = df.category.map(BATCH)
    df["batches"] = [math.ceil(q / b) if q > 0 else 0 for q, b in zip(df.plan_qty, df.batch_size)]
    return df


def capacity_check(plan: pd.DataFrame) -> pd.DataFrame:
    by_day = plan.groupby("full_date", as_index=False)["batches"].sum()
    by_day["load_pct"] = (100 * by_day.batches / CAPACITY).round(1)
    by_day["status"] = ["Перевищення потужності" if b > CAPACITY else
                        "Понад 90 % – погодити додаткову зміну" if b > CAPACITY_WARN else "У межах норми"
                        for b in by_day.batches]
    by_day["pre_holiday"] = by_day.full_date.map(is_pre_holiday)
    return by_day


def situation_query(plan: pd.DataFrame, check: pd.DataFrame) -> str:
    """Текстовий опис ситуації – запит до бази знань для RAG."""
    parts = ["план виробництва страховий запас партії"]
    if (check.batches > CAPACITY_WARN).any():
        parts.append("перевищення потужності 90 % додаткова зміна печі")
    if check.pre_holiday.any():
        parts.append("передсвяткові дні страховий запас свята")
    months = set(pd.to_datetime(plan.full_date).dt.month)
    if months & {6, 7, 8}:
        parts.append("літній період брак розстоювання")
    if months & {12, 1, 2}:
        parts.append("зимовий період новорічні свята попит")
    if "ZD-PAS" in set(plan.loc[plan.forecast > 0, "product_code"]):
        parts.append("паска Великдень замовлення")
    if (pd.to_datetime(plan.full_date).dt.dayofweek == 5).any():
        parts.append("субота підвищений попит сировина")
    return "; ".join(parts)
