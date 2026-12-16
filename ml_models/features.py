"""Формування ознак для моделі прогнозу попиту.

Використовуються лише лаги не менші за 7 днів, тому модель прогнозує попит
на кожен з 7 наступних днів напряму, без рекурсії.
"""
from datetime import date

import numpy as np
import pandas as pd

EASTER = {2025: date(2025, 4, 20), 2026: date(2026, 4, 12), 2027: date(2027, 5, 2)}
HOLIDAYS = {(1, 1), (3, 8), (6, 28), (8, 24), (10, 1), (12, 25)}
LAGS = (7, 14, 21, 28)
FEATURES_NUM = ["day_of_week", "month_num", "is_weekend", "is_holiday", "pre_new_year",
                "days_to_easter", "trend", "lag_7", "lag_14", "lag_21", "lag_28",
                "same_dow_mean_4w", "roll_mean_7_lag7", "roll_mean_28_lag7"]


def days_to_easter(d: pd.Timestamp) -> int:
    e = EASTER.get(d.year)
    if e is None:
        return 60
    k = (pd.Timestamp(e) - d).days
    return k if 0 <= k <= 60 else 60


def calendar_features(dates: pd.Series) -> pd.DataFrame:
    dates = pd.to_datetime(dates)
    out = pd.DataFrame({"full_date": dates})
    out["day_of_week"] = dates.dt.dayofweek + 1
    out["month_num"] = dates.dt.month
    out["is_weekend"] = (out["day_of_week"] >= 6).astype(int)
    out["is_holiday"] = [int((d.month, d.day) in HOLIDAYS or EASTER.get(d.year) == d.date()) for d in dates]
    out["pre_new_year"] = [int(d.month == 12 and (22 <= d.day <= 24 or d.day >= 29)) for d in dates]
    out["days_to_easter"] = [days_to_easter(d) for d in dates]
    out["trend"] = (dates - pd.Timestamp("2025-01-01")).dt.days
    return out


def build_features(history: pd.DataFrame, target_dates=None) -> pd.DataFrame:
    """history: full_date, product_code, qty_ordered (повний ряд без пропусків дат).

    Якщо target_dates задано – формує рядки для майбутніх дат (qty_ordered = NaN).
    """
    h = history[["full_date", "product_code", "qty_ordered"]].copy()
    h["full_date"] = pd.to_datetime(h["full_date"])
    if target_dates is not None:
        fut = pd.MultiIndex.from_product([pd.to_datetime(target_dates), h.product_code.unique()],
                                         names=["full_date", "product_code"]).to_frame(index=False)
        fut["qty_ordered"] = np.nan
        h = pd.concat([h, fut], ignore_index=True)
    h = h.sort_values(["product_code", "full_date"]).reset_index(drop=True)
    g = h.groupby("product_code")["qty_ordered"]
    for lag in LAGS:
        h[f"lag_{lag}"] = g.shift(lag)
    h["same_dow_mean_4w"] = h[[f"lag_{lag}" for lag in LAGS]].mean(axis=1)
    h["roll_mean_7_lag7"] = g.transform(lambda s: s.shift(7).rolling(7).mean())
    h["roll_mean_28_lag7"] = g.transform(lambda s: s.shift(7).rolling(28).mean())
    cal = calendar_features(h["full_date"]).drop(columns="full_date")
    h = pd.concat([h, cal], axis=1)
    return h


def to_matrix(frame: pd.DataFrame, products: list) -> pd.DataFrame:
    x = frame[FEATURES_NUM].astype(float).copy()
    for p in products:
        x[f"prod_{p}"] = (frame["product_code"] == p).astype(int)
    return x
