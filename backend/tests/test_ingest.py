"""
BlackStores Tests — Ingestion Router

Tests for POST /api/ingest/orders, /inventory, /products
and GET /api/ingest/status.
"""

from __future__ import annotations


class TestIngestOrders:
    """POST /api/ingest/orders"""

    def test_valid_order_returns_200(self, client, sample_order):
        resp = client.post("/api/ingest/orders", json=[sample_order])
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["ingested"] >= 0
        assert body["data"]["total_submitted"] == 1

    def test_multiple_orders(self, client, sample_order):
        resp = client.post("/api/ingest/orders", json=[sample_order, sample_order])
        assert resp.status_code == 200
        assert resp.json()["data"]["total_submitted"] == 2

    def test_missing_required_fields_returns_422(self, client):
        invalid = {"customer_id": 1}  # missing warehouse_id, items
        resp = client.post("/api/ingest/orders", json=[invalid])
        assert resp.status_code == 422

    def test_empty_items_returns_422(self, client):
        bad = {
            "customer_id": 1,
            "warehouse_id": 1,
            "status": "pending",
            "items": [],
        }
        resp = client.post("/api/ingest/orders", json=[bad])
        assert resp.status_code == 422

    def test_invalid_status_returns_422(self, client, sample_order):
        sample_order["status"] = "invalid_status"
        resp = client.post("/api/ingest/orders", json=[sample_order])
        assert resp.status_code == 422


class TestIngestInventory:
    """POST /api/ingest/inventory"""

    def test_valid_snapshot_returns_200(self, client, sample_inventory_snapshot):
        resp = client.post("/api/ingest/inventory", json=[sample_inventory_snapshot])
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["total_submitted"] == 1

    def test_negative_stock_returns_422(self, client):
        bad = {
            "product_id": 1,
            "warehouse_id": 1,
            "current_stock": -5,
        }
        resp = client.post("/api/ingest/inventory", json=[bad])
        assert resp.status_code == 422


class TestIngestProducts:
    """POST /api/ingest/products"""

    def test_valid_product_returns_200(self, client, sample_product):
        resp = client.post("/api/ingest/products", json=[sample_product])
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["upserted"] >= 0

    def test_empty_name_returns_422(self, client):
        bad = {"name": "", "category": "Dairy", "unit_price": 10.0}
        resp = client.post("/api/ingest/products", json=[bad])
        assert resp.status_code == 422


class TestIngestStatus:
    """GET /api/ingest/status"""

    def test_status_returns_200(self, client):
        resp = client.get("/api/ingest/status")
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert "data" in body
