"""
BlackStores AI Platform — Prediction Router

Endpoints for demand forecasting, restock alerts, anomaly detection,
and combined warehouse prediction summaries.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel

from backend.config.settings import setup_logger
from backend.database.sql_client import DatabaseClient
from backend.ml.anomaly_model import AnomalyDetector
from backend.ml.predict_forecast import ForecastPredictor

logger = setup_logger("blackstores.routers.predict")
router = APIRouter()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_db() -> DatabaseClient:
    from backend.main import app_state
    return app_state.get("db") or DatabaseClient()


def _get_predictor() -> ForecastPredictor:
    from backend.main import app_state
    predictor = app_state.get("predictor")
    if predictor is None:
        predictor = ForecastPredictor(db_client=_get_db())
    return predictor


# ---------------------------------------------------------------------------
# Response / Pydantic Models
# ---------------------------------------------------------------------------

class APIResponse(BaseModel):
    success: bool
    data: Any = None
    message: str = ""


class ForecastRow(BaseModel):
    date: str
    product_id: int
    warehouse_id: int
    predicted_quantity: int
    lower_bound: int
    upper_bound: int
    restock_flag: bool


class RestockAlert(BaseModel):
    product_id: int
    product_name: str
    current_stock: int
    reorder_point: int
    predicted_demand_7d: int
    urgency_level: str


class AnomalyResult(BaseModel):
    product_id: int
    warehouse_id: int
    product_name: Optional[str] = None
    anomaly_type: str
    severity: str
    score: float
    description: str


class PredictionSummary(BaseModel):
    warehouse_id: int
    total_products: int
    products_needing_restock: int
    active_anomalies: int
    avg_mape: float


# ===================================================================== #
#  GET /forecast                                                         #
# ===================================================================== #

@router.get("/forecast", response_model=APIResponse)
def get_forecast(
    product_id: int = Query(..., description="Product ID"),
    warehouse_id: int = Query(..., description="Warehouse ID"),
    days: int = Query(7, ge=1, le=30, description="Days ahead"),
):
    """Generate demand forecast and persist to analytics table."""
    start = time.perf_counter()

    try:
        predictor = _get_predictor()
        db = _get_db()

        forecast = predictor.predict(product_id, warehouse_id, days)

        if not forecast:
            return APIResponse(
                success=False,
                data=None,
                message=f"No model available for product={product_id} warehouse={warehouse_id}.",
            )

        # Persist each forecast row to the database
        saved = 0
        for row in forecast:
            try:
                db.save_forecast(
                    product_id=product_id,
                    warehouse_id=warehouse_id,
                    forecast_date=row["date"],
                    predicted_qty=row["predicted_quantity"],
                    lower_bound=row["lower_bound"],
                    upper_bound=row["upper_bound"],
                    model_version="v1.0",
                )
                saved += 1
            except Exception as exc:
                logger.warning("Failed to save forecast row %s: %s", row["date"], exc)

        elapsed = round((time.perf_counter() - start) * 1000, 2)
        logger.info(
            "Forecast generated — product=%d warehouse=%d days=%d saved=%d (%.2f ms)",
            product_id, warehouse_id, days, saved, elapsed,
        )

        return APIResponse(
            success=True,
            data={"forecast": forecast, "rows_saved": saved},
            message=f"{days}-day forecast generated for product {product_id}.",
        )

    except Exception as exc:
        logger.error("Forecast endpoint failed: %s", exc)
        return APIResponse(success=False, message="Forecast generation failed.")


# ===================================================================== #
#  GET /restock-alerts                                                   #
# ===================================================================== #

@router.get("/restock-alerts", response_model=APIResponse)
def get_restock_alerts(
    warehouse_id: int = Query(..., description="Warehouse ID"),
):
    """Return all products needing restock in the given warehouse."""
    start = time.perf_counter()

    try:
        predictor = _get_predictor()
        db = _get_db()

        # Get batch forecast to compute 7d cumulative demand
        batch = predictor.predict_batch(warehouse_id, days_ahead=7)

        # Aggregate 7-day demand per product
        demand_map: Dict[int, int] = {}
        for row in batch:
            pid = row["product_id"]
            demand_map[pid] = demand_map.get(pid, 0) + row["predicted_quantity"]

        # Get current inventory
        inventory = db.get_inventory_by_warehouse(warehouse_id)

        alerts: List[Dict[str, Any]] = []
        for item in inventory:
            pid = item["product_id"]
            stock = item["current_stock"]
            reorder = item["reorder_point"]
            demand_7d = demand_map.get(pid, 0)

            if demand_7d > stock or stock < reorder:
                # Determine urgency
                if stock == 0 or (demand_7d > 0 and stock < demand_7d * 0.3):
                    urgency = "HIGH"
                elif stock < reorder:
                    urgency = "MEDIUM"
                else:
                    urgency = "LOW"

                alerts.append({
                    "product_id": pid,
                    "product_name": item.get("product_name", ""),
                    "current_stock": stock,
                    "reorder_point": reorder,
                    "predicted_demand_7d": demand_7d,
                    "urgency_level": urgency,
                })

        # Sort by urgency
        urgency_order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
        alerts.sort(key=lambda a: urgency_order.get(a["urgency_level"], 3))

        elapsed = round((time.perf_counter() - start) * 1000, 2)
        logger.info(
            "Restock alerts — warehouse=%d alerts=%d (%.2f ms)",
            warehouse_id, len(alerts), elapsed,
        )

        return APIResponse(
            success=True,
            data={"alerts": alerts, "total": len(alerts)},
            message=f"{len(alerts)} product(s) need restocking in warehouse {warehouse_id}.",
        )

    except Exception as exc:
        logger.error("Restock alerts failed: %s", exc)
        return APIResponse(success=False, message="Restock alert generation failed.")


# ===================================================================== #
#  GET /anomalies                                                        #
# ===================================================================== #

@router.get("/anomalies", response_model=APIResponse)
def get_anomalies(
    warehouse_id: int = Query(..., description="Warehouse ID"),
):
    """Run anomaly detection scan for a warehouse."""
    start = time.perf_counter()

    try:
        db = _get_db()
        detector = AnomalyDetector()

        try:
            detector.load_model(str(detector._model.__class__.__name__))
        except Exception:
            pass  # Will use default path inside detect()

        # Get today's data points for the warehouse
        sql = """
            SELECT oi.product_id, p.name AS product_name,
                   SUM(oi.quantity) AS daily_consumption
            FROM retail.order_items oi
            JOIN retail.orders o ON oi.order_id = o.order_id
            JOIN retail.products p ON oi.product_id = p.product_id
            WHERE o.warehouse_id = :wid
              AND CAST(o.order_date AS DATE) = CAST(GETDATE() AS DATE)
            GROUP BY oi.product_id, p.name
        """
        rows = db.execute_query(sql, {"wid": warehouse_id})

        results: List[Dict[str, Any]] = []
        for row in rows:
            data_point = {
                "daily_consumption": float(row["daily_consumption"]),
                "stock_change": 0.0,
                "days_since_restock": 1,
                "stock_vs_forecast_ratio": 1.0,
            }

            detection = detector.detect(row["product_id"], warehouse_id, data_point)

            if detection["is_anomaly"]:
                detection["product_name"] = row["product_name"]
                detection["description"] = (
                    f"{detection['anomaly_type']} detected for {row['product_name']} — "
                    f"score={detection['score']:.4f}"
                )

                # Log to DB
                try:
                    db.log_anomaly(
                        product_id=row["product_id"],
                        warehouse_id=warehouse_id,
                        anomaly_type=detection["anomaly_type"],
                        severity=detection["severity"],
                        description=detection["description"],
                    )
                except Exception as exc:
                    logger.warning("Failed to log anomaly to DB: %s", exc)

                results.append(detection)

        elapsed = round((time.perf_counter() - start) * 1000, 2)
        logger.info(
            "Anomaly scan — warehouse=%d scanned=%d detected=%d (%.2f ms)",
            warehouse_id, len(rows), len(results), elapsed,
        )

        return APIResponse(
            success=True,
            data={"anomalies": results, "scanned": len(rows), "detected": len(results)},
            message=f"{len(results)} anomaly/anomalies detected in warehouse {warehouse_id}.",
        )

    except Exception as exc:
        logger.error("Anomaly scan failed: %s", exc)
        return APIResponse(success=False, message="Anomaly detection failed.")


# ===================================================================== #
#  GET /summary                                                          #
# ===================================================================== #

@router.get("/summary", response_model=APIResponse)
def get_prediction_summary(
    warehouse_id: int = Query(..., description="Warehouse ID"),
):
    """Combined prediction summary for a warehouse."""
    start = time.perf_counter()

    try:
        db = _get_db()
        predictor = _get_predictor()

        # Total products in warehouse
        inventory = db.get_inventory_by_warehouse(warehouse_id)
        total_products = len(inventory)

        # Products needing restock
        low_stock = db.get_low_stock_products(threshold_multiplier=1.5)
        restock_in_wh = [
            r for r in low_stock
            if r.get("warehouse_name", "").strip() != ""
        ]
        # Filter to this warehouse
        inv_sql = """
            SELECT COUNT(*) AS cnt FROM retail.inventory i
            JOIN retail.products p ON i.product_id = p.product_id
            WHERE i.warehouse_id = :wid
              AND i.current_stock < (p.reorder_point * 1.5)
        """
        restock_rows = db.execute_query(inv_sql, {"wid": warehouse_id})
        restock_count = restock_rows[0]["cnt"] if restock_rows else 0

        # Active anomalies
        anomaly_sql = """
            SELECT COUNT(*) AS cnt FROM analytics.anomaly_logs
            WHERE warehouse_id = :wid AND is_resolved = 0
        """
        anomaly_rows = db.execute_query(anomaly_sql, {"wid": warehouse_id})
        anomaly_count = anomaly_rows[0]["cnt"] if anomaly_rows else 0

        # Average MAPE from model registry
        import json
        from pathlib import Path

        registry_path = Path(__file__).parent.parent / "ml" / "models" / "model_registry.json"
        avg_mape = 0.0
        try:
            with open(registry_path) as f:
                registry = json.load(f)
            mape_values = [
                v["mape"] for k, v in registry.items()
                if k.endswith(f"_{warehouse_id}") and "mape" in v
            ]
            avg_mape = round(sum(mape_values) / len(mape_values), 2) if mape_values else 0.0
        except Exception:
            avg_mape = 0.0

        elapsed = round((time.perf_counter() - start) * 1000, 2)
        logger.info("Prediction summary — warehouse=%d (%.2f ms)", warehouse_id, elapsed)

        return APIResponse(
            success=True,
            data={
                "warehouse_id": warehouse_id,
                "total_products": total_products,
                "products_needing_restock": restock_count,
                "active_anomalies": anomaly_count,
                "avg_mape": avg_mape,
            },
            message=f"Prediction summary for warehouse {warehouse_id}.",
        )

    except Exception as exc:
        logger.error("Prediction summary failed: %s", exc)
        return APIResponse(success=False, message="Summary generation failed.")
