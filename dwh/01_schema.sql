-- Сховище даних ТОВ «Хлібний дім»: схема «зірка» (дві зірки зі спільними вимірами)
-- СУБД: MariaDB 10.6+ / MySQL 8+

CREATE DATABASE IF NOT EXISTS bakery_dwh
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE bakery_dwh;

DROP TABLE IF EXISTS fact_sales;
DROP TABLE IF EXISTS fact_production;
DROP TABLE IF EXISTS dim_date;
DROP TABLE IF EXISTS dim_product;
DROP TABLE IF EXISTS dim_customer;

-- Вимір «Дата»
CREATE TABLE dim_date (
    date_key      INT          NOT NULL COMMENT 'Сурогатний ключ у форматі РРРРММДД',
    full_date     DATE         NOT NULL,
    day_of_month  TINYINT      NOT NULL,
    day_of_week   TINYINT      NOT NULL COMMENT '1 = понеділок ... 7 = неділя',
    day_name      VARCHAR(12)  NOT NULL,
    is_weekend    BOOLEAN      NOT NULL,
    week_of_year  TINYINT      NOT NULL,
    month_num     TINYINT      NOT NULL,
    month_name    VARCHAR(10)  NOT NULL,
    quarter_num   TINYINT      NOT NULL,
    year_num      SMALLINT     NOT NULL,
    season        VARCHAR(6)   NOT NULL,
    is_holiday    BOOLEAN      NOT NULL DEFAULT FALSE,
    holiday_name  VARCHAR(40)  NULL,
    PRIMARY KEY (date_key),
    UNIQUE KEY uq_dim_date_full_date (full_date),
    KEY idx_dim_date_year_month (year_num, month_num)
) COMMENT = 'Вимір часу: ієрархія рік – квартал – місяць – тиждень – день';

-- Вимір «Продукт»
CREATE TABLE dim_product (
    product_key   SMALLINT      NOT NULL AUTO_INCREMENT,
    product_code  VARCHAR(10)   NOT NULL,
    product_name  VARCHAR(60)   NOT NULL,
    category      VARCHAR(20)   NOT NULL COMMENT 'Хліб / Батони / Булочки / Здоба',
    weight_g      SMALLINT      NOT NULL,
    shelf_life_h  SMALLINT      NOT NULL COMMENT 'Термін зберігання, год',
    base_price    DECIMAL(8, 2) NOT NULL COMMENT 'Базова відпускна ціна, грн',
    unit_cost     DECIMAL(8, 2) NOT NULL COMMENT 'Планова собівартість одиниці, грн',
    PRIMARY KEY (product_key),
    UNIQUE KEY uq_dim_product_code (product_code),
    KEY idx_dim_product_category (category)
) COMMENT = 'Вимір продукції: ієрархія категорія – продукт';

-- Вимір «Клієнт»
CREATE TABLE dim_customer (
    customer_key      SMALLINT      NOT NULL AUTO_INCREMENT,
    customer_code     VARCHAR(10)   NOT NULL,
    customer_name     VARCHAR(80)   NOT NULL,
    customer_type     VARCHAR(30)   NOT NULL COMMENT 'Торговельна мережа / Магазин / Заклад харчування',
    city              VARCHAR(40)   NOT NULL,
    district          VARCHAR(40)   NOT NULL,
    contract_discount DECIMAL(5, 3) NOT NULL DEFAULT 0 COMMENT 'Знижка за договором, частка',
    PRIMARY KEY (customer_key),
    UNIQUE KEY uq_dim_customer_code (customer_code),
    KEY idx_dim_customer_type (customer_type),
    KEY idx_dim_customer_city (city)
) COMMENT = 'Вимір клієнтів: ієрархія місто – район – клієнт, тип клієнта';

-- Факт «Продажі»: одна товарна позиція замовлення клієнта за день
CREATE TABLE fact_sales (
    sales_id         BIGINT         NOT NULL AUTO_INCREMENT,
    date_key         INT            NOT NULL,
    product_key      SMALLINT       NOT NULL,
    customer_key     SMALLINT       NOT NULL,
    qty_ordered      INT            NOT NULL COMMENT 'адитивна',
    qty_delivered    INT            NOT NULL COMMENT 'адитивна',
    qty_returned     INT            NOT NULL DEFAULT 0 COMMENT 'адитивна',
    unit_price       DECIMAL(8, 2)  NOT NULL COMMENT 'неадитивна',
    revenue_amount   DECIMAL(12, 2) NOT NULL COMMENT 'адитивна: виручка за мінусом знижки та повернень',
    discount_amount  DECIMAL(12, 2) NOT NULL COMMENT 'адитивна',
    cost_amount      DECIMAL(12, 2) NOT NULL COMMENT 'адитивна: собівартість реалізованого',
    PRIMARY KEY (sales_id),
    KEY idx_fact_sales_date (date_key),
    KEY idx_fact_sales_product (product_key),
    KEY idx_fact_sales_customer (customer_key),
    CONSTRAINT fk_sales_date     FOREIGN KEY (date_key)     REFERENCES dim_date (date_key),
    CONSTRAINT fk_sales_product  FOREIGN KEY (product_key)  REFERENCES dim_product (product_key),
    CONSTRAINT fk_sales_customer FOREIGN KEY (customer_key) REFERENCES dim_customer (customer_key),
    CONSTRAINT chk_sales_qty CHECK (qty_delivered <= qty_ordered AND qty_returned <= qty_delivered)
) COMMENT = 'Факт продажів';

-- Факт «Виробництво»: випуск продукту за день
CREATE TABLE fact_production (
    production_id      BIGINT         NOT NULL AUTO_INCREMENT,
    date_key           INT            NOT NULL,
    product_key        SMALLINT       NOT NULL,
    qty_planned        INT            NOT NULL COMMENT 'адитивна',
    qty_produced       INT            NOT NULL COMMENT 'адитивна',
    qty_defect         INT            NOT NULL COMMENT 'адитивна',
    batches_count      SMALLINT       NOT NULL COMMENT 'адитивна',
    raw_material_cost  DECIMAL(12, 2) NOT NULL COMMENT 'адитивна',
    energy_cost        DECIMAL(12, 2) NOT NULL COMMENT 'адитивна',
    PRIMARY KEY (production_id),
    UNIQUE KEY uq_fact_production_grain (date_key, product_key),
    KEY idx_fact_production_product (product_key),
    CONSTRAINT fk_production_date    FOREIGN KEY (date_key)    REFERENCES dim_date (date_key),
    CONSTRAINT fk_production_product FOREIGN KEY (product_key) REFERENCES dim_product (product_key),
    CONSTRAINT chk_production_defect CHECK (qty_defect <= qty_produced)
) COMMENT = 'Факт виробництва';
