"""
BlackStores Tests — Agent Router

Tests for POST /api/agent/chat, GET /api/agent/session/{id},
DELETE /api/agent/session/{id}, POST /api/agent/escalate.
All LLM calls are mocked via unittest.mock.patch.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch


def _mock_orchestrator_route(*args, **kwargs):
    """Fake orchestrator response."""
    return {
        "response": "Hello! How can I help you today?",
        "agent_used": "customer_agent",
        "sources": [],
        "escalated": False,
        "data": {},
        "tool_used": "none",
    }


class TestAgentChat:
    """POST /api/agent/chat"""

    def test_customer_chat_returns_200(self, client):
        with patch("backend.routers.agent._route_to_agent", side_effect=_mock_orchestrator_route):
            resp = client.post("/api/agent/chat", json={
                "user_type": "customer",
                "message": "What products do you have?",
            })
            assert resp.status_code == 200
            body = resp.json()
            assert body["success"] is True
            data = body["data"]
            assert "session_id" in data
            assert "response" in data
            assert len(data["response"]) > 0

    def test_admin_chat_returns_200(self, client):
        with patch("backend.routers.agent._route_to_agent", side_effect=_mock_orchestrator_route):
            resp = client.post("/api/agent/chat", json={
                "user_type": "admin",
                "message": "Show me restock alerts",
                "warehouse_id": "1",
            })
            assert resp.status_code == 200
            assert resp.json()["success"] is True

    def test_session_id_persists(self, client):
        with patch("backend.routers.agent._route_to_agent", side_effect=_mock_orchestrator_route):
            # First message — no session_id provided
            resp1 = client.post("/api/agent/chat", json={
                "user_type": "customer",
                "message": "Hello",
            })
            session_id = resp1.json()["data"]["session_id"]
            assert session_id is not None

            # Second message — reuse session_id
            resp2 = client.post("/api/agent/chat", json={
                "user_type": "customer",
                "message": "What is your return policy?",
                "session_id": session_id,
            })
            assert resp2.json()["data"]["session_id"] == session_id

    def test_empty_message_returns_422(self, client):
        resp = client.post("/api/agent/chat", json={
            "user_type": "customer",
            "message": "",
        })
        assert resp.status_code == 422

    def test_invalid_user_type_returns_422(self, client):
        resp = client.post("/api/agent/chat", json={
            "user_type": "unknown",
            "message": "test",
        })
        assert resp.status_code == 422


class TestAgentSession:
    """GET /api/agent/session/{session_id}"""

    def test_existing_session_returns_200(self, client):
        with patch("backend.routers.agent._route_to_agent", side_effect=_mock_orchestrator_route):
            # Create session via chat
            resp = client.post("/api/agent/chat", json={
                "user_type": "customer",
                "message": "Hello",
            })
            session_id = resp.json()["data"]["session_id"]

            # Retrieve session metadata
            resp2 = client.get(f"/api/agent/session/{session_id}")
            assert resp2.status_code == 200
            data = resp2.json()["data"]
            assert data["session_id"] == session_id
            assert data["user_type"] == "customer"
            assert data["message_count"] >= 2  # user + assistant
            assert "started_at" in data
            assert "duration_seconds" in data

    def test_nonexistent_session_returns_not_found(self, client):
        resp = client.get("/api/agent/session/nonexistent-123")
        assert resp.status_code == 200  # returns 200 with success=False
        assert resp.json()["success"] is False


class TestAgentSessionDelete:
    """DELETE /api/agent/session/{session_id}"""

    def test_close_existing_session(self, client, mock_db):
        with patch("backend.routers.agent._route_to_agent", side_effect=_mock_orchestrator_route):
            resp = client.post("/api/agent/chat", json={
                "user_type": "customer",
                "message": "Hello",
            })
            session_id = resp.json()["data"]["session_id"]

            resp2 = client.delete(f"/api/agent/session/{session_id}")
            assert resp2.status_code == 200
            assert resp2.json()["success"] is True

            # Session should be gone
            resp3 = client.get(f"/api/agent/session/{session_id}")
            assert resp3.json()["success"] is False


class TestAgentEscalate:
    """POST /api/agent/escalate"""

    def test_escalate_existing_session(self, client):
        with patch("backend.routers.agent._route_to_agent", side_effect=_mock_orchestrator_route):
            resp = client.post("/api/agent/chat", json={
                "user_type": "customer",
                "message": "I need help",
            })
            session_id = resp.json()["data"]["session_id"]

            resp2 = client.post("/api/agent/escalate", json={
                "session_id": session_id,
                "reason": "Customer requested human agent",
            })
            assert resp2.status_code == 200
            assert resp2.json()["data"]["escalated"] is True

    def test_escalate_nonexistent_session(self, client):
        resp = client.post("/api/agent/escalate", json={
            "session_id": "fake-id",
            "reason": "test",
        })
        assert resp.status_code == 200
        assert resp.json()["success"] is False
