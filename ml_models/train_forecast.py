"""Навчання моделі прогнозу денного попиту на продукцію за даними сховища.

Етапи: формування ознак -> вибір моделі на валідаційному періоді ->
оцінка на тестовому періоді -> навчання фінальної моделі на всіх даних.
"""
import json
from pathlib import Path

import joblib
import matplotlib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge

from features import build_features, to_matrix

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).parent
VAL_START, TEST_START = pd.Timestamp("2026-08-01"), pd.Timestamp("2026-10-01")
SEED = 42


def metrics(y, p):
    y, p = np.asarray(y, float), np.asarray(p, float)
    e = y - p
    nz = y > 0
    res = {"MAE": float(np.mean(np.abs(e))), "RMSE": float(np.sqrt(np.mean(e ** 2)))}
    res["WAPE_pct"] = float(100 * np.abs(e).sum() / y.sum()) if y.sum() > 0 else None
    res["MAPE_pct"] = float(100 * np.mean(np.abs(e[nz] / y[nz]))) if nz.any() else None
    ss = ((y - y.mean()) ** 2).sum()
    res["R2"] = float(1 - (e ** 2).sum() / ss) if ss > 0 else None
    return res


HOLIDAY_BACKTESTS = {
    "Новорічний період 2025 (15–31.12.2025)": ("2025-12-15", "2025-12-31"),
    "Великодній період 2026 (23.03–12.04.2026)": ("2026-03-23", "2026-04-12"),
}


def holiday_backtest(df, X, y, best):
    """Модель навчається лише на даних до початку святкового періоду і прогнозує його."""
    out = {}
    for title, (a, b) in HOLIDAY_BACKTESTS.items():
        a, b = pd.Timestamp(a), pd.Timestamp(b)
        tr, te = df.full_date < a, (df.full_date >= a) & (df.full_date <= b)
        m = candidates()[best].fit(X[tr], y[tr])
        out[title] = {"Середнє 4 однакових днів тижня": metrics(y[te], df.same_dow_mean_4w[te]),
                      "Наївна сезонна (lag 7)": metrics(y[te], df.lag_7[te]),
                      best: metrics(y[te], np.clip(m.predict(X[te]), 0, None))}
    return out


def candidates():
    return {
        "Ridge-регресія": Ridge(alpha=1.0),
        "Random Forest": RandomForestRegressor(n_estimators=300, min_samples_leaf=3, n_jobs=-1, random_state=SEED),
        "Gradient Boosting": HistGradientBoostingRegressor(max_iter=500, learning_rate=0.05, max_leaf_nodes=31,
                                                           l2_regularization=1.0, random_state=SEED),
    }


def main():
    hist = pd.read_csv(HERE / "data" / "daily_demand.csv", parse_dates=["full_date"])
    products = sorted(hist.product_code.unique())
    df = build_features(hist).dropna(subset=["lag_28", "roll_mean_28_lag7"]).reset_index(drop=True)
    X, y = to_matrix(df, products), df["qty_ordered"].values

    train, val, test = df.full_date < VAL_START, (df.full_date >= VAL_START) & (df.full_date < TEST_START), df.full_date >= TEST_START
    results = {"periods": {"train": [str(df.full_date[train].min().date()), str(df.full_date[train].max().date())],
                           "validation": [str(VAL_START.date()), str((TEST_START - pd.Timedelta(days=1)).date())],
                           "test": [str(TEST_START.date()), str(df.full_date.max().date())]},
               "rows": {"train": int(train.sum()), "validation": int(val.sum()), "test": int(test.sum())},
               "validation": {}, "test": {}}

    # базові моделі
    results["validation"]["Наївна сезонна (lag 7)"] = metrics(y[val], df.lag_7[val])
    results["validation"]["Середнє 4 однакових днів тижня"] = metrics(y[val], df.same_dow_mean_4w[val])
    fitted = {}
    for name, model in candidates().items():
        model.fit(X[train], y[train])
        results["validation"][name] = metrics(y[val], np.clip(model.predict(X[val]), 0, None))
        fitted[name] = model
    ml_names = list(candidates())
    best = min(ml_names, key=lambda k: results["validation"][k]["WAPE_pct"])
    results["best_model"] = best

    # тест: перенавчання на train+val
    trval = train | val
    test_preds = {"Наївна сезонна (lag 7)": df.lag_7[test].values,
                  "Середнє 4 однакових днів тижня": df.same_dow_mean_4w[test].values}
    for name in ml_names:
        m = candidates()[name].fit(X[trval], y[trval])
        test_preds[name] = np.clip(m.predict(X[test]), 0, None)
        if name == best:
            best_test_model = m
    for name, p in test_preds.items():
        results["test"][name] = metrics(y[test], p)

    # метрики найкращої моделі за продуктами
    t = df[test][["full_date", "product_code", "qty_ordered"]].copy()
    t["forecast"] = test_preds[best]
    per_prod = []
    for code, g in t.groupby("product_code"):
        mm = metrics(g.qty_ordered, g.forecast)
        per_prod.append({"product_code": code, "product_name": hist[hist.product_code == code].product_name.iloc[0],
                         "mean_daily_demand": float(g.qty_ordered.mean()), **mm})
    pd.DataFrame(per_prod).to_csv(HERE / "metrics_by_product.csv", index=False)
    t.to_csv(HERE / "test_predictions.csv", index=False)

    results["holiday_backtest"] = holiday_backtest(df, X, y, best)

    # важливість ознак
    imp = permutation_importance(best_test_model, X[test], y[test], n_repeats=5, random_state=SEED,
                                 scoring="neg_mean_absolute_error")
    fi = pd.Series(imp.importances_mean, index=X.columns)
    fi = fi[~fi.index.str.startswith("prod_")].sort_values(ascending=False)
    results["feature_importance_MAE_increase"] = {k: float(v) for k, v in fi.head(10).items()}

    # фінальна модель на всіх даних
    final = candidates()[best].fit(X, y)
    joblib.dump({"model": final, "products": products, "model_name": best,
                 "trained_until": str(df.full_date.max().date())}, HERE / "demand_model.joblib")
    (HERE / "metrics.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    plot(t, hist, fi.head(10), best)
    print(json.dumps({k: results[k] for k in ("best_model", "rows")}, ensure_ascii=False))
    blocks = [("validation", results["validation"]), ("test", results["test"])] + list(results["holiday_backtest"].items())
    for part, block in blocks:
        print(part)
        for name, mm in block.items():
            print(f"  {name:32s} MAE={mm['MAE']:7.1f}  WAPE={mm['WAPE_pct']:5.2f}%  R2={mm['R2']:.4f}")


def plot(t, hist, fi, best):
    plt.rcParams["font.family"] = "DejaVu Sans"
    names = hist.drop_duplicates("product_code").set_index("product_code").product_name
    fig, axes = plt.subplots(2, 1, figsize=(11, 6.5), sharex=True)
    for ax, code in zip(axes, ["BR-UKR", "BL-KRU"]):
        g = t[t.product_code == code]
        ax.plot(g.full_date, g.qty_ordered, color="#1f4e79", lw=1.8, label="Фактичний попит")
        ax.plot(g.full_date, g.forecast, color="#c55a11", lw=1.8, ls="--", label=f"Прогноз ({best})")
        ax.set_title(names[code], fontsize=11)
        ax.set_ylabel("шт/день")
        ax.grid(alpha=0.3)
        ax.legend(loc="upper left", fontsize=9)
    fig.tight_layout()
    fig.savefig(HERE / "forecast_vs_actual.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 4.2))
    fi.sort_values().plot.barh(ax=ax, color="#2e75b6")
    ax.set_xlabel("Зростання MAE у разі перемішування ознаки, шт")
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(HERE / "feature_importance.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    main()
