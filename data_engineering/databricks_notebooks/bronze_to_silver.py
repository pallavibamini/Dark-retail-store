# Databricks notebook source

# MAGIC %md
# MAGIC # BlackStores — Bronze to Silver Pipeline
# MAGIC
# MAGIC Reads raw CSV files from Azure Blob Storage (Bronze layer),
# MAGIC applies type casting, deduplication, null handling, and audit columns,
# MAGIC then writes cleaned Delta tables to the Silver layer.

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Configuration & Mounting

# COMMAND ----------

import uuid
from datetime import datetime

from pyspark.sql import functions as F
from pyspark.sql.types import (
    DateType,
    DoubleType,
    IntegerType,
    StringType,
    TimestampType,
)

# Pipeline run ID (unique per execution)
PIPELINE_RUN_ID = str(uuid.uuid4())
INGESTED_AT = datetime.utcnow().isoformat()

BRONZE_PATH = "/mnt/bronze"
SILVER_PATH = "/mnt/silver"

print(f"Pipeline Run ID: {PIPELINE_RUN_ID}")
print(f"Ingested at:     {INGESTED_AT}")

# COMMAND ----------

# Mount Azure Blob Storage (skip if already mounted)
STORAGE_ACCOUNT = dbutils.secrets.get(scope="blackstores", key="storage-account-name")
STORAGE_KEY = dbutils.secrets.get(scope="blackstores", key="storage-account-key")
CONTAINER = "blackstores-data"

if not any(m.mountPoint == BRONZE_PATH for m in dbutils.fs.mounts()):
    dbutils.fs.mount(
        source=f"wasbs://{CONTAINER}@{STORAGE_ACCOUNT}.blob.core.windows.net/bronze",
        mount_point=BRONZE_PATH,
        extra_configs={
            f"fs.azure.account.key.{STORAGE_ACCOUNT}.blob.core.windows.net": STORAGE_KEY
        },
    )
    print(f"Mounted {BRONZE_PATH}")

if not any(m.mountPoint == SILVER_PATH for m in dbutils.fs.mounts()):
    dbutils.fs.mount(
        source=f"wasbs://{CONTAINER}@{STORAGE_ACCOUNT}.blob.core.windows.net/silver",
        mount_point=SILVER_PATH,
        extra_configs={
            f"fs.azure.account.key.{STORAGE_ACCOUNT}.blob.core.windows.net": STORAGE_KEY
        },
    )
    print(f"Mounted {SILVER_PATH}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Helper: Add Audit Columns

# COMMAND ----------

def add_audit_columns(df, source_file_name: str):
    """Append ingested_at, source_file, and pipeline_run_id."""
    return (
        df
        .withColumn("ingested_at", F.lit(INGESTED_AT).cast(TimestampType()))
        .withColumn("source_file", F.lit(source_file_name))
        .withColumn("pipeline_run_id", F.lit(PIPELINE_RUN_ID))
    )


def log_counts(table_name: str, raw_count: int, clean_count: int):
    """Print row counts before and after cleaning."""
    dropped = raw_count - clean_count
    print(
        f"[{table_name}]  Raw: {raw_count}  →  Clean: {clean_count}  "
        f"(Dropped: {dropped}, {dropped / max(raw_count, 1) * 100:.1f}%)"
    )

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Process Orders CSV

# COMMAND ----------

# Read raw orders
orders_raw = (
    spark.read
    .option("header", "true")
    .option("inferSchema", "false")
    .csv(f"{BRONZE_PATH}/orders/")
)

raw_count = orders_raw.count()

# Type casting & date parsing
orders_clean = (
    orders_raw
    .withColumn("order_id", F.col("order_id").cast(IntegerType()))
    .withColumn("customer_id", F.col("customer_id").cast(IntegerType()))
    .withColumn("warehouse_id", F.col("warehouse_id").cast(IntegerType()))
    .withColumn("order_date", F.to_date(F.col("order_date"), "yyyy-MM-dd"))
    .withColumn("delivery_date", F.to_date(F.col("delivery_date"), "yyyy-MM-dd"))
    .withColumn("total_amount", F.col("total_amount").cast(DoubleType()))
    .withColumn("status", F.trim(F.lower(F.col("status"))))
)

# Drop rows where order_id or product_id is null
orders_clean = orders_clean.filter(
    F.col("order_id").isNotNull() & F.col("customer_id").isNotNull()
)

# Add audit columns
orders_clean = add_audit_columns(orders_clean, "orders.csv")
# Add partition date column
orders_clean = orders_clean.withColumn("date", F.col("order_date"))

clean_count = orders_clean.count()
log_counts("orders", raw_count, clean_count)

# Write to Silver as Delta
(
    orders_clean.write
    .format("delta")
    .mode("overwrite")
    .partitionBy("date")
    .save(f"{SILVER_PATH}/orders")
)

print("✓ Orders written to Silver layer.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Process Inventory CSV

# COMMAND ----------

from pyspark.sql.window import Window

# Read raw inventory
inventory_raw = (
    spark.read
    .option("header", "true")
    .option("inferSchema", "false")
    .csv(f"{BRONZE_PATH}/inventory/")
)

raw_count = inventory_raw.count()

# Type casting
inventory_clean = (
    inventory_raw
    .withColumn("inventory_id", F.col("inventory_id").cast(IntegerType()))
    .withColumn("product_id", F.col("product_id").cast(IntegerType()))
    .withColumn("warehouse_id", F.col("warehouse_id").cast(IntegerType()))
    .withColumn("current_stock", F.col("current_stock").cast(IntegerType()))
    .withColumn("expiry_date", F.to_date(F.col("expiry_date"), "yyyy-MM-dd"))
    .withColumn(
        "last_updated",
        F.to_timestamp(F.col("last_updated"), "yyyy-MM-dd HH:mm:ss"),
    )
)

# Remove duplicates: keep latest record per (product_id, warehouse_id)
dedup_window = Window.partitionBy("product_id", "warehouse_id").orderBy(
    F.col("last_updated").desc()
)
inventory_clean = (
    inventory_clean
    .withColumn("_rank", F.row_number().over(dedup_window))
    .filter(F.col("_rank") == 1)
    .drop("_rank")
)

# Add audit columns
inventory_clean = add_audit_columns(inventory_clean, "inventory.csv")
inventory_clean = inventory_clean.withColumn(
    "date", F.to_date(F.col("last_updated"))
)

clean_count = inventory_clean.count()
log_counts("inventory", raw_count, clean_count)

# Write to Silver
(
    inventory_clean.write
    .format("delta")
    .mode("overwrite")
    .partitionBy("date")
    .save(f"{SILVER_PATH}/inventory")
)

print("✓ Inventory written to Silver layer.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Process Products CSV

# COMMAND ----------

# Read raw products
products_raw = (
    spark.read
    .option("header", "true")
    .option("inferSchema", "false")
    .csv(f"{BRONZE_PATH}/products/")
)

raw_count = products_raw.count()

# Type casting
products_clean = (
    products_raw
    .withColumn("product_id", F.col("product_id").cast(IntegerType()))
    .withColumn("unit_price", F.col("unit_price").cast(DoubleType()))
    .withColumn("reorder_point", F.col("reorder_point").cast(IntegerType()))
    .withColumn("shelf_life_days", F.col("shelf_life_days").cast(IntegerType()))
    .withColumn("is_active", F.col("is_active").cast("boolean"))
)

# Standardize category names to title case
products_clean = (
    products_clean
    .withColumn("category", F.initcap(F.trim(F.col("category"))))
    .withColumn("subcategory", F.initcap(F.trim(F.col("subcategory"))))
)

# Fill missing reorder_point with category median
category_medians = (
    products_clean
    .filter(F.col("reorder_point").isNotNull())
    .groupBy("category")
    .agg(F.expr("percentile_approx(reorder_point, 0.5)").alias("median_reorder"))
)

products_clean = (
    products_clean
    .join(category_medians, on="category", how="left")
    .withColumn(
        "reorder_point",
        F.coalesce(F.col("reorder_point"), F.col("median_reorder"), F.lit(50)),
    )
    .drop("median_reorder")
)

# Add audit columns
products_clean = add_audit_columns(products_clean, "products.csv")
products_clean = products_clean.withColumn(
    "date", F.current_date()
)

clean_count = products_clean.count()
log_counts("products", raw_count, clean_count)

# Write to Silver
(
    products_clean.write
    .format("delta")
    .mode("overwrite")
    .partitionBy("date")
    .save(f"{SILVER_PATH}/products")
)

print("✓ Products written to Silver layer.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Pipeline Summary

# COMMAND ----------

print("=" * 60)
print(f"  BlackStores Bronze → Silver Pipeline Complete")
print(f"  Run ID:  {PIPELINE_RUN_ID}")
print(f"  Time:    {datetime.utcnow().isoformat()}")
print("=" * 60)

# Verify Silver tables
for table in ["orders", "inventory", "products"]:
    path = f"{SILVER_PATH}/{table}"
    count = spark.read.format("delta").load(path).count()
    print(f"  Silver/{table}: {count} rows")
