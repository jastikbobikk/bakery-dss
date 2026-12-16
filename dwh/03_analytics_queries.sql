USE bakery_dwh;

-- Q1. Динаміка виручки, валового прибутку та маржинальності за місяцями
SELECT d.year_num, d.month_num, d.month_name,
       SUM(f.revenue_amount)                         AS revenue,
       SUM(f.revenue_amount - f.cost_amount)         AS gross_profit,
       ROUND(100 * SUM(f.revenue_amount - f.cost_amount) / SUM(f.revenue_amount), 1) AS margin_pct
FROM fact_sales f
JOIN dim_date d ON d.date_key = f.date_key
GROUP BY d.year_num, d.month_num, d.month_name
ORDER BY d.year_num, d.month_num;

-- Q2. Рейтинг продуктів за валовим прибутком у межах категорії та частка у прибутку категорії
SELECT p.category, p.product_name,
       SUM(f.revenue_amount - f.cost_amount) AS gross_profit,
       RANK() OVER (PARTITION BY p.category ORDER BY SUM(f.revenue_amount - f.cost_amount) DESC) AS rank_in_category,
       ROUND(100 * SUM(f.revenue_amount - f.cost_amount)
             / SUM(SUM(f.revenue_amount - f.cost_amount)) OVER (PARTITION BY p.category), 1) AS share_in_category_pct
FROM fact_sales f
JOIN dim_product p ON p.product_key = f.product_key
GROUP BY p.category, p.product_name
ORDER BY p.category, rank_in_category;

-- Q3. Середньоденний попит за днями тижня та категоріями (для планування виробництва)
SELECT d.day_of_week, d.day_name, p.category,
       ROUND(SUM(f.qty_ordered) / COUNT(DISTINCT d.date_key)) AS avg_daily_qty
FROM fact_sales f
JOIN dim_date d    ON d.date_key = f.date_key
JOIN dim_product p ON p.product_key = f.product_key
WHERE p.product_code <> 'ZD-PAS'
GROUP BY d.day_of_week, d.day_name, p.category
ORDER BY p.category, d.day_of_week;

-- Q4. Рівень браку за категоріями продукції та сезонами
SELECT p.category, d.season,
       SUM(fp.qty_produced) AS produced,
       SUM(fp.qty_defect)   AS defect,
       ROUND(100 * SUM(fp.qty_defect) / SUM(fp.qty_produced), 2) AS defect_rate_pct
FROM fact_production fp
JOIN dim_date d    ON d.date_key = fp.date_key
JOIN dim_product p ON p.product_key = fp.product_key
GROUP BY p.category, d.season
ORDER BY p.category, FIELD(d.season, 'Зима', 'Весна', 'Літо', 'Осінь');

-- Q5. Клієнти з найвищою часткою повернень (втрати від нереалізованої продукції)
SELECT c.customer_name, c.customer_type, c.city,
       SUM(f.qty_delivered) AS delivered,
       SUM(f.qty_returned)  AS returned,
       ROUND(100 * SUM(f.qty_returned) / SUM(f.qty_delivered), 2) AS return_rate_pct,
       ROUND(SUM(f.qty_returned * f.unit_price)) AS lost_revenue
FROM fact_sales f
JOIN dim_customer c ON c.customer_key = f.customer_key
GROUP BY c.customer_key, c.customer_name, c.customer_type, c.city
HAVING SUM(f.qty_returned) > 0
ORDER BY return_rate_pct DESC
LIMIT 10;

-- Q6. Великодні продажі: паска у 2025 та 2026 роках (порівняння рік до року)
SELECT d.year_num,
       MIN(d.full_date) AS first_sale_day,
       MAX(d.full_date) AS last_sale_day,
       SUM(f.qty_delivered) AS qty,
       SUM(f.revenue_amount) AS revenue
FROM fact_sales f
JOIN dim_date d    ON d.date_key = f.date_key
JOIN dim_product p ON p.product_key = f.product_key
WHERE p.product_code = 'ZD-PAS'
GROUP BY d.year_num;

-- Q7. Перехресний аналіз двох фактів: перевиробництво (випущено придатної продукції понад відвантажене)
WITH prod AS (
    SELECT product_key, SUM(qty_produced - qty_defect) AS good_qty,
           SUM(raw_material_cost + energy_cost) AS production_cost
    FROM fact_production
    GROUP BY product_key
),
sold AS (
    SELECT product_key, SUM(qty_delivered) AS delivered_qty
    FROM fact_sales
    GROUP BY product_key
)
SELECT p.product_name,
       prod.good_qty, sold.delivered_qty,
       prod.good_qty - sold.delivered_qty AS surplus_qty,
       ROUND(100 * (prod.good_qty - sold.delivered_qty) / prod.good_qty, 2) AS surplus_pct
FROM prod
JOIN sold ON sold.product_key = prod.product_key
JOIN dim_product p ON p.product_key = prod.product_key
ORDER BY surplus_pct DESC;
