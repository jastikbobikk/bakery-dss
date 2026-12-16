"""СППР «Хлібний дім»: прогноз попиту, план виробництва, рекомендації з бази знань.

Запуск:  streamlit run app/main.py
"""
import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import data_access as da  # noqa: E402
import forecast as fc  # noqa: E402
import rag  # noqa: E402
import recommend as rc  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
st.set_page_config(page_title="СППР «Хлібний дім»", page_icon="🍞", layout="wide")


@st.cache_data(show_spinner="Завантаження даних зі сховища…")
def demand():
    return da.load_daily_demand()


@st.cache_data
def products():
    return da.products()


@st.cache_data(show_spinner="Розрахунок прогнозу…")
def make_plan(cutoff: str, horizon: int):
    h = demand()
    f = fc.forecast(h[h.full_date <= cutoff], horizon)
    plan = rc.production_plan(f, products())
    return plan, rc.capacity_check(plan)


h = demand()
last_date = h.full_date.max().date()
first_date = (h.full_date.min() + pd.Timedelta(days=35)).date()

try:  # дату можна передати в посиланні: ?cutoff=2025-12-21
    qp_cutoff = min(max(pd.Timestamp(st.query_params.get("cutoff", str(last_date))).date(), first_date), last_date)
except ValueError:
    qp_cutoff = last_date

with st.sidebar:
    st.header("Параметри")
    cutoff = st.date_input("Дата формування прогнозу", value=qp_cutoff, min_value=first_date,
                           max_value=last_date, format="DD.MM.YYYY",
                           help="Прогноз будується на дні після цієї дати. Дата в минулому – режим "
                                "ретроспективної перевірки: план порівнюється з фактичним попитом.")
    horizon = st.slider("Горизонт прогнозу, днів", 1, fc.MAX_HORIZON, 7)
    st.caption(f"Джерело даних: **{'MariaDB (bakery_dwh)' if da.source() == 'mariadb' else 'CSV-вивантаження'}**  \n"
               f"Історія: {h.full_date.min():%d.%m.%Y} – {last_date:%d.%m.%Y}  \n"
               f"Модель: {fc.load_model()['model_name']}")

plan, check = make_plan(str(cutoff), horizon)
st.title("СППР планування виробництва ТОВ «Хлібний дім»")
tab1, tab2, tab3, tab4 = st.tabs(["📈 Прогноз і план", "💡 Рекомендації (RAG)", "🗄️ Аналітика сховища", "ℹ️ Про модель"])

with tab1:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Прогноз попиту, шт", f"{plan.forecast.sum():,}".replace(",", " "))
    c2.metric("План випуску, шт", f"{plan.plan_qty.sum():,}".replace(",", " "))
    c3.metric("Макс. партій за добу", f"{check.batches.max()} / {rc.CAPACITY}")
    c4.metric("Дні з навантаженням > 90 %", int((check.batches > rc.CAPACITY_WARN).sum()))

    hist = h[(h.full_date > pd.Timestamp(cutoff) - pd.Timedelta(days=28)) & (h.full_date <= str(cutoff))]
    chart = hist.groupby("full_date").qty_ordered.sum().rename("Фактичний попит").to_frame()
    fsum = plan.groupby("full_date").forecast.sum().rename("Прогноз")
    actual = h[h.full_date.isin(fsum.index)].groupby("full_date").qty_ordered.sum()
    chart = chart.join(fsum, how="outer")
    if len(actual):
        chart.loc[actual.index, "Фактичний попит"] = actual
    st.subheader("Сумарний попит: 28 днів історії і прогноз")
    st.line_chart(chart, height=300)
    if len(actual) == len(fsum):
        mm = plan.merge(h[["full_date", "product_code", "qty_ordered"]], on=["full_date", "product_code"])
        wape = 100 * (mm.forecast - mm.qty_ordered).abs().sum() / mm.qty_ordered.sum()
        wape_total = 100 * (fsum - actual).abs().sum() / actual.sum()
        st.info(f"Ретроспективна перевірка: фактичний попит за прогнозний період відомий. "
                f"Модель перенавчено лише на даних до {cutoff:%d.%m.%Y}, щоб прогноз не використовував "
                f"майбутні значення. Похибка прогнозу WAPE: за продуктами – **{wape:.2f} %**, "
                f"сумарного попиту за днями – **{wape_total:.2f} %**.")

    st.subheader("Завантаження печей")
    dow = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Нд"]
    view = check.assign(full_date=[f"{dow[d.dayofweek]} {d:%d.%m.%Y}" for d in check.full_date],
                        pre_holiday=check.pre_holiday.map({True: "так", False: ""}))
    view.columns = ["Дата", "Партій", "Завантаження, %", "Статус", "Передсвятковий день"]
    st.dataframe(view, hide_index=True, use_container_width=True)

    st.subheader("План виробництва за продуктами")
    metric = st.radio("Показник", ["План випуску, шт", "Кількість партій", "Прогноз попиту, шт"], horizontal=True)
    col = {"План випуску, шт": "plan_qty", "Кількість партій": "batches", "Прогноз попиту, шт": "forecast"}[metric]
    pv = plan.pivot_table(index=["product_code", "product_name"], columns="full_date", values=col, aggfunc="sum")
    pv.columns = [d.strftime("%d.%m") for d in pv.columns]
    st.dataframe(pv, use_container_width=True)
    st.download_button("Завантажити план (CSV)", plan.to_csv(index=False).encode("utf-8-sig"),
                       file_name=f"plan_{cutoff}.csv", mime="text/csv")

with tab2:
    st.subheader("Рекомендації на основі регламентів підприємства")
    auto_q = rc.situation_query(plan, check)
    st.caption("Запит сформовано автоматично за поточним планом (свята, завантаження, сезон, день тижня):")
    q = st.text_area("Запит до бази знань", value=auto_q, height=80)
    k = st.slider("Кількість фрагментів для контексту", 1, 5, 3)
    if st.button("Сформувати рекомендацію", type="primary") or "rag_res" not in st.session_state:
        st.session_state.rag_res = rag.answer(q, k=k)
    res = st.session_state.rag_res
    st.markdown(f"**Режим генерації:** {res['mode']}")
    st.markdown(res["answer"])
    st.markdown("**Знайдені фрагменти бази знань**")
    st.dataframe(pd.DataFrame(res["sources"]).rename(
        columns={"source": "Файл", "title": "Розділ", "score": "Подібність"}), hide_index=True, use_container_width=True)

with tab3:
    st.subheader("Виручка за місяцями за категоріями, грн")
    m = da.monthly_revenue().pivot_table(index="period", columns="category", values="revenue")
    st.bar_chart(m, height=320)
    st.subheader("Продажі продукту за період")
    pr = products()
    cA, cB, cC = st.columns([2, 1, 1])
    code = cA.selectbox("Продукт", pr.product_code, format_func=lambda c: pr.set_index("product_code").product_name[c])
    d_from = cB.date_input("З", value=last_date - pd.Timedelta(days=30), format="DD.MM.YYYY", key="from")
    d_to = cC.date_input("По", value=last_date, format="DD.MM.YYYY", key="to")
    s = da.sales_by_period(code, d_from, d_to)
    if s.empty:
        st.warning("За обраний період продажів немає.")
    else:
        st.line_chart(s.set_index("full_date")[["qty_delivered", "qty_returned"]]
                      .rename(columns={"qty_delivered": "Поставлено", "qty_returned": "Повернено"}), height=260)
        st.caption(f"Виручка за період: {s.revenue.sum():,.2f} грн".replace(",", " "))

with tab4:
    meta = json.loads((ROOT / "ml_models" / "metrics.json").read_text(encoding="utf-8"))
    st.markdown(f"**Обрана модель:** {meta['best_model']} (за WAPE на валідаційній вибірці). "
                f"Навчання: {meta['periods']['train'][0]} – {meta['periods']['train'][1]}, "
                f"валідація: {' – '.join(meta['periods']['validation'])}, тест: {' – '.join(meta['periods']['test'])}.")
    st.dataframe(pd.DataFrame(meta["test"]).T.round(3), use_container_width=True)
    st.image(str(ROOT / "ml_models" / "forecast_vs_actual.png"), caption="Прогноз і факт на тестовому періоді")
    st.caption("Дані сховища – згенеровані тестові дані (dwh/generate_data.py), не реальні дані підприємства.")
