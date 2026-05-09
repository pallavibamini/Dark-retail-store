-- =====================================================================
-- BlackStores AI Platform — Gold Layer Schema
-- For Azure SQL / Databricks SQL Warehouse
-- Mirrors the Gold Delta tables written by silver_to_gold.py
-- =====================================================================

CREATE SCHEMA IF NOT EXISTS gold;

-- -----------------------------------------------------------------
-- Daily Sales Aggregates
-- Partitioned by warehouse_id and date in Delta Lake
-- -----------------------------------------------------------------
CREATE TABLE IF NOT EXISTS gold.daily_sales_aggregates (
    product_id              INT             NOT NULL,
    warehouse_id            INT             NOT NULL,
    date                    DATE            NOT NULL,
    total_quantity          DECIMAL(12, 2)  NOT NULL,
    total_revenue           DECIMAL(14, 2)  NOT NULL,
    order_count             INT             NOT NULL,
    avg_order_value         DECIMAL(12, 2),
    rolling_7d_avg_quantity  DECIMAL(12, 2),
    rolling_14d_avg_quantity DECIMAL(12, 2),
    rolling_30d_avg_quantity DECIMAL(12, 2),
    computed_at             TIMESTAMP       DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (product_id, warehouse_id, date)
);

-- -----------------------------------------------------------------
-- Inventory Health
-- Partitioned by warehouse_id in Delta Lake
-- -----------------------------------------------------------------
CREATE TABLE IF NOT EXISTS gold.inventory_health (
    product_id              INT             NOT NULL,
    warehouse_id            INT             NOT NULL,
    product_name            VARCHAR(200),
    category                VARCHAR(100),
    current_stock           INT             NOT NULL,
    reorder_point           INT,
    expiry_date             DATE,
    avg_daily_sales         DECIMAL(10, 2),
    stock_coverage_days     DECIMAL(10, 1),
    days_to_expiry          INT,
    health_status           VARCHAR(20)     NOT NULL
                            CHECK (health_status IN ('HEALTHY', 'LOW', 'CRITICAL', 'EXPIRED')),
    computed_at             TIMESTAMP       DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (product_id, warehouse_id)
);

-- -----------------------------------------------------------------
-- Indexes for dashboard queries
-- -----------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_daily_sales_warehouse_date
    ON gold.daily_sales_aggregates (warehouse_id, date);

CREATE INDEX IF NOT EXISTS idx_daily_sales_product
    ON gold.daily_sales_aggregates (product_id, date);

CREATE INDEX IF NOT EXISTS idx_inventory_health_status
    ON gold.inventory_health (health_status, warehouse_id);

CREATE INDEX IF NOT EXISTS idx_inventory_health_coverage
    ON gold.inventory_health (stock_coverage_days);
