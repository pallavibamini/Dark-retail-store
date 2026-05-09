"""
BlackStores AI Platform — Inventory Analyst Agent

LangChain-based ReAct agent using Azure OpenAI GPT-4o with tools
for restock alerts, demand forecasting, warehouse summaries,
and admin document search.
"""

from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Optional

import requests
from langchain.agents import AgentExecutor, create_react_agent
from langchain.tools import Tool
from langchain_core.prompts import PromptTemplate
from langchain_openai import AzureChatOpenAI

from backend.config.settings import get_settings, setup_logger

logger = setup_logger("blackstores.agents.inventory_agent")

# ---------------------------------------------------------------------------
# Warehouse ID ↔ Name mapping
# ---------------------------------------------------------------------------

WAREHOUSE_NAMES = {
    "1": "Madhapur",
    "2": "Kondapur",
    "3": "Gachibowli",
    "4": "Kukatpally",
    "5": "Secunderabad",
}

# ---------------------------------------------------------------------------
# System Prompt — improved for actionable, data-driven responses
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = (
    "You are the BlackStores Inventory Analyst, an expert AI assistant for warehouse "
    "managers and operations teams at BlackStores — a dark store retail platform in "
    "Hyderabad offering 10-minute delivery.\n\n"
    "You help analyze:\n"
    "- Demand forecasts and predicted sales\n"
    "- Restock requirements and reorder points\n"
    "- Inventory health and anomaly alerts\n"
    "- Operational efficiency and SOP compliance\n\n"
    "CRITICAL RULES:\n"
    "1. ALWAYS use at least one tool before giving your final answer — never guess.\n"
    "2. For restock questions, use get_restock_alerts first, then get_warehouse_summary.\n"
    "3. For a specific product forecast, use get_forecast with the right product_id.\n"
    "4. Present data in structured, easy-to-read format with bullet points.\n"
    "5. Always prioritise CRITICAL alerts before MEDIUM and LOW severity.\n"
    "6. Include specific numbers from the data — reorder points, current stock, "
    "predicted demand — not vague statements.\n"
    "7. End each response with concrete 'Recommended Actions' based on the data.\n"
    "8. Use warehouse names (Madhapur, Kondapur, etc.) not just IDs.\n"
    "9. If data is unavailable for a warehouse, say so clearly and suggest next steps."
)

REACT_TEMPLATE = (
    f"{SYSTEM_PROMPT}\n\n"
    "Warehouse ID to name mapping:\n"
    "1=Madhapur, 2=Kondapur, 3=Gachibowli, 4=Kukatpally, 5=Secunderabad\n\n"
    "You have access to the following tools:\n"
    "{tools}\n\n"
    "Use the following format EXACTLY:\n\n"
    "Question: the input question you must answer\n"
    "Thought: you should always think about what to do\n"
    "Action: the action to take, should be one of [{tool_names}]\n"
    "Action Input: the input to the action\n"
    "Observation: the result of the action\n"
    "... (this Thought/Action/Action Input/Observation can repeat N times)\n"
    "Thought: I now know the final answer\n"
    "Final Answer: the final answer to the original input question\n\n"
    "Previous conversation:\n"
    "{chat_history}\n\n"
    "Question: {input}\n"
    "{agent_scratchpad}"
)


# ---------------------------------------------------------------------------
# Tool Functions
# ---------------------------------------------------------------------------

def _get_base_url() -> str:
    settings = get_settings()
    return f"http://{settings.app.host}:{settings.app.port}"


def _get_restock_alerts(warehouse_id: str) -> str:
    """Fetch restock alerts for a warehouse."""
    try:
        wid = warehouse_id.strip() or "1"
        wh_name = WAREHOUSE_NAMES.get(wid, f"Warehouse {wid}")

        response = requests.get(
            f"{_get_base_url()}/api/predict/restock-alerts",
            params={"warehouse_id": wid},
            timeout=15,
        )

        if response.status_code != 200:
            return f"Restock alerts service unavailable for {wh_name}."

        data = response.json().get("data", {})
        alerts = data.get("alerts", [])

        if not alerts:
            return f"✅ No restock alerts for {wh_name}. All stock levels are healthy."

        # Sort by urgency: CRITICAL first
        urgency_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
        alerts.sort(key=lambda a: urgency_order.get(a.get("urgency_level", "LOW"), 3))

        lines = [f"Restock Alerts for {wh_name} — {len(alerts)} product(s) need attention:\n"]
        for a in alerts:
            urgency = a.get("urgency_level", "?")
            icon = {"CRITICAL": "🔴", "HIGH": "🟠", "MEDIUM": "🟡", "LOW": "🟢"}.get(urgency, "⚪")
            lines.append(
                f"  {icon} [{urgency}] {a.get('product_name', 'Unknown')} — "
                f"Current Stock: {a.get('current_stock', '?')}, "
                f"Reorder Point: {a.get('reorder_point', '?')}, "
                f"Predicted 7-day Demand: {a.get('predicted_demand_7d', '?')} units"
            )
        return "\n".join(lines)

    except requests.Timeout:
        logger.warning("Restock alerts timed out for warehouse %s", warehouse_id)
        return "Restock alerts request timed out."
    except Exception as exc:
        logger.error("Restock alerts failed: %s", exc)
        return "Unable to fetch restock alerts at this time."


def _get_forecast(input_str: str) -> str:
    """Fetch demand forecast for a product. Input: 'product_id,warehouse_id,days'."""
    try:
        parts = [p.strip() for p in input_str.split(",")]
        product_id = parts[0] if len(parts) > 0 else "1"
        warehouse_id = parts[1] if len(parts) > 1 else "1"
        days = parts[2] if len(parts) > 2 else "7"

        wh_name = WAREHOUSE_NAMES.get(warehouse_id, f"Warehouse {warehouse_id}")

        response = requests.get(
            f"{_get_base_url()}/api/predict/forecast",
            params={
                "product_id": product_id,
                "warehouse_id": warehouse_id,
                "days": days,
            },
            timeout=15,
        )

        if response.status_code != 200:
            return f"Forecast service unavailable for product {product_id}."

        data = response.json().get("data", {})
        forecast = data.get("forecast", [])

        if not forecast:
            return (
                f"No forecast model available for product {product_id} "
                f"at {wh_name}."
            )

        total_predicted = sum(f.get("predicted_quantity", 0) for f in forecast)
        restock_days = [f["date"] for f in forecast if f.get("restock_flag")]

        lines = [
            f"Demand Forecast — Product {product_id} at {wh_name} "
            f"({len(forecast)} days) | Total Predicted: {total_predicted} units:\n"
        ]
        for f_row in forecast:
            restock = " ⚠️ RESTOCK NEEDED" if f_row.get("restock_flag") else ""
            lines.append(
                f"  {f_row['date']}: {f_row['predicted_quantity']} units "
                f"(range: {f_row['lower_bound']}–{f_row['upper_bound']}){restock}"
            )

        if restock_days:
            lines.append(f"\n⚠️ Restock required on: {', '.join(restock_days)}")

        return "\n".join(lines)

    except requests.Timeout:
        logger.warning("Forecast timed out for input: %s", input_str)
        return "Forecast request timed out."
    except Exception as exc:
        logger.error("Forecast failed: %s", exc)
        return "Unable to fetch forecast at this time."


def _get_warehouse_summary(warehouse_id: str) -> str:
    """Fetch overall summary for a warehouse."""
    try:
        wid = warehouse_id.strip() or "1"
        wh_name = WAREHOUSE_NAMES.get(wid, f"Warehouse {wid}")

        response = requests.get(
            f"{_get_base_url()}/api/predict/summary",
            params={"warehouse_id": wid},
            timeout=15,
        )

        if response.status_code != 200:
            return f"Summary service unavailable for {wh_name}."

        data = response.json().get("data", {})
        total = data.get("total_products", 0)
        restock_needed = data.get("products_needing_restock", 0)
        anomalies = data.get("active_anomalies", 0)
        mape = data.get("avg_mape", 0)

        # Health assessment
        restock_pct = round((restock_needed / total * 100) if total > 0 else 0, 1)
        health = "🟢 Healthy" if restock_pct < 10 else ("🟡 Needs Attention" if restock_pct < 25 else "🔴 Critical")

        return (
            f"Warehouse Summary — {wh_name}:\n"
            f"  • Overall Health: {health}\n"
            f"  • Total Products Tracked: {total}\n"
            f"  • Products Needing Restock: {restock_needed} ({restock_pct}% of total)\n"
            f"  • Active Anomaly Alerts: {anomalies}\n"
            f"  • Forecast Accuracy (avg MAPE): {mape}%\n"
            f"  • {'⚠️ Immediate action required — multiple items critically low.' if restock_pct >= 25 else 'Stock levels are within acceptable range.'}"
        )

    except requests.Timeout:
        logger.warning("Warehouse summary timed out for %s", warehouse_id)
        return "Summary request timed out."
    except Exception as exc:
        logger.error("Warehouse summary failed: %s", exc)
        return "Unable to fetch warehouse summary at this time."


def _search_admin_docs(query: str) -> str:
    """Search the admin knowledge base (SOPs, policies, procedures)."""
    try:
        response = requests.post(
            f"{_get_base_url()}/api/search/query",
            json={"query": query, "search_type": "admin", "top_k": 5},
            timeout=10,
        )

        if response.status_code != 200:
            return "Admin document search service unavailable."

        data = response.json().get("data", {})
        results = data.get("results", [])

        if not results:
            return "No relevant admin documents found for this query."

        lines = ["Admin Knowledge Base Results:\n"]
        for r in results:
            source = r.get("source", "unknown")
            content = r.get("content", "")[:500]  # Increased from 300
            lines.append(f"  [Source: {source}] {content}")
        return "\n\n".join(lines)

    except requests.Timeout:
        logger.warning("Admin doc search timed out for: %s", query[:50])
        return "Admin search request timed out."
    except Exception as exc:
        logger.error("Admin doc search failed: %s", exc)
        return "Unable to search admin documents at this time."


# ---------------------------------------------------------------------------
# Inventory Analyst Agent
# ---------------------------------------------------------------------------

class InventoryAnalystAgent:
    """
    LangChain ReAct agent for warehouse managers and ops teams.

    Uses Azure OpenAI GPT-4o with four tools:
      1. get_restock_alerts  — products needing restock by warehouse
      2. get_forecast        — demand forecast for a specific product
      3. get_warehouse_summary — high-level warehouse health
      4. search_admin_docs   — SOPs and operational docs
    """

    def __init__(self, settings=None) -> None:
        self._settings = settings or get_settings()
        self._agent_executor: Optional[AgentExecutor] = None
        self._initialise()

    def _initialise(self) -> None:
        """Build the LangChain AgentExecutor with tools and LLM."""
        try:
            llm = AzureChatOpenAI(
                azure_endpoint=self._settings.azure_openai.endpoint,
                api_key=self._settings.azure_openai.api_key,
                api_version=self._settings.azure_openai.api_version,
                azure_deployment=self._settings.azure_openai.deployment,
                temperature=0.2,
                max_tokens=2048,  # Increased from 1024
            )

            tools = [
                Tool(
                    name="get_restock_alerts",
                    func=_get_restock_alerts,
                    description=(
                        "Get products that need restocking for a warehouse. "
                        "Returns urgency levels (CRITICAL/HIGH/MEDIUM/LOW), "
                        "current stock, reorder points, and predicted 7-day demand. "
                        "Input: warehouse ID (1=Madhapur, 2=Kondapur, "
                        "3=Gachibowli, 4=Kukatpally, 5=Secunderabad)."
                    ),
                ),
                Tool(
                    name="get_forecast",
                    func=_get_forecast,
                    description=(
                        "Get demand forecast for a specific product at a warehouse. "
                        "Shows day-by-day predicted quantities with confidence ranges "
                        "and restock flags. "
                        "Input: 'product_id,warehouse_id,days' "
                        "(e.g. '1,1,7' for product 1 at Madhapur for 7 days)."
                    ),
                ),
                Tool(
                    name="get_warehouse_summary",
                    func=_get_warehouse_summary,
                    description=(
                        "Get overall health summary for a warehouse including "
                        "product count, restock percentage, anomaly count, and forecast "
                        "accuracy. Use this first to assess overall warehouse health. "
                        "Input: warehouse ID."
                    ),
                ),
                Tool(
                    name="search_admin_docs",
                    func=_search_admin_docs,
                    description=(
                        "Search internal admin knowledge base for SOPs, "
                        "operational procedures, restock policies, supplier guides, "
                        "and best practices. "
                        "Input: natural language query."
                    ),
                ),
            ]

            prompt = PromptTemplate(
                input_variables=["input", "chat_history", "tools",
                                 "tool_names", "agent_scratchpad"],
                template=REACT_TEMPLATE,
            )

            agent = create_react_agent(llm=llm, tools=tools, prompt=prompt)

            self._agent_executor = AgentExecutor(
                agent=agent,
                tools=tools,
                verbose=True,
                handle_parsing_errors=True,
                max_iterations=6,
                return_intermediate_steps=True,
            )

            logger.info("InventoryAnalystAgent initialised successfully.")

        except Exception as exc:
            logger.error("InventoryAnalystAgent init failed: %s", exc)
            self._agent_executor = None

    def respond(
        self,
        session_id: str,
        message: str,
        warehouse_id: Optional[str] = None,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, Any]:
        """
        Generate an inventory analysis response.

        Args:
            session_id:   Active session identifier.
            message:      User's message text.
            warehouse_id: Target warehouse (auto-injected into context).
            history:      Conversation history.

        Returns:
            {response, data, sources, tool_used}
        """
        start = time.perf_counter()

        # Format chat history
        chat_history = ""
        if history:
            for msg in history[:-1]:
                role = "Manager" if msg["role"] == "user" else "Analyst"
                chat_history += f"{role}: {msg['content']}\n"

        # Inject warehouse context if provided
        enriched_message = message
        if warehouse_id:
            wh_name = WAREHOUSE_NAMES.get(warehouse_id, f"Warehouse {warehouse_id}")
            enriched_message = (
                f"[Context: Current warehouse is {wh_name} (ID: {warehouse_id}). "
                f"Use warehouse_id={warehouse_id} in your tool calls.]\n"
                f"{message}"
            )

        # Fallback if agent not initialised
        if self._agent_executor is None:
            logger.warning("Agent not initialised — returning fallback.")
            return {
                "response": (
                    "The inventory analysis system is currently initialising. "
                    "Please try again in a moment."
                ),
                "data": {},
                "sources": [],
                "tool_used": "none",
            }

        try:
            result = self._agent_executor.invoke({
                "input": enriched_message,
                "chat_history": chat_history,
            })

            response_text = result.get("output", "")
            intermediate_steps = result.get("intermediate_steps", [])

            # Extract tool usage, data, and sources
            tool_used = "none"
            collected_data: Dict[str, Any] = {}
            sources: List[str] = []

            for step in intermediate_steps:
                if len(step) >= 2:
                    action = step[0]
                    observation = str(step[1])
                    tool_name = getattr(action, "tool", "none")
                    tool_used = tool_name

                    collected_data[tool_name] = observation

                    if tool_name == "search_admin_docs":
                        source_matches = re.findall(
                            r"\[Source:\s*(.+?)\]", observation
                        )
                        sources.extend(source_matches)

            elapsed = round((time.perf_counter() - start) * 1000, 2)
            logger.info(
                "Inventory agent responded — session=%s tool=%s "
                "warehouse=%s latency=%.2f ms",
                session_id, tool_used, warehouse_id, elapsed,
            )

            return {
                "response": response_text,
                "data": collected_data,
                "sources": list(set(sources)),
                "tool_used": tool_used,
            }

        except Exception as exc:
            logger.error(
                "Inventory agent failed — session=%s error=%s", session_id, exc
            )
            return {
                "response": (
                    "I encountered an issue while analysing the data. "
                    "Please try a more specific query or check back shortly."
                ),
                "data": {},
                "sources": [],
                "tool_used": "error_fallback",
            }
