"""Сценарне тестування СППР (ЛР6): відтворюваний прогін сценаріїв, результати – docs/scenario_results.json."""
import json
import os
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import data_access as da  # noqa: E402
import forecast as fc  # noqa: E402
import rag  # noqa: E402
import recommend as rc  # noqa: E402


def run_cutoff(h, products, cutoff):
    f = fc.forecast(h[h.full_date <= cutoff], 7)
    plan = rc.production_plan(f, products)
    chk = rc.capacity_check(plan)
    res = {"cutoff": cutoff, "retrained": f.attrs["retrained"],
           "forecast_total": int(plan.forecast.sum()), "plan_total": int(plan.plan_qty.sum()),
           "batches_by_day": {str(d.date()): int(b) for d, b in zip(chk.full_date, chk.batches)},
           "warnings": int((chk.batches > rc.CAPACITY_WARN).sum()),
           "pre_holiday_days": [str(d.date()) for d in chk.full_date[chk.pre_holiday]]}
    m = plan.merge(h[["full_date", "product_code", "qty_ordered"]], on=["full_date", "product_code"])
    if len(m):
        res["actual_total"] = int(m.qty_ordered.sum())
        res["wape_product_day"] = round(100 * (m.forecast - m.qty_ordered).abs().sum() / m.qty_ordered.sum(), 2)
        g = m.groupby("full_date")[["forecast", "qty_ordered"]].sum()
        res["wape_total_day"] = round(100 * (g.forecast - g.qty_ordered).abs().sum() / g.qty_ordered.sum(), 2)
        ideal = rc.production_plan(m[["full_date", "product_code", "qty_ordered"]]
                                   .rename(columns={"qty_ordered": "forecast"}), products)
        res["batches_if_perfect_forecast"] = {str(d.date()): int(b) for d, b in
                                              ideal.groupby("full_date").batches.sum().items()}
        pas = m[m.product_code == "ZD-PAS"]
        if pas.qty_ordered.sum() > 0:
            res["paska"] = {"forecast": int(pas.forecast.sum()), "actual": int(pas.qty_ordered.sum())}
    return res


def main():
    h, products = da.load_daily_demand(), da.products()
    out = {"source": da.source(),
           "S1_current": run_cutoff(h, products, str(h.full_date.max().date())),
           "S2_new_year_2025": run_cutoff(h, products, "2025-12-21"),
           "S3_easter_2026": run_cutoff(h, products, "2026-04-05"),
           "S4_regular_week": run_cutoff(h, products, "2026-11-23")}
    os.environ["DWH_FORCE_CSV"] = "1"
    da.source.cache_clear()
    f_csv = fc.forecast(da.load_daily_demand(), 7)
    f_db = fc.forecast(h, 7)
    out["S5_csv_fallback"] = {"source": da.source(), "identical_to_db": bool((f_csv.forecast.values == f_db.forecast.values).all())}
    try:
        fc.forecast(h, 8)
        out["S6_invalid_horizon"] = "прийнято (помилка)"
    except ValueError as e:
        out["S6_invalid_horizon"] = f"відхилено: {e}"
    qs = ["Скільки партій можна випекти за добу?", "Що робити, якщо брак перевищує норму?",
          "Коли приймаються замовлення на паски?", "Яка знижка для торговельних мереж?",
          "Чи можна повертати багет?"]
    out["S7_rag"] = [{"q": q, "top": [s["title"].split(": ")[-1] for s in rag.answer(q)["sources"]],
                      "mode": rag.answer(q)["mode"]} for q in qs]
    (ROOT / "docs" / "scenario_results.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
