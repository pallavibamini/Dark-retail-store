# Databricks notebook source

# MAGIC %md
# MAGIC # BlackStores — Silver to Gold Pipeline
# MAGIC
# MAGIC Reads cleaned Silver Delta tables, computes business-level
# MAGIC aggregations and rolling metrics, then writes Gold Delta tables
# MAGIC consumed by the ML pipeline and Power BI dashboards.

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Configuration

# COMMAND ----------

from datetime import datetime

from pyspark.sql import functions as F
from pyspark.sql.window import Window

SILVER_PATH = "/mnt/silver"
GOLD_PATH = "/mnt/gold"

print(f"Pipeline start: {datetime.utcnow().isoformat()}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Read Silver Tables

# COMMAND ----------

orders = spark.read.format("delta").load(f"{SILVER_PATH}/orders")
products = spark.read.format("delta").load(f"{SILVER_PATH}/products")
inventory = spark.read.format("delta").load(f"{SILVER_PATH}/inventory")

# Read order_items if available; otherwise derive from orders
try:
    order_items = spark.read.format("delta").load(f"{SILVER_PATH}/order_items")
except Exception:
    # Fallback: if order_items is embedded in orders, use orders directly
    order_items = orders
    print("⚠ order_items table not found — using orders table as fallback.")

# Read warehouses if available
try:
    warehouses = spark.read.format("delta").load(f"{SILVER_PATH}/warehouses")
except Exception:
    warehouses = None
    print("⚠ warehouses table not found — skipping warehouse join.")

print(f"Orders:      {orders.count()} rows")
print(f"Order Items: {order_items.count()} rows")
print(f"Products:    {products.count()} rows")
print(f"Inventory:   {inventory.count()} rows")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Compute Daily Sales Aggregates

# COMMAND ----------

# Join order_items with orders to get dates and warehouse context
sales_base = (
    order_items.alias("oi")
    .join(orders.alias("o"), F.col("oi.order_id") == F.col("o.order_id"), "inner")
    .select(
        F.col("oi.product_id"),
        F.col("o.warehouse_id"),
        F.col("o.order_date").alias("date"),
        F.col("oi.quantity").cast("double"),
        F.col("oi.subtotal").cast("double").alias("revenue"),
        F.col("o.order_id"),
    )
)

# Aggregate by product, warehouse, date
daily_sales = (
    sales_base
    .groupBy("product_id", "warehouse_id", "date")
    .agg(
        F.sum("quantity").alias("total_quantity"),
        F.sum("revenue").alias("total_revenue"),
        F.countDistinct("order_id").alias("order_count"),
        F.avg("revenue").alias("avg_order_value"),
    )
)

# Check for nulls
null_counts = daily_sales.select(
    *[F.sum(F.when(F.col(c).isNull(), 1).otherwise(0)).alias(c) for c in daily_sales.columns]
)
print("Null check — daily_sales_aggregates:")
null_counts.show()

daily_sales_count = daily_sales.count()
print(f"Daily sales aggregates: {daily_sales_count} rows")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Compute Rolling Metrics

# COMMAND ----------

# Window spec: per product-warehouse, ordered by date
rolling_window_7d = (
    Window
    .partitionBy("product_id", "warehouse_id")
    .orderBy("date")
    .rowsBetween(-6, 0)
)

rolling_window_14d = (
    Window
    .partitionBy("product_id", "warehouse_id")
    .orderBy("date")
    .rowsBetween(-13, 0)
)

rolling_window_30d = (
    Window
    .partitionBy("product_id", "warehouse_id")
    .orderBy("date")
    .rowsBetween(-29, 0)
)

daily_sales_with_rolling = (
    daily_sales
    .withColumn(
        "rolling_7d_avg_quantity",
        F.round(F.avg("total_quantity").over(rolling_window_7d), 2),
    )
    .withColumn(
        "rolling_14d_avg_quantity",
        F.round(F.avg("total_quantity").over(rolling_window_14d), 2),
    )
    .withColumn(
        "rolling_30d_avg_quantity",
        F.round(F.avg("total_quantity").over(rolling_window_30d), 2),
    )
    .withColumn("computed_at", F.current_timestamp())
)

print("Rolling metrics computed (7d / 14d / 30d).")
daily_sales_with_rolling.select(
    "product_id", "warehouse_id", "date",
    "total_quantity", "rolling_7d_avg_quantity",
    "rolling_14d_avg_quantity", "rolling_30d_avg_quantity",
).show(5, truncate=False)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Write Gold: daily_sales_aggregates

# COMMAND ----------

(
    daily_sales_with_rolling.write
    .format("delta")
    .mode("overwrite")
    .partitionBy("warehouse_id", "date")
    .save(f"{GOLD_PATH}/daily_sales_aggregates")
)

gold_sales_count = spark.read.format("delta").load(
    f"{GOLD_PATH}/daily_sales_aggregates"
).count()

print(f"✓ Gold/daily_sales_aggregates written: {gold_sales_count} rows")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 6. Compute Inventory Health

# COMMAND ----------

# Calculate average daily sales per product-warehouse from rolling data
avg_daily_sales = (
    daily_sales_with_rolling
    .groupBy("product_id", "warehouse_id")
    .agg(
        F.last("rolling_7d_avg_quantity").alias("avg_daily_sales"),
    )
)

# Join inventory with products + avg daily sales
inventory_health = (
    inventory.alias("inv")
    .join(
        products.alias("p"),
        F.col("inv.product_id") == F.col("p.product_id"),
        "left",
    )
    .join(
        avg_daily_sales.alias("ads"),
        (F.col("inv.product_id") == F.col("ads.product_id"))
        & (F.col("inv.warehouse_id") == F.col("ads.warehouse_id")),
        "left",
    )
    .select(
        F.col("inv.product_id"),
        F.col("inv.warehouse_id"),
        F.col("p.name").alias("product_name"),
        F.col("p.category"),
        F.col("inv.current_stock"),
        F.col("p.reorder_point"),
        F.col("inv.expiry_date"),
        F.col("ads.avg_daily_sales"),
    )
)

# Compute stock coverage days
inventory_health = inventory_health.withColumn(
    "stock_coverage_days",
    F.when(
        F.col("avg_daily_sales") > 0,
        F.round(F.col("current_stock") / F.col("avg_daily_sales"), 1),
    ).otherwise(F.lit(999.0)),  # No sales → effectively infinite coverage
)

# Compute days to expiry
inventory_health = inventory_health.withColumn(
    "days_to_expiry",
    F.datediff(F.col("expiry_date"), F.current_date()),
)

# Classify health status
inventory_health = inventory_health.withColumn(
    "health_status",
    F.when(F.col("days_to_expiry") <= 0, F.lit("EXPIRED"))
    .when(F.col("current_stock") < F.col("reorder_point"), F.lit("CRITICAL"))
    .when(
        F.col("current_stock") < F.col("reorder_point") * 1.5,
        F.lit("LOW"),
    )
    .otherwise(F.lit("HEALTHY")),
)

# Add computed timestamp
inventory_health = inventory_health.withColumn(
    "computed_at", F.current_timestamp()
)

# Null check
null_counts = inventory_health.select(
    *[
        F.sum(F.when(F.col(c).isNull(), 1).otherwise(0)).alias(c)
        for c in inventory_health.columns
    ]
)
print("Null check — inventory_health:")
null_counts.show()

health_count = inventory_health.count()
print(f"Inventory health rows: {health_count}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 7. Write Gold: inventory_health

# COMMAND ----------

(
    inventory_health.write
    .format("delta")
    .mode("overwrite")
    .partitionBy("warehouse_id")
    .save(f"{GOLD_PATH}/inventory_health")
)

gold_health_count = spark.read.format("delta").load(
    f"{GOLD_PATH}/inventory_health"
).count()

print(f"✓ Gold/inventory_health written: {gold_health_count} rows")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 8. Pipeline Summary

# COMMAND ----------

# Health status distribution
print("\n📊 Inventory Health Distribution:")
(
    spark.read.format("delta")
    .load(f"{GOLD_PATH}/inventory_health")
    .groupBy("health_status")
    .count()
    .orderBy("count", ascending=False)
    .show()
)

print("=" * 60)
print(f"  BlackStores Silver → Gold Pipeline Complete")
print(f"  Time:    {datetime.utcnow().isoformat()}")
print(f"  Gold/daily_sales_aggregates: {gold_sales_count} rows")
print(f"  Gold/inventory_health:       {gold_health_count} rows")
print("=" * 60)
