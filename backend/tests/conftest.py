"""
BlackStores Test Suite — Shared Fixtures

Provides a TestClient fixture for the FastAPI app and common
mock helpers used across all test modules.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def mock_db():
    """Mock DatabaseClient shared across the session."""
    db = MagicMock()
    db.health_check.return_value = True
    db.execute_query.return_value = []
    db.execute_non_query.return_value = 1
    db.get_inventory_by_warehouse.return_value = []
    db.get_historical_sales.return_value = []
    db.get_low_stock_products.return_value = []
    db.log_anomaly.return_value = None
    db.save_forecast.return_value = None
    db.create_agent_session.return_value = 1
    db.close_session.return_value = None
    return db


@pytest.fixture()
def client(mock_db):
    """
    FastAPI TestClient with mocked database and model registry.

    All Azure OpenAI calls are patched to avoid real API usage.
    """
    with patch("backend.database.sql_client.DatabaseClient", return_value=mock_db), \
         patch("backend.ml.predict_forecast.ForecastPredictor") as MockPredictor:

        predictor = MagicMock()
        predictor._registry = {"1_1": {"model_path": "test.pkl", "mape": 12.5}}
        predictor.predict.return_value = [
            {
                "date": "2026-05-07",
                "product_id": 1,
                "warehouse_id": 1,
                "predicted_quantity": 25,
                "lower_bound": 18,
                "upper_bound": 32,
                "restock_flag": False,
            }
        ]
        predictor.predict_batch.return_value = predictor.predict.return_value
        predictor.get_restock_alerts.return_value = []
        MockPredictor.return_value = predictor

        from backend.main import app, app_state

        app_state["db"] = mock_db
        app_state["predictor"] = predictor

        with TestClient(app) as tc:
            yield tc


@pytest.fixture()
def sample_order():
    """Valid order payload for ingestion tests."""
    return {
        "customer_id": 1,
        "warehouse_id": 1,
        "status": "pending",
        "items": [
            {"product_id": 1, "quantity": 3, "unit_price": 49.99},
            {"product_id": 2, "quantity": 1, "unit_price": 29.50},
        ],
    }


@pytest.fixture()
def sample_inventory_snapshot():
    """Valid inventory snapshot payload."""
    return {
        "product_id": 1,
        "warehouse_id": 1,
        "current_stock": 120,
        "expiry_date": "2026-06-15",
        "batch_number": "B-2026-0501",
    }


@pytest.fixture()
def sample_product():
    """Valid product payload."""
    return {
        "name": "Amul Toned Milk 500ml",
        "category": "Dairy",
        "subcategory": "Milk",
        "unit_price": 27.0,
        "unit_of_measure": "pack",
        "reorder_point": 50,
        "shelf_life_days": 5,
        "is_active": True,
    }
