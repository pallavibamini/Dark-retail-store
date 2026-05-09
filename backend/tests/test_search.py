"""
BlackStores Tests — Search Router

Tests for POST /api/search/query, GET /api/search/health.
All Azure OpenAI and Azure Search calls are mocked.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch


class TestSearchQuery:
    """POST /api/search/query"""

    def test_valid_query_returns_200(self, client):
        with patch("backend.routers.search._generate_embedding", return_value=[0.1] * 1536), \
             patch("backend.routers.search._get_search_client") as mock_sc:

            mock_results = [
                {"content": "Test content", "source": "test.md", "category": "faq",
                 "@search.score": 0.95},
            ]
            search_client = MagicMock()
            search_client.search.return_value = mock_results
            mock_sc.return_value = search_client

            resp = client.post("/api/search/query", json={
                "query": "What is the return policy?",
                "search_type": "customer",
                "top_k": 5,
            })

            assert resp.status_code == 200
            body = resp.json()
            assert body["success"] is True
            results = body["data"]["results"]
            assert isinstance(results, list)
            assert len(results) > 0
            assert "content" in results[0]
            assert "score" in results[0]

    def test_empty_query_returns_422(self, client):
        resp = client.post("/api/search/query", json={
            "query": "",
            "search_type": "customer",
        })
        assert resp.status_code == 422

    def test_invalid_search_type_returns_422(self, client):
        resp = client.post("/api/search/query", json={
            "query": "test",
            "search_type": "invalid_type",
        })
        assert resp.status_code == 422

    def test_admin_search_type_accepted(self, client):
        with patch("backend.routers.search._generate_embedding", return_value=[0.1] * 1536), \
             patch("backend.routers.search._get_search_client") as mock_sc:

            search_client = MagicMock()
            search_client.search.return_value = []
            mock_sc.return_value = search_client

            resp = client.post("/api/search/query", json={
                "query": "warehouse SOP",
                "search_type": "admin",
                "top_k": 3,
            })
            assert resp.status_code == 200


class TestSearchHealth:
    """GET /api/search/health"""

    def test_health_returns_200(self, client):
        resp = client.get("/api/search/health")
        assert resp.status_code == 200
        body = resp.json()
        assert "data" in body
        assert "status" in body["data"]

    def test_health_not_configured(self, client):
        with patch("backend.routers.search.get_settings") as mock_settings:
            settings = MagicMock()
            settings.azure_search.endpoint = ""
            mock_settings.return_value = settings

            resp = client.get("/api/search/health")
            assert resp.status_code == 200
            assert resp.json()["data"]["status"] == "not_configured"
