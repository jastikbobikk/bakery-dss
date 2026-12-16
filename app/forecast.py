"""Прогноз попиту на 1–7 днів після останньої дати історії (модель з ml_models)."""
import sys
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ml_models"))
from features import build_features, to_matrix  # noqa: E402

MODEL_PATH = ROOT / "ml_models" / "demand_model.joblib"
MAX_HORIZON = 7  # мінімальний лаг ознак = 7 днів


@lru_cache(maxsize=1)
def load_model() -> dict:
    return joblib.load(MODEL_PATH)


def model_for(history: pd.DataFrame, last: pd.Timestamp):
    """Збережена модель, якщо її навчено не пізніше за last; інакше – модель того ж типу,
    перенавчена лише на даних до last (чесна ретроспективна перевірка, ~1–2 с)."""
    bundle = load_model()
    if last >= pd.Timestamp(bundle["trained_until"]):
        return bundle["model"], False
    df = build_features(history[history.full_date <= last]).dropna(subset=["lag_28", "roll_mean_28_lag7"])
    return clone(bundle["model"]).fit(to_matrix(df, bundle["products"]), df["qty_ordered"]), True


def forecast(history: pd.DataFrame, horizon: int = 7) -> pd.DataFrame:
    """Повертає full_date, product_code, forecast для horizon днів після останньої дати history.

    Якщо остання дата history раніша за дату навчання збереженої моделі (ретроспективний
    режим), модель перенавчається лише на history, щоб прогноз не «бачив» майбутнього.
    """
    if not 1 <= horizon <= MAX_HORIZON:
        raise ValueError(f"Горизонт прогнозу має бути від 1 до {MAX_HORIZON} днів")
    bundle = load_model()
    history = history.copy()
    history["full_date"] = pd.to_datetime(history["full_date"])
    last = history["full_date"].max()
    model, retrained = model_for(history, last)
    dates = pd.date_range(last + pd.Timedelta(days=1), periods=horizon, freq="D")
    feats = build_features(history, target_dates=dates)
    fut = feats[feats.full_date.isin(dates)].copy()
    pred = model.predict(to_matrix(fut, bundle["products"]))
    fut["forecast"] = np.clip(pred, 0, None).round().astype(int)
    names = history.drop_duplicates("product_code").set_index("product_code")
    for col in ("product_name", "category"):
        if col in names:
            fut[col] = fut.product_code.map(names[col])
    out = fut[["full_date", "product_code"] + [c for c in ("product_name", "category") if c in fut]
              + ["forecast"]].sort_values(["full_date", "product_code"]).reset_index(drop=True)
    out.attrs["retrained"] = retrained
    return out
