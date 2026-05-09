"""
BlackStores AI Platform — Demand Forecast Inference

Loads trained Prophet models from disk, generates future predictions
with restock flags, and provides batch and alert-only interfaces.
"""

from __future__ import annotations

import json
import pickle
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from backend.config.settings import setup_logger
from backend.database.sql_client import DatabaseClient

logger = setup_logger("blackstores.ml.predict_forecast")

MODELS_DIR = Path(__file__).parent / "models"
DEFAULT_REGISTRY = MODELS_DIR / "model_registry.json"


class ForecastPredictor:
    """
    Generates demand forecasts using persisted Prophet models.

    Models are loaded lazily on first access and cached in memory
    for the lifetime of the instance.
    """

    def __init__(
        self,
        model_registry_path: Optional[str] = None,
        db_client: Optional[DatabaseClient] = None,
    ) -> None:
        self._registry_path = Path(model_registry_path or DEFAULT_REGISTRY)
        self._registry: Dict[str, Any] = {}
        self._model_cache: Dict[str, Any] = {}
        self._db = db_client or DatabaseClient()
        self._load_registry()

    # -------------------------------------------------------------- #
    #  Registry & Model Loading                                        #
    # -------------------------------------------------------------- #

    def _load_registry(self) -> None:
        """Load the model registry JSON from disk."""
        try:
            with open(self._registry_path, "r") as f:
                self._registry = json.load(f)
            logger.info(
                "Model registry loaded — %d model(s).", len(self._registry)
            )
        except FileNotFoundError:
            logger.warning("Model registry not found at %s.", self._registry_path)
        except Exception as exc:
            logger.error("Failed to load model registry: %s", exc)

    def _get_model(self, product_id: int, warehouse_id: int):
        """Return the cached Prophet model, loading from disk if needed."""
        key = f"{product_id}_{warehouse_id}"

        if key in self._model_cache:
            return self._model_cache[key]

        entry = self._registry.get(key)
        if entry is None:
            logger.warning("No trained model found for key=%s.", key)
            return None

        model_path = MODELS_DIR / entry["model_path"]
        try:
            with open(model_path, "rb") as f:
                model = pickle.load(f)
            self._model_cache[key] = model
            logger.info("Model loaded and cached for key=%s.", key)
            return model
        except Exception as exc:
            logger.error("Failed to load model %s: %s", model_path, exc)
            return None

    # -------------------------------------------------------------- #
    #  Current Stock Helper                                            #
    # -------------------------------------------------------------- #

    def _get_current_stock(self, product_id: int, warehouse_id: int) -> int:
        """Fetch current stock from the database."""
        try:
            rows = self._db.execute_query(
                "SELECT current_stock FROM retail.inventory "
                "WHERE product_id = :pid AND warehouse_id = :wid",
                {"pid": product_id, "wid": warehouse_id},
            )
            return int(rows[0]["current_stock"]) if rows else 0
        except Exception as exc:
            logger.error(
                "Failed to fetch stock for product=%d warehouse=%d: %s",
                product_id, warehouse_id, exc,
            )
            return 0

    # -------------------------------------------------------------- #
    #  Prediction                                                      #
    # -------------------------------------------------------------- #

    def predict(
        self,
        product_id: int,
        warehouse_id: int,
        days_ahead: int = 7,
    ) -> List[Dict[str, Any]]:
        """
        Generate demand forecast for a single product-warehouse pair.

        Returns:
            List of dicts with keys: date, predicted_quantity,
            lower_bound, upper_bound, restock_flag.
        """
        model = self._get_model(product_id, warehouse_id)
        if model is None:
            return []

        try:
            # Build future DataFrame
            today = datetime.utcnow().date()
            future_dates = [today + timedelta(days=i) for i in range(1, days_ahead + 1)]

            future_df = pd.DataFrame({"ds": pd.to_datetime(future_dates)})
            future_df["is_weekend"] = future_df["ds"].dt.dayofweek.isin([5, 6]).astype(int)
            future_df["is_month_end"] = (
                (future_df["ds"].dt.days_in_month - future_df["ds"].dt.day) < 3
            ).astype(int)

            # Use last known values for rolling averages (approximation)
            key = f"{product_id}_{warehouse_id}"
            entry = self._registry.get(key, {})
            last_mae = entry.get("mae", 0)
            future_df["rolling_7d_avg"] = last_mae if last_mae else 0.0
            future_df["rolling_14d_avg"] = last_mae if last_mae else 0.0

            forecast = model.predict(future_df)
            current_stock = self._get_current_stock(product_id, warehouse_id)

            cumulative_demand = 0.0
            results: List[Dict[str, Any]] = []

            for _, row in forecast.iterrows():
                predicted_qty = max(0, round(row["yhat"]))
                lower = max(0, round(row["yhat_lower"]))
                upper = max(0, round(row["yhat_upper"]))
                cumulative_demand += predicted_qty

                results.append({
                    "date": row["ds"].strftime("%Y-%m-%d"),
                    "product_id": product_id,
                    "warehouse_id": warehouse_id,
                    "predicted_quantity": predicted_qty,
                    "lower_bound": lower,
                    "upper_bound": upper,
                    "restock_flag": cumulative_demand > current_stock,
                })

            logger.info(
                "Forecast generated — product=%d warehouse=%d days=%d",
                product_id, warehouse_id, days_ahead,
            )
            return results

        except Exception as exc:
            logger.error(
                "Prediction failed for product=%d warehouse=%d: %s",
                product_id, warehouse_id, exc,
            )
            return []

    def predict_batch(
        self,
        warehouse_id: int,
        days_ahead: int = 7,
    ) -> List[Dict[str, Any]]:
        """Run predict() for all products in a warehouse."""
        try:
            rows = self._db.execute_query(
                "SELECT DISTINCT product_id FROM retail.inventory "
                "WHERE warehouse_id = :wid",
                {"wid": warehouse_id},
            )
        except Exception as exc:
            logger.error("Failed to fetch products for warehouse=%d: %s", warehouse_id, exc)
            return []

        all_results: List[Dict[str, Any]] = []
        for row in rows:
            preds = self.predict(row["product_id"], warehouse_id, days_ahead)
            all_results.extend(preds)

        logger.info(
            "Batch forecast — warehouse=%d products=%d total_rows=%d",
            warehouse_id, len(rows), len(all_results),
        )
        return all_results

    def get_restock_alerts(
        self, warehouse_id: int, days_ahead: int = 7
    ) -> List[Dict[str, Any]]:
        """Return only product-day combinations that need restocking."""
        all_preds = self.predict_batch(warehouse_id, days_ahead)
        alerts = [p for p in all_preds if p.get("restock_flag")]

        # Deduplicate to first alert date per product
        seen = set()
        unique_alerts: List[Dict[str, Any]] = []
        for alert in alerts:
            pid = alert["product_id"]
            if pid not in seen:
                seen.add(pid)
                unique_alerts.append(alert)

        logger.info(
            "Restock alerts — warehouse=%d alerts=%d",
            warehouse_id, len(unique_alerts),
        )
        return unique_alerts
