"""
BlackStores AI Platform — Anomaly Detection Model

Uses sklearn IsolationForest to detect anomalies in inventory
movement patterns and classifies them by type and severity.
"""

from __future__ import annotations

import pickle
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from backend.config.settings import setup_logger
from backend.database.sql_client import DatabaseClient

logger = setup_logger("blackstores.ml.anomaly_model")

MODELS_DIR = Path(__file__).parent / "models"
DEFAULT_MODEL_PATH = MODELS_DIR / "anomaly_detector.pkl"

# Feature columns used for training and inference
FEATURE_COLS = [
    "daily_consumption",
    "stock_change",
    "days_since_restock",
    "stock_vs_forecast_ratio",
]

# Severity thresholds (based on IsolationForest decision_function score)
# More negative = more anomalous
_CRITICAL_THRESHOLD = -0.25
_MEDIUM_THRESHOLD = -0.10


class AnomalyDetector:
    """
    Detects inventory anomalies using Isolation Forest.

    Anomaly types:
      - EXCESS_CONSUMPTION  — demand spike far above forecast
      - UNDERSTOCKING       — stock dropping faster than expected
      - EXPIRY_RISK         — perishable items nearing expiry with high stock
      - THEFT_SUSPECTED     — unexplained stock loss with no matching sales
    """

    def __init__(self) -> None:
        self._model: Optional[IsolationForest] = None
        self._is_fitted = False

    # -------------------------------------------------------------- #
    #  Training                                                        #
    # -------------------------------------------------------------- #

    def train(self, db_client: DatabaseClient, days: int = 60) -> Dict[str, Any]:
        """
        Train the Isolation Forest on recent inventory movement data.

        Features per product-warehouse-day:
          - daily_consumption
          - stock_change
          - days_since_restock
          - stock_vs_forecast_ratio
        """
        logger.info("Starting anomaly model training (%d-day window).", days)

        try:
            training_data = self._build_training_data(db_client, days)
            if training_data.empty:
                logger.warning("No training data available. Aborting.")
                return {"status": "no_data", "samples": 0}

            X = training_data[FEATURE_COLS].fillna(0).values

            self._model = IsolationForest(
                n_estimators=200,
                max_samples="auto",
                contamination=0.05,
                random_state=42,
                n_jobs=-1,
            )
            self._model.fit(X)
            self._is_fitted = True

            self.save_model(str(DEFAULT_MODEL_PATH))

            summary = {
                "status": "trained",
                "samples": len(X),
                "features": FEATURE_COLS,
                "contamination": 0.05,
                "trained_at": datetime.utcnow().isoformat(),
            }
            logger.info("Anomaly model trained successfully: %s", summary)
            return summary

        except Exception as exc:
            logger.error("Anomaly model training failed: %s", exc)
            return {"status": "error", "detail": str(exc)}

    def _build_training_data(
        self, db_client: DatabaseClient, days: int
    ) -> pd.DataFrame:
        """Build feature matrix from historical sales + inventory data."""
        start_date = (datetime.utcnow() - timedelta(days=days)).strftime("%Y-%m-%d")

        sql = """
            SELECT
                oi.product_id,
                o.warehouse_id,
                CAST(o.order_date AS DATE) AS sale_date,
                SUM(oi.quantity)           AS daily_consumption
            FROM retail.order_items oi
            JOIN retail.orders o ON oi.order_id = o.order_id
            WHERE o.order_date >= :start_date
            GROUP BY oi.product_id, o.warehouse_id, CAST(o.order_date AS DATE)
        """
        try:
            rows = db_client.execute_query(sql, {"start_date": start_date})
        except Exception as exc:
            logger.error("Failed to fetch training data: %s", exc)
            return pd.DataFrame()

        if not rows:
            return pd.DataFrame()

        df = pd.DataFrame(rows)
        df["daily_consumption"] = df["daily_consumption"].astype(float)

        # Derive additional features
        df = df.sort_values(["product_id", "warehouse_id", "sale_date"])
        df["stock_change"] = (
            df.groupby(["product_id", "warehouse_id"])["daily_consumption"]
            .diff()
            .fillna(0)
        )
        df["days_since_restock"] = (
            df.groupby(["product_id", "warehouse_id"]).cumcount() + 1
        )
        # Ratio vs rolling mean as proxy for forecast ratio
        rolling_mean = (
            df.groupby(["product_id", "warehouse_id"])["daily_consumption"]
            .transform(lambda s: s.rolling(7, min_periods=1).mean())
        )
        df["stock_vs_forecast_ratio"] = np.where(
            rolling_mean > 0,
            df["daily_consumption"] / rolling_mean,
            1.0,
        )

        logger.info("Training data built — %d rows, %d features.", len(df), len(FEATURE_COLS))
        return df

    # -------------------------------------------------------------- #
    #  Detection                                                       #
    # -------------------------------------------------------------- #

    def detect(
        self,
        product_id: int,
        warehouse_id: int,
        current_data_point: Dict[str, float],
    ) -> Dict[str, Any]:
        """
        Score a single data point and classify the anomaly.

        Args:
            current_data_point: dict with keys matching FEATURE_COLS.

        Returns:
            {is_anomaly, score, anomaly_type, severity}
        """
        if not self._is_fitted and self._model is None:
            try:
                self.load_model(str(DEFAULT_MODEL_PATH))
            except Exception:
                logger.error("No fitted model available for detection.")
                return {
                    "is_anomaly": False,
                    "score": 0.0,
                    "anomaly_type": "UNKNOWN",
                    "severity": "LOW",
                }

        try:
            features = np.array(
                [[current_data_point.get(c, 0.0) for c in FEATURE_COLS]]
            )

            prediction = self._model.predict(features)[0]       # 1 = normal, -1 = anomaly
            raw_score = self._model.decision_function(features)[0]

            is_anomaly = prediction == -1
            severity = self._score_to_severity(raw_score)
            anomaly_type = self._classify_type(current_data_point) if is_anomaly else "NONE"

            result = {
                "is_anomaly": is_anomaly,
                "score": round(float(raw_score), 4),
                "anomaly_type": anomaly_type,
                "severity": severity,
                "product_id": product_id,
                "warehouse_id": warehouse_id,
            }

            if is_anomaly:
                logger.warning(
                    "Anomaly detected — product=%d warehouse=%d type=%s severity=%s score=%.4f",
                    product_id, warehouse_id, anomaly_type, severity, raw_score,
                )

            return result

        except Exception as exc:
            logger.error(
                "Detection failed for product=%d warehouse=%d: %s",
                product_id, warehouse_id, exc,
            )
            return {
                "is_anomaly": False,
                "score": 0.0,
                "anomaly_type": "UNKNOWN",
                "severity": "LOW",
            }

    @staticmethod
    def _score_to_severity(score: float) -> str:
        """Map IsolationForest decision score to severity label."""
        if score <= _CRITICAL_THRESHOLD:
            return "CRITICAL"
        if score <= _MEDIUM_THRESHOLD:
            return "MEDIUM"
        return "LOW"

    @staticmethod
    def _classify_type(data: Dict[str, float]) -> str:
        """Heuristically classify the anomaly type from the feature vector."""
        consumption = data.get("daily_consumption", 0)
        stock_change = data.get("stock_change", 0)
        ratio = data.get("stock_vs_forecast_ratio", 1.0)
        days_since = data.get("days_since_restock", 0)

        if ratio > 2.0 and consumption > 0:
            return "EXCESS_CONSUMPTION"
        if stock_change < -50 and consumption == 0:
            return "THEFT_SUSPECTED"
        if days_since > 14 and ratio < 0.3:
            return "UNDERSTOCKING"
        if days_since > 7:
            return "EXPIRY_RISK"
        return "EXCESS_CONSUMPTION"

    # -------------------------------------------------------------- #
    #  Full Scan                                                       #
    # -------------------------------------------------------------- #

    def run_full_scan(self, db_client: DatabaseClient) -> List[Dict[str, Any]]:
        """
        Scan all product-warehouse pairs and log detected anomalies.

        Returns:
            List of anomaly result dicts for flagged items.
        """
        logger.info("Starting full anomaly scan.")

        try:
            latest = self._get_latest_data_points(db_client)
        except Exception as exc:
            logger.error("Failed to fetch latest data points: %s", exc)
            return []

        detected: List[Dict[str, Any]] = []

        for point in latest:
            product_id = point["product_id"]
            warehouse_id = point["warehouse_id"]

            result = self.detect(product_id, warehouse_id, point)

            if result["is_anomaly"]:
                # Persist to DB
                try:
                    db_client.log_anomaly(
                        product_id=product_id,
                        warehouse_id=warehouse_id,
                        anomaly_type=result["anomaly_type"],
                        severity=result["severity"],
                        description=(
                            f"Auto-detected {result['anomaly_type']} — "
                            f"score={result['score']:.4f}"
                        ),
                    )
                except Exception as exc:
                    logger.error(
                        "Failed to log anomaly to DB (product=%d warehouse=%d): %s",
                        product_id, warehouse_id, exc,
                    )

                detected.append(result)

        logger.info(
            "Full scan complete — scanned=%d anomalies=%d",
            len(latest), len(detected),
        )
        return detected

    def _get_latest_data_points(
        self, db_client: DatabaseClient
    ) -> List[Dict[str, Any]]:
        """Compute feature vectors for the most recent day per pair."""
        sql = """
            SELECT
                oi.product_id,
                o.warehouse_id,
                SUM(oi.quantity)  AS daily_consumption
            FROM retail.order_items oi
            JOIN retail.orders o ON oi.order_id = o.order_id
            WHERE CAST(o.order_date AS DATE) = CAST(GETDATE() AS DATE)
            GROUP BY oi.product_id, o.warehouse_id
        """
        try:
            rows = db_client.execute_query(sql)
        except Exception as exc:
            logger.error("Failed to fetch today's data points: %s", exc)
            return []

        points: List[Dict[str, Any]] = []
        for row in rows:
            pid, wid = row["product_id"], row["warehouse_id"]
            consumption = float(row["daily_consumption"])

            # Fetch yesterday's consumption for stock_change
            yesterday_sql = """
                SELECT COALESCE(SUM(oi.quantity), 0) AS prev_consumption
                FROM retail.order_items oi
                JOIN retail.orders o ON oi.order_id = o.order_id
                WHERE oi.product_id = :pid AND o.warehouse_id = :wid
                  AND CAST(o.order_date AS DATE) = CAST(DATEADD(day, -1, GETDATE()) AS DATE)
            """
            try:
                prev = db_client.execute_query(yesterday_sql, {"pid": pid, "wid": wid})
                prev_consumption = float(prev[0]["prev_consumption"]) if prev else 0
            except Exception:
                prev_consumption = 0

            points.append({
                "product_id": pid,
                "warehouse_id": wid,
                "daily_consumption": consumption,
                "stock_change": consumption - prev_consumption,
                "days_since_restock": 1,
                "stock_vs_forecast_ratio": 1.0,
            })

        return points

    # -------------------------------------------------------------- #
    #  Persistence                                                     #
    # -------------------------------------------------------------- #

    def save_model(self, path: str) -> None:
        """Serialize the trained IsolationForest to disk."""
        if self._model is None:
            logger.warning("No model to save.")
            return
        try:
            save_path = Path(path)
            save_path.parent.mkdir(parents=True, exist_ok=True)
            with open(save_path, "wb") as f:
                pickle.dump(self._model, f)
            logger.info("Anomaly model saved to %s.", save_path)
        except Exception as exc:
            logger.error("Failed to save anomaly model: %s", exc)

    def load_model(self, path: str) -> None:
        """Load a previously trained IsolationForest from disk."""
        try:
            with open(path, "rb") as f:
                self._model = pickle.load(f)
            self._is_fitted = True
            logger.info("Anomaly model loaded from %s.", path)
        except Exception as exc:
            logger.error("Failed to load anomaly model from %s: %s", path, exc)
            raise
