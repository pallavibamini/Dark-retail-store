"""
BlackStores AI Platform — Data Ingestion Router

Endpoints for ingesting orders, inventory snapshots, and product
master data with full Pydantic validation and structured responses.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.config.settings import setup_logger
from backend.database.sql_client import DatabaseClient

logger = setup_logger("blackstores.routers.ingest")
router = APIRouter()

# ---------------------------------------------------------------------------
# Shared state — DB client injected from main.py via app_state
# ---------------------------------------------------------------------------

def _get_db() -> DatabaseClient:
    """Return a DatabaseClient instance."""
    from backend.main import app_state
    db = app_state.get("db")
    if db is None:
        db = DatabaseClient()
    return db


# ---------------------------------------------------------------------------
# Response wrapper
# ---------------------------------------------------------------------------

class APIResponse(BaseModel):
    success: bool
    data: Any = None
    message: str = ""


# ---------------------------------------------------------------------------
# Pydantic Models — Orders
# ---------------------------------------------------------------------------

class OrderItemIn(BaseModel):
    product_id: int
    quantity: int = Field(..., gt=0)
    unit_price: float = Field(..., gt=0)


class OrderIn(BaseModel):
    customer_id: int
    warehouse_id: int
    order_date: Optional[str] = None
    delivery_date: Optional[str] = None
    status: str = Field("pending", pattern="^(pending|processing|shipped|delivered|cancelled)$")
    items: List[OrderItemIn] = Field(..., min_length=1)


# ---------------------------------------------------------------------------
# Pydantic Models — Inventory
# ---------------------------------------------------------------------------

class InventorySnapshotIn(BaseModel):
    product_id: int
    warehouse_id: int
    current_stock: int = Field(..., ge=0)
    expiry_date: Optional[str] = None
    batch_number: Optional[str] = None


# ---------------------------------------------------------------------------
# Pydantic Models — Products
# ---------------------------------------------------------------------------

class ProductIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    category: str = Field(..., min_length=1, max_length=100)
    subcategory: Optional[str] = None
    unit_price: float = Field(..., gt=0)
    unit_of_measure: str = "piece"
    reorder_point: int = 10
    shelf_life_days: Optional[int] = None
    is_active: bool = True


# ---------------------------------------------------------------------------
# Ingestion timestamp tracking (in-memory; swap to DB/Redis in prod)
# ---------------------------------------------------------------------------

_last_ingestion: Dict[str, str] = {}


def _stamp(data_type: str) -> None:
    _last_ingestion[data_type] = datetime.now(timezone.utc).isoformat()


# ===================================================================== #
#  POST /orders                                                          #
# ===================================================================== #

@router.post("/orders", response_model=APIResponse)
def ingest_orders(orders: List[OrderIn]):
    """Ingest a batch of orders with line items."""
    start = time.perf_counter()
    db = _get_db()
    ingested = 0

    try:
        for order in orders:
            total = sum(item.quantity * item.unit_price for item in order.items)
            order_date = order.order_date or datetime.now(timezone.utc).isoformat()

            # Insert order header
            order_sql = """
                INSERT INTO retail.orders
                    (customer_id, warehouse_id, order_date, delivery_date,
                     status, total_amount)
                OUTPUT INSERTED.order_id
                VALUES (:cid, :wid, :odate, :ddate, :status, :total)
            """
            try:
                with db.get_connection() as conn:
                    from sqlalchemy import text
                    result = conn.execute(text(order_sql), {
                        "cid": order.customer_id,
                        "wid": order.warehouse_id,
                        "odate": order_date,
                        "ddate": order.delivery_date,
                        "status": order.status,
                        "total": round(total, 2),
                    })
                    row = result.fetchone()
                    order_id = row[0] if row else None

                    if order_id is None:
                        continue

                    # Insert line items
                    item_sql = """
                        INSERT INTO retail.order_items
                            (order_id, product_id, quantity, unit_price)
                        VALUES (:oid, :pid, :qty, :price)
                    """
                    for item in order.items:
                        conn.execute(text(item_sql), {
                            "oid": order_id,
                            "pid": item.product_id,
                            "qty": item.quantity,
                            "price": item.unit_price,
                        })

                ingested += 1

            except Exception as exc:
                logger.error("Failed to ingest order (customer=%d): %s", order.customer_id, exc)

        _stamp("orders")
        elapsed = round((time.perf_counter() - start) * 1000, 2)
        logger.info("Orders ingested: %d/%d in %.2f ms", ingested, len(orders), elapsed)

        return APIResponse(
            success=True,
            data={"ingested": ingested, "total_submitted": len(orders)},
            message=f"{ingested} order(s) ingested successfully.",
        )

    except Exception as exc:
        logger.error("Order ingestion batch failed: %s", exc)
        return APIResponse(
            success=False,
            data=None,
            message="Order ingestion failed. Please check input and try again.",
        )


# ===================================================================== #
#  POST /inventory                                                       #
# ===================================================================== #

@router.post("/inventory", response_model=APIResponse)
def ingest_inventory(snapshots: List[InventorySnapshotIn]):
    """Upsert inventory snapshots (insert or update stock levels)."""
    start = time.perf_counter()
    db = _get_db()
    updated = 0

    try:
        for snap in snapshots:
            # Try update first; insert if no row affected
            update_sql = """
                UPDATE retail.inventory
                SET current_stock = :stock,
                    expiry_date   = :expiry,
                    batch_number  = :batch,
                    last_updated  = GETDATE()
                WHERE product_id = :pid AND warehouse_id = :wid
            """
            try:
                affected = db.execute_non_query(update_sql, {
                    "stock": snap.current_stock,
                    "expiry": snap.expiry_date,
                    "batch": snap.batch_number,
                    "pid": snap.product_id,
                    "wid": snap.warehouse_id,
                })

                if affected == 0:
                    insert_sql = """
                        INSERT INTO retail.inventory
                            (product_id, warehouse_id, current_stock,
                             expiry_date, batch_number)
                        VALUES (:pid, :wid, :stock, :expiry, :batch)
                    """
                    db.execute_non_query(insert_sql, {
                        "pid": snap.product_id,
                        "wid": snap.warehouse_id,
                        "stock": snap.current_stock,
                        "expiry": snap.expiry_date,
                        "batch": snap.batch_number,
                    })

                updated += 1

            except Exception as exc:
                logger.error(
                    "Inventory upsert failed (product=%d, warehouse=%d): %s",
                    snap.product_id, snap.warehouse_id, exc,
                )

        _stamp("inventory")
        elapsed = round((time.perf_counter() - start) * 1000, 2)
        logger.info("Inventory upserted: %d/%d in %.2f ms", updated, len(snapshots), elapsed)

        return APIResponse(
            success=True,
            data={"updated": updated, "total_submitted": len(snapshots)},
            message=f"{updated} inventory record(s) upserted.",
        )

    except Exception as exc:
        logger.error("Inventory ingestion batch failed: %s", exc)
        return APIResponse(
            success=False,
            data=None,
            message="Inventory ingestion failed. Please check input and try again.",
        )


# ===================================================================== #
#  POST /products                                                        #
# ===================================================================== #

@router.post("/products", response_model=APIResponse)
def ingest_products(products: List[ProductIn]):
    """Upsert product master data."""
    start = time.perf_counter()
    db = _get_db()
    upserted = 0

    try:
        for prod in products:
            # Check if product exists by name + category
            check_sql = """
                SELECT product_id FROM retail.products
                WHERE name = :name AND category = :cat
            """
            try:
                existing = db.execute_query(check_sql, {
                    "name": prod.name,
                    "cat": prod.category,
                })

                if existing:
                    update_sql = """
                        UPDATE retail.products
                        SET subcategory     = :subcat,
                            unit_price      = :price,
                            unit_of_measure = :uom,
                            reorder_point   = :reorder,
                            shelf_life_days = :shelf,
                            is_active       = :active
                        WHERE product_id = :pid
                    """
                    db.execute_non_query(update_sql, {
                        "subcat": prod.subcategory,
                        "price": prod.unit_price,
                        "uom": prod.unit_of_measure,
                        "reorder": prod.reorder_point,
                        "shelf": prod.shelf_life_days,
                        "active": 1 if prod.is_active else 0,
                        "pid": existing[0]["product_id"],
                    })
                else:
                    insert_sql = """
                        INSERT INTO retail.products
                            (name, category, subcategory, unit_price,
                             unit_of_measure, reorder_point, shelf_life_days, is_active)
                        VALUES (:name, :cat, :subcat, :price, :uom,
                                :reorder, :shelf, :active)
                    """
                    db.execute_non_query(insert_sql, {
                        "name": prod.name,
                        "cat": prod.category,
                        "subcat": prod.subcategory,
                        "price": prod.unit_price,
                        "uom": prod.unit_of_measure,
                        "reorder": prod.reorder_point,
                        "shelf": prod.shelf_life_days,
                        "active": 1 if prod.is_active else 0,
                    })

                upserted += 1

            except Exception as exc:
                logger.error("Product upsert failed (%s): %s", prod.name, exc)

        _stamp("products")
        elapsed = round((time.perf_counter() - start) * 1000, 2)
        logger.info("Products upserted: %d/%d in %.2f ms", upserted, len(products), elapsed)

        return APIResponse(
            success=True,
            data={"upserted": upserted, "total_submitted": len(products)},
            message=f"{upserted} product(s) upserted.",
        )

    except Exception as exc:
        logger.error("Product ingestion batch failed: %s", exc)
        return APIResponse(
            success=False,
            data=None,
            message="Product ingestion failed. Please check input and try again.",
        )


# ===================================================================== #
#  GET /inventory-list                                                    #
# ===================================================================== #

@router.get("/inventory-list", response_model=APIResponse)
def get_inventory_list(warehouse_id: int = 1):
    """Return all inventory items for a warehouse, joined with product details."""
    db = _get_db()
    try:
        sql = """
            SELECT
                p.product_id,
                p.name             AS product_name,
                p.category,
                p.subcategory,
                p.unit_price,
                p.unit_of_measure,
                p.reorder_point,
                i.current_stock,
                i.last_updated,
                i.expiry_date,
                i.batch_number
            FROM retail.inventory i
            INNER JOIN retail.products p ON i.product_id = p.product_id
            WHERE i.warehouse_id = :wid
            ORDER BY p.category, p.name
        """
        rows = db.execute_query(sql, {"wid": warehouse_id})
        items = []
        for r in rows:
            items.append({
                "product_id":     r.get("product_id"),
                "product_name":   r.get("product_name"),
                "category":       r.get("category"),
                "subcategory":    r.get("subcategory"),
                "unit_price":     float(r.get("unit_price", 0)),
                "unit_of_measure": r.get("unit_of_measure", "piece"),
                "reorder_point":  r.get("reorder_point", 10),
                "current_stock":  r.get("current_stock", 0),
                "last_updated":   str(r.get("last_updated", "")),
                "expiry_date":    str(r.get("expiry_date", "")),
                "batch_number":   r.get("batch_number", ""),
            })

        logger.info("Inventory list: %d items for warehouse %d", len(items), warehouse_id)
        return APIResponse(
            success=True,
            data={"items": items, "total": len(items), "warehouse_id": warehouse_id},
            message=f"{len(items)} inventory item(s) for warehouse {warehouse_id}.",
        )

    except Exception as exc:
        logger.error("Failed to fetch inventory list: %s", exc)
        return APIResponse(
            success=False,
            data={"items": [], "total": 0},
            message="Failed to load inventory data.",
        )


# ===================================================================== #
#  GET /status                                                           #
# ===================================================================== #

@router.get("/status", response_model=APIResponse)
def ingestion_status():
    """Return last ingestion timestamp per data type."""
    return APIResponse(
        success=True,
        data=_last_ingestion if _last_ingestion else {"message": "No ingestions yet."},
        message="Ingestion status retrieved.",
    )
