"""
BlackStores AI Platform — Demand Forecasting Model Training

Trains per-product-per-warehouse Prophet models on historical sales,
evaluates on a 7-day holdout, and persists models + registry to disk.
"""

from __future__ import annotations

import json
import pickle
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from prophet import Prophet
from sklearn.metrics import mean_absolute_error

from backend.config.settings import setup_logger
from backend.database.sql_client import DatabaseClient

logger = setup_logger("blackstores.ml.train_forecast")

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
MODELS_DIR = Path(__file__).parent / "models"
REGISTRY_PATH = MODELS_DIR / "model_registry.json"

MIN_DATA_POINTS = 14
HOLDOUT_DAYS = 7


# ---------------------------------------------------------------------------
# Feature Engineering
# ---------------------------------------------------------------------------

def _add_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add engineered features to a Prophet-formatted DataFrame.

    Columns added:
      - is_weekend        (1 if Saturday/Sunday)
      - is_month_end      (1 if within last 3 days of month)
      - rolling_7d_avg    (7-day rolling mean of y)
      - rolling_14d_avg   (14-day rolling mean of y)
    """
    df = df.copy()
    df["ds"] = pd.to_datetime(df["ds"])
    df = df.sort_values("ds").reset_index(drop=True)

    df["is_weekend"] = df["ds"].dt.dayofweek.isin([5, 6]).astype(int)
    df["is_month_end"] = (
        (df["ds"].dt.days_in_month - df["ds"].dt.day) < 3
    ).astype(int)

    df["rolling_7d_avg"] = (
        df["y"].rolling(window=7, min_periods=1).mean()
    )
    df["rolling_14d_avg"] = (
        df["y"].rolling(window=14, min_periods=1).mean()
    )

    return df


# ---------------------------------------------------------------------------
# Single Model Training
# ---------------------------------------------------------------------------

def _train_single_model(
    df: pd.DataFrame,
    product_id: int,
    warehouse_id: int,
) -> Optional[Dict[str, Any]]:
    """
    Train a Prophet model for one product-warehouse pair.

    Returns a result dict on success or None on failure.
    """
    if len(df) < MIN_DATA_POINTS:
        logger.warning(
            "Skipping product=%d warehouse=%d — only %d data point(s) "
            "(minimum %d required).",
            product_id,
            warehouse_id,
            len(df),
            MIN_DATA_POINTS,
        )
        return None

    try:
        # Feature engineering
        df = _add_features(df)

        # Train / holdout split
        train_df = df.iloc[:-HOLDOUT_DAYS]
        test_df = df.iloc[-HOLDOUT_DAYS:]

        if train_df.empty or test_df.empty:
            logger.warning(
                "Insufficient data after split for product=%d warehouse=%d.",
                product_id,
                warehouse_id,
            )
            return None

        # Build Prophet model with additional regressors
        model = Prophet(
            daily_seasonality=True,
            weekly_seasonality=True,
            yearly_seasonality=False,
            changepoint_prior_scale=0.05,
        )
        model.add_regressor("is_weekend")
        model.add_regressor("is_month_end")
        model.add_regressor("rolling_7d_avg")
        model.add_regressor("rolling_14d_avg")

        model.fit(train_df[["ds", "y", "is_weekend", "is_month_end",
                            "rolling_7d_avg", "rolling_14d_avg"]])

        # Predict on holdout
        forecast = model.predict(
            test_df[["ds", "is_weekend", "is_month_end",
                      "rolling_7d_avg", "rolling_14d_avg"]]
        )

        y_true = test_df["y"].values
        y_pred = forecast["yhat"].values

        mae = float(mean_absolute_error(y_true, y_pred))
        mape = float(
            np.mean(np.abs((y_true - y_pred) / np.where(y_true == 0, 1, y_true)))
            * 100
        )

        # Persist model
        model_filename = f"{product_id}_{warehouse_id}.pkl"
        model_path = MODELS_DIR / model_filename
        with open(model_path, "wb") as f:
            pickle.dump(model, f)

        logger.info(
            "Trained model product=%d warehouse=%d — MAE=%.2f  MAPE=%.2f%%  "
            "data_points=%d  saved=%s",
            product_id,
            warehouse_id,
            mae,
            mape,
            len(df),
            model_filename,
        )

        return {
            "product_id": product_id,
            "warehouse_id": warehouse_id,
            "model_path": model_filename,
            "mae": round(mae, 4),
            "mape": round(mape, 4),
            "data_points": len(df),
            "trained_at": datetime.utcnow().isoformat(),
        }

    except Exception as exc:
        logger.error(
            "Training failed for product=%d warehouse=%d: %s",
            product_id,
            warehouse_id,
            exc,
        )
        return None


# ---------------------------------------------------------------------------
# Batch Training
# ---------------------------------------------------------------------------

def _get_all_product_warehouse_pairs(db_client: DatabaseClient) -> List[Dict]:
    """Fetch every active product-warehouse combination from inventory."""
    sql = """
        SELECT DISTINCT i.product_id, i.warehouse_id
        FROM retail.inventory i
        JOIN retail.products p ON i.product_id = p.product_id
        WHERE p.is_active = 1
        ORDER BY i.product_id, i.warehouse_id
    """
    try:
        return db_client.execute_query(sql)
    except Exception as exc:
        logger.error("Failed to fetch product-warehouse pairs: %s", exc)
        return []


def train_all_models(
    db_client: DatabaseClient,
    days_history: int = 90,
) -> Dict[str, Any]:
    """
    Train Prophet models for every product-warehouse combination.

    Args:
        db_client:     Initialised DatabaseClient instance.
        days_history:  Number of historical days to fetch for training.

    Returns:
        Summary dict with counts and average metrics.
    """
    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    pairs = _get_all_product_warehouse_pairs(db_client)
    if not pairs:
        logger.warning("No product-warehouse pairs found. Nothing to train.")
        return {"trained": 0, "skipped": 0, "failed": 0}

    logger.info(
        "Starting batch training — %d pair(s), %d days history.",
        len(pairs),
        days_history,
    )

    registry: Dict[str, Any] = {}
    trained_count = 0
    skipped_count = 0
    failed_count = 0
    all_mae: List[float] = []
    all_mape: List[float] = []

    for pair in pairs:
        product_id = pair["product_id"]
        warehouse_id = pair["warehouse_id"]

        # Fetch historical daily sales
        try:
            sales_rows = db_client.get_historical_sales(
                product_id, warehouse_id, days_history
            )
        except Exception as exc:
            logger.error(
                "Data fetch failed for product=%d warehouse=%d: %s",
                product_id,
                warehouse_id,
                exc,
            )
            failed_count += 1
            continue

        if not sales_rows:
            logger.warning(
                "No sales data for product=%d warehouse=%d. Skipping.",
                product_id,
                warehouse_id,
            )
            skipped_count += 1
            continue

        # Build DataFrame in Prophet format
        df = pd.DataFrame(sales_rows)
        df = df.rename(columns={"sale_date": "ds", "total_quantity": "y"})
        df["ds"] = pd.to_datetime(df["ds"])
        df["y"] = df["y"].astype(float)

        result = _train_single_model(df, product_id, warehouse_id)

        if result is None:
            skipped_count += 1
            continue

        trained_count += 1
        all_mae.append(result["mae"])
        all_mape.append(result["mape"])

        registry_key = f"{product_id}_{warehouse_id}"
        registry[registry_key] = result

    # Save registry
    try:
        with open(REGISTRY_PATH, "w") as f:
            json.dump(registry, f, indent=2)
        logger.info("Model registry saved to %s.", REGISTRY_PATH)
    except Exception as exc:
        logger.error("Failed to save model registry: %s", exc)

    avg_mae = float(np.mean(all_mae)) if all_mae else 0.0
    avg_mape = float(np.mean(all_mape)) if all_mape else 0.0

    summary = {
        "trained": trained_count,
        "skipped": skipped_count,
        "failed": failed_count,
        "avg_mae": round(avg_mae, 4),
        "avg_mape": round(avg_mape, 4),
    }

    logger.info(
        "Training complete — trained=%d  skipped=%d  failed=%d  "
        "avg_MAE=%.4f  avg_MAPE=%.4f%%",
        trained_count,
        skipped_count,
        failed_count,
        avg_mae,
        avg_mape,
    )

    return summary


# ---------------------------------------------------------------------------
# CLI Entry Point
# ---------------------------------------------------------------------------

def main() -> None:
    """Initialise the DB client and run full batch training."""
    logger.info("=== BlackStores Forecast Training Job Started ===")

    try:
        db_client = DatabaseClient()
        if not db_client.health_check():
            logger.error("Database unreachable. Aborting training job.")
            return

        summary = train_all_models(db_client, days_history=90)
        logger.info("Final summary: %s", json.dumps(summary))

    except Exception as exc:
        logger.critical("Training job crashed: %s", exc)
        raise
    finally:
        logger.info("=== BlackStores Forecast Training Job Finished ===")


if __name__ == "__main__":
    main()
