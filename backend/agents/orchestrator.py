"""
BlackStores AI Platform — Agent Orchestrator

Central coordinator that routes messages to the appropriate
specialised agent based on user type and intent keywords.
Maintains per-session conversation history (last 10 messages).
"""

from __future__ import annotations

import time
from collections import defaultdict
from typing import Any, Dict, List, Optional

from backend.config.settings import get_settings, setup_logger
from backend.database.sql_client import DatabaseClient

logger = setup_logger("blackstores.agents.orchestrator")

MAX_HISTORY = 10

# Keyword sets for admin intent classification
_INVENTORY_KEYWORDS = frozenset([
    "restock", "forecast", "stock", "inventory", "demand",
    "product", "warehouse", "supply", "order", "reorder",
])

_ANOMALY_KEYWORDS = frozenset([
    "anomaly", "alert", "theft", "expiry", "suspicious",
    "unusual", "spike", "drop", "abnormal", "critical",
])


class AgentOrchestrator:
    """
    Routes incoming messages to the correct specialised agent.

    Routing logic:
      - customer  → CustomerAssistantAgent
      - admin + inventory keywords → InventoryAnalystAgent
      - admin + anomaly keywords  → AnomalyReportAgent (with live data)
      - admin + ambiguous          → InventoryAnalystAgent (default)
    """

    def __init__(
        self,
        settings=None,
        db_client: Optional[DatabaseClient] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._db = db_client or DatabaseClient()

        # Lazy-loaded agents (initialised on first use)
        self._customer_agent = None
        self._inventory_agent = None
        self._anomaly_agent = None

        # In-memory session store: session_id → list of messages
        self._sessions: Dict[str, List[Dict[str, str]]] = defaultdict(list)

        logger.info("AgentOrchestrator initialised.")

    # ------------------------------------------------------------------ #
    #  Lazy Agent Initialisation                                           #
    # ------------------------------------------------------------------ #

    def _get_customer_agent(self):
        if self._customer_agent is None:
            from backend.agents.customer_agent import CustomerAssistantAgent
            self._customer_agent = CustomerAssistantAgent(self._settings)
        return self._customer_agent

    def _get_inventory_agent(self):
        if self._inventory_agent is None:
            from backend.agents.inventory_agent import InventoryAnalystAgent
            self._inventory_agent = InventoryAnalystAgent(self._settings)
        return self._inventory_agent

    def _get_anomaly_agent(self):
        if self._anomaly_agent is None:
            from backend.agents.anomaly_agent import AnomalyReportAgent
            self._anomaly_agent = AnomalyReportAgent(self._settings)
        return self._anomaly_agent

    # ------------------------------------------------------------------ #
    #  Session History Management                                          #
    # ------------------------------------------------------------------ #

    def _add_message(self, session_id: str, role: str, content: str) -> None:
        """Append a message and trim to the last MAX_HISTORY entries."""
        self._sessions[session_id].append({"role": role, "content": content})
        if len(self._sessions[session_id]) > MAX_HISTORY:
            self._sessions[session_id] = self._sessions[session_id][-MAX_HISTORY:]

    def _get_history(self, session_id: str) -> List[Dict[str, str]]:
        """Return the current conversation history for a session."""
        return list(self._sessions.get(session_id, []))

    # ------------------------------------------------------------------ #
    #  Intent Classification                                               #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _classify_admin_intent(message: str) -> str:
        """
        Classify an admin message into 'inventory' or 'anomaly'.

        Falls back to 'inventory' for ambiguous queries.
        """
        lower = message.lower()
        tokens = set(lower.split())

        anomaly_score = len(tokens & _ANOMALY_KEYWORDS)
        inventory_score = len(tokens & _INVENTORY_KEYWORDS)

        if anomaly_score > inventory_score:
            return "anomaly"
        if inventory_score > 0:
            return "inventory"

        # Substring match as fallback
        for kw in _ANOMALY_KEYWORDS:
            if kw in lower:
                return "anomaly"
        for kw in _INVENTORY_KEYWORDS:
            if kw in lower:
                return "inventory"

        return "inventory"  # default

    # ------------------------------------------------------------------ #
    #  Main Routing Method                                                 #
    # ------------------------------------------------------------------ #

    def route(
        self,
        session_id: str,
        user_type: str,
        message: str,
        warehouse_id: Optional[str] = None,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, Any]:
        """
        Route a message to the appropriate agent and return the response.

        Args:
            session_id:   Unique session identifier.
            user_type:    'customer' or 'admin'.
            message:      The user's message.
            warehouse_id: Target warehouse (admin context).
            history:      External history (merged with internal store).

        Returns:
            {response, agent_used, sources, escalated, data, tool_used}
        """
        start = time.perf_counter()

        # Merge external history if provided
        if history:
            for msg in history:
                if msg not in self._sessions.get(session_id, []):
                    self._add_message(session_id, msg["role"], msg["content"])

        # Record user message
        self._add_message(session_id, "user", message)
        current_history = self._get_history(session_id)

        result: Dict[str, Any] = {
            "response": "",
            "agent_used": "unknown",
            "sources": [],
            "escalated": False,
            "data": {},
            "tool_used": "none",
        }

        try:
            if user_type == "customer":
                result = self._route_customer(session_id, message, current_history)

            elif user_type == "admin":
                intent = self._classify_admin_intent(message)
                logger.info(
                    "Admin intent classified — session=%s intent=%s",
                    session_id, intent,
                )

                if intent == "anomaly":
                    result = self._route_anomaly(
                        session_id, message, warehouse_id, current_history
                    )
                else:
                    result = self._route_inventory(
                        session_id, message, warehouse_id, current_history
                    )
            else:
                logger.warning("Unknown user_type '%s' — defaulting to customer.", user_type)
                result = self._route_customer(session_id, message, current_history)

        except Exception as exc:
            logger.error("Orchestrator routing failed: %s", exc)
            result["response"] = (
                "I'm sorry, something went wrong while processing your request. "
                "Please try again."
            )
            result["agent_used"] = "error_fallback"

        # Record assistant response
        self._add_message(session_id, "assistant", result["response"])

        elapsed = round((time.perf_counter() - start) * 1000, 2)
        logger.info(
            "Orchestrator routed — session=%s user_type=%s agent=%s latency=%.2f ms",
            session_id, user_type, result["agent_used"], elapsed,
        )

        return result

    # ------------------------------------------------------------------ #
    #  Agent-Specific Routing                                              #
    # ------------------------------------------------------------------ #

    def _route_customer(
        self, session_id: str, message: str, history: List[Dict[str, str]]
    ) -> Dict[str, Any]:
        """Route to the CustomerAssistantAgent."""
        try:
            agent = self._get_customer_agent()
            agent_result = agent.respond(session_id, message, history)

            return {
                "response": agent_result.get("response", ""),
                "agent_used": "customer_agent",
                "sources": agent_result.get("sources", []),
                "escalated": agent_result.get("escalated", False),
                "data": {},
                "tool_used": agent_result.get("tool_used", "none"),
            }
        except Exception as exc:
            logger.error("Customer agent routing failed: %s", exc)
            return {
                "response": (
                    "Let me connect you with our support team for this."
                ),
                "agent_used": "customer_agent",
                "sources": [],
                "escalated": True,
                "data": {},
                "tool_used": "error_fallback",
            }

    def _route_inventory(
        self,
        session_id: str,
        message: str,
        warehouse_id: Optional[str],
        history: List[Dict[str, str]],
    ) -> Dict[str, Any]:
        """Route to the InventoryAnalystAgent."""
        try:
            agent = self._get_inventory_agent()
            agent_result = agent.respond(
                session_id, message, warehouse_id, history
            )

            return {
                "response": agent_result.get("response", ""),
                "agent_used": "inventory_agent",
                "sources": agent_result.get("sources", []),
                "escalated": False,
                "data": agent_result.get("data", {}),
                "tool_used": agent_result.get("tool_used", "none"),
            }
        except Exception as exc:
            logger.error("Inventory agent routing failed: %s", exc)
            return {
                "response": (
                    "Unable to complete the inventory analysis at this time. "
                    "Please try again shortly."
                ),
                "agent_used": "inventory_agent",
                "sources": [],
                "escalated": False,
                "data": {},
                "tool_used": "error_fallback",
            }

    def _route_anomaly(
        self,
        session_id: str,
        message: str,
        warehouse_id: Optional[str],
        history: List[Dict[str, str]],
    ) -> Dict[str, Any]:
        """
        Route to the AnomalyReportAgent.

        First fetches live anomaly data via AnomalyDetector,
        then passes it to the agent for report generation.
        """
        try:
            wid = warehouse_id or "1"

            # Fetch raw anomalies from the database
            anomaly_sql = """
                SELECT al.anomaly_id, al.product_id, p.name AS product_name,
                       al.anomaly_type, al.severity, al.description,
                       al.detected_at
                FROM analytics.anomaly_logs al
                JOIN retail.products p ON al.product_id = p.product_id
                WHERE al.warehouse_id = :wid AND al.is_resolved = 0
                ORDER BY
                    CASE al.severity
                        WHEN 'CRITICAL' THEN 0
                        WHEN 'MEDIUM' THEN 1
                        WHEN 'LOW' THEN 2
                    END
            """
            raw_anomalies = self._db.execute_query(anomaly_sql, {"wid": int(wid)})

            # Generate report
            agent = self._get_anomaly_agent()
            report = agent.generate_report(wid, raw_anomalies)

            return {
                "response": report,
                "agent_used": "anomaly_agent",
                "sources": [],
                "escalated": False,
                "data": {
                    "total_anomalies": len(raw_anomalies),
                    "warehouse_id": wid,
                },
                "tool_used": "anomaly_report",
            }

        except Exception as exc:
            logger.error("Anomaly agent routing failed: %s", exc)
            return {
                "response": (
                    "Unable to generate the anomaly report at this time. "
                    "Please check the anomaly dashboard directly."
                ),
                "agent_used": "anomaly_agent",
                "sources": [],
                "escalated": False,
                "data": {},
                "tool_used": "error_fallback",
            }
