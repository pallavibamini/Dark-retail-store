"""
BlackStores Tests — Prediction Router + ML Models

Tests for GET /api/predict/* endpoints, ForecastPredictor,
and AnomalyDetector severity classification.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from backend.ml.anomaly_model import AnomalyDetector


class TestPredictSummary:
    """GET /api/predict/summary"""

    def test_summary_returns_200(self, client):
        resp = client.get("/api/predict/summary", params={"warehouse_id": 1})
        assert resp.status_code == 200
        body = resp.json()
        assert "data" in body

    def test_summary_has_required_fields(self, client, mock_db):
        mock_db.execute_query.return_value = [{"cnt": 3}]
        mock_db.get_inventory_by_warehouse.return_value = [
            {"product_id": 1, "current_stock": 100, "reorder_point": 20},
        ]
        resp = client.get("/api/predict/summary", params={"warehouse_id": 1})
        assert resp.status_code == 200
        data = resp.json().get("data", {})
        for key in ("total_products", "products_needing_restock",
                     "active_anomalies", "avg_mape"):
            assert key in data, f"Missing key: {key}"


class TestRestockAlerts:
    """GET /api/predict/restock-alerts"""

    def test_restock_returns_200(self, client):
        resp = client.get("/api/predict/restock-alerts", params={"warehouse_id": 1})
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True

    def test_missing_warehouse_returns_422(self, client):
        resp = client.get("/api/predict/restock-alerts")
        assert resp.status_code == 422


class TestAnomalies:
    """GET /api/predict/anomalies"""

    def test_anomalies_returns_200(self, client):
        resp = client.get("/api/predict/anomalies", params={"warehouse_id": 1})
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True


class TestForecastEndpoint:
    """GET /api/predict/forecast"""

    def test_forecast_returns_200(self, client):
        resp = client.get("/api/predict/forecast",
                          params={"product_id": 1, "warehouse_id": 1, "days": 7})
        assert resp.status_code == 200

    def test_forecast_missing_params_returns_422(self, client):
        resp = client.get("/api/predict/forecast")
        assert resp.status_code == 422


class TestForecastPredictor:
    """Unit tests for ForecastPredictor.predict()"""

    def test_predict_returns_list_of_dicts(self):
        with patch("backend.ml.predict_forecast.ForecastPredictor._load_registry"), \
             patch("backend.ml.predict_forecast.ForecastPredictor._get_model") as mock_model, \
             patch("backend.ml.predict_forecast.ForecastPredictor._get_current_stock", return_value=100):

            import pandas as pd
            import numpy as np

            # Mock Prophet model
            model = MagicMock()
            forecast_df = pd.DataFrame({
                "ds": pd.date_range("2026-05-07", periods=7),
                "yhat": np.random.uniform(10, 50, 7),
                "yhat_lower": np.random.uniform(5, 20, 7),
                "yhat_upper": np.random.uniform(40, 70, 7),
            })
            model.predict.return_value = forecast_df
            mock_model.return_value = model

            from backend.ml.predict_forecast import ForecastPredictor
            predictor = ForecastPredictor.__new__(ForecastPredictor)
            predictor._registry = {"1_1": {"model_path": "test.pkl", "mape": 10}}
            predictor._model_cache = {"1_1": model}
            predictor._db = MagicMock()
            predictor._db.execute_query.return_value = [{"current_stock": 100}]

            result = predictor.predict(1, 1, days_ahead=7)

            assert isinstance(result, list)
            assert len(result) == 7
            for row in result:
                assert "date" in row
                assert "predicted_quantity" in row
                assert "restock_flag" in row


class TestAnomalyDetectorSeverity:
    """Unit tests for AnomalyDetector.classify_severity()"""

    def test_critical_score(self):
        assert AnomalyDetector.classify_severity(-0.9) == "CRITICAL"

    def test_medium_score(self):
        assert AnomalyDetector.classify_severity(-0.15) == "MEDIUM"

    def test_low_score(self):
        assert AnomalyDetector.classify_severity(-0.05) == "LOW"

    def test_boundary_critical(self):
        assert AnomalyDetector.classify_severity(-0.25) == "CRITICAL"

    def test_boundary_medium(self):
        assert AnomalyDetector.classify_severity(-0.10) == "MEDIUM"

    def test_positive_score(self):
        assert AnomalyDetector.classify_severity(0.3) == "LOW"
