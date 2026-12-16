"""Побудова діаграми сховища даних (Dimensional Model) засобами Graphviz."""
import subprocess
from pathlib import Path

HERE = Path(__file__).parent

TABLES = {
    "fact_sales": ("Факт: fact_sales", "#F4B183", [
        ("sales_id", "BIGINT", "PK"), ("date_key", "INT", "FK"), ("product_key", "SMALLINT", "FK"),
        ("customer_key", "SMALLINT", "FK"), ("qty_ordered", "INT", "Σ"), ("qty_delivered", "INT", "Σ"),
        ("qty_returned", "INT", "Σ"), ("unit_price", "DECIMAL(8,2)", "≠Σ"),
        ("revenue_amount", "DECIMAL(12,2)", "Σ"), ("discount_amount", "DECIMAL(12,2)", "Σ"),
        ("cost_amount", "DECIMAL(12,2)", "Σ")]),
    "fact_production": ("Факт: fact_production", "#F4B183", [
        ("production_id", "BIGINT", "PK"), ("date_key", "INT", "FK"), ("product_key", "SMALLINT", "FK"),
        ("qty_planned", "INT", "Σ"), ("qty_produced", "INT", "Σ"), ("qty_defect", "INT", "Σ"),
        ("batches_count", "SMALLINT", "Σ"), ("raw_material_cost", "DECIMAL(12,2)", "Σ"),
        ("energy_cost", "DECIMAL(12,2)", "Σ")]),
    "dim_date": ("Вимір: dim_date", "#BDD7EE", [
        ("date_key", "INT", "PK"), ("full_date", "DATE", ""), ("day_of_month", "TINYINT", ""),
        ("day_of_week", "TINYINT", ""), ("day_name", "VARCHAR(12)", ""), ("is_weekend", "BOOLEAN", ""),
        ("week_of_year", "TINYINT", ""), ("month_num", "TINYINT", ""), ("month_name", "VARCHAR(10)", ""),
        ("quarter_num", "TINYINT", ""), ("year_num", "SMALLINT", ""), ("season", "VARCHAR(6)", ""),
        ("is_holiday", "BOOLEAN", ""), ("holiday_name", "VARCHAR(40)", "")]),
    "dim_product": ("Вимір: dim_product", "#BDD7EE", [
        ("product_key", "SMALLINT", "PK"), ("product_code", "VARCHAR(10)", "UK"),
        ("product_name", "VARCHAR(60)", ""), ("category", "VARCHAR(20)", ""), ("weight_g", "SMALLINT", ""),
        ("shelf_life_h", "SMALLINT", ""), ("base_price", "DECIMAL(8,2)", ""), ("unit_cost", "DECIMAL(8,2)", "")]),
    "dim_customer": ("Вимір: dim_customer", "#BDD7EE", [
        ("customer_key", "SMALLINT", "PK"), ("customer_code", "VARCHAR(10)", "UK"),
        ("customer_name", "VARCHAR(80)", ""), ("customer_type", "VARCHAR(30)", ""),
        ("city", "VARCHAR(40)", ""), ("district", "VARCHAR(40)", ""),
        ("contract_discount", "DECIMAL(5,3)", "")]),
}


def table_html(title, color, cols):
    rows = "".join(
        f'<TR><TD ALIGN="LEFT" PORT="{n}_w"><FONT POINT-SIZE="11">{"<B>" if k in ("PK",) else ""}{n}'
        f'{"</B>" if k in ("PK",) else ""}</FONT></TD>'
        f'<TD ALIGN="LEFT"><FONT POINT-SIZE="10" COLOR="#555555">{t}</FONT></TD>'
        f'<TD ALIGN="CENTER" PORT="{n}_e"><FONT POINT-SIZE="10" COLOR="#7F3F00">{k or " "}</FONT></TD></TR>'
        for n, t, k in cols)
    return (f'<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="4" COLOR="#404040">'
            f'<TR><TD COLSPAN="3" BGCOLOR="{color}"><B><FONT POINT-SIZE="12">{title}</FONT></B></TD></TR>'
            f'{rows}</TABLE>>')


def main():
    lines = ['digraph DWH {', 'graph [rankdir=LR, splines=true, nodesep=0.6, ranksep=0.9, fontname="DejaVu Sans", dpi=180];',
             'node [shape=plaintext, fontname="DejaVu Sans"];', 'edge [color="#404040", arrowhead=none, arrowtail=crow, dir=both];']
    for name, (title, color, cols) in TABLES.items():
        lines.append(f'{name} [label={table_html(title, color, cols)}];')
    lines += [
        '{rank=same; dim_date; dim_product;}',
        'dim_customer:customer_key_e:e -> fact_sales:customer_key_w:w [arrowtail=none, arrowhead=crow];',
        'fact_sales:date_key_e:e -> dim_date:date_key_w:w [arrowtail=crow, arrowhead=none];',
        'fact_sales:product_key_e:e -> dim_product:product_key_w:w [arrowtail=crow, arrowhead=none];',
        'dim_date:date_key_e:e -> fact_production:date_key_w:w [arrowtail=none, arrowhead=crow];',
        'dim_product:product_key_e:e -> fact_production:product_key_w:w [arrowtail=none, arrowhead=crow];',
        '}']
    (HERE / "dwh_star_schema.dot").write_text("\n".join(lines), encoding="utf-8")
    subprocess.run(["dot", "-Tpng", str(HERE / "dwh_star_schema.dot"), "-o", str(HERE / "dwh_star_schema.png")], check=True)


if __name__ == "__main__":
    main()
