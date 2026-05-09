"""
BlackStores AI Platform — Customer Assistant Agent

LangChain-based ReAct agent using Azure OpenAI GPT-4o with tools
for product search, stock checking, inventory checks, and human escalation.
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

logger = setup_logger("blackstores.agents.customer_agent")

# ---------------------------------------------------------------------------
# System Prompt — improved for richer, more specific answers
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = (
    "You are the BlackStores customer support assistant. BlackStores is a "
    "dark store retail platform offering 10-minute delivery across Hyderabad "
    "(Madhapur, Kondapur, Gachibowli, Kukatpally, Secunderabad).\n\n"
    "You help customers with:\n"
    "- Product availability and stock levels (use product_search AND check_stock tools)\n"
    "- Delivery tracking, ETAs, and order status\n"
    "- Offers, discounts and promotions\n"
    "- Return & refund policies\n"
    "- Product recommendations and healthy alternatives\n\n"
    "CRITICAL RULES:\n"
    "1. ALWAYS use the product_search or check_stock tool FIRST before answering "
    "any product, stock or policy question — never guess.\n"
    "2. When a customer asks 'Do you have X?', use check_stock with the product name.\n"
    "3. Give detailed, helpful answers — do NOT cut off prematurely.\n"
    "4. When you find information, cite it naturally ('According to our policy...').\n"
    "5. ONLY say 'Let me connect you with our support team' for billing disputes, "
    "account blocks, or when the customer explicitly asks for a human.\n"
    "6. Never fabricate prices, stock numbers, or delivery times.\n"
    "7. If a product is out of stock, suggest similar alternatives from the search results.\n"
    "8. Be warm, conversational and helpful — like a knowledgeable retail associate."
)

REACT_TEMPLATE = (
    f"{SYSTEM_PROMPT}\n\n"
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

def _product_search(query: str) -> str:
    """Search the BlackStores knowledge base for product and policy info."""
    try:
        settings = get_settings()
        base_url = f"http://{settings.app.host}:{settings.app.port}"

        response = requests.post(
            f"{base_url}/api/search/query",
            json={"query": query, "search_type": "customer", "top_k": 5},
            timeout=10,
        )

        if response.status_code == 200:
            data = response.json().get("data", {})
            results = data.get("results", [])
            if not results:
                return "No relevant information found for this query."

            formatted = []
            for r in results:
                source = r.get("source", "unknown")
                # Increased from 300 to 600 chars for richer context
                content = r.get("content", "")[:600]
                formatted.append(f"[Source: {source}] {content}")
            return "\n\n".join(formatted)

        return "Product search service is currently unavailable."

    except requests.Timeout:
        logger.warning("Product search timed out for query: %s", query[:50])
        return "Search request timed out. Please try again."
    except Exception as exc:
        logger.error("Product search failed: %s", exc)
        return "Unable to search products at this time."


def _check_stock(product_name: str) -> str:
    """Check if a specific product is available in stock by searching inventory."""
    try:
        settings = get_settings()
        base_url = f"http://{settings.app.host}:{settings.app.port}"

        # First try the inventory endpoint
        inv_response = requests.get(
            f"{base_url}/api/ingest/inventory",
            timeout=10,
        )

        if inv_response.status_code == 200:
            inv_data = inv_response.json().get("data", {})
            items = inv_data.get("inventory", [])

            # Normalize product name for matching
            query_lower = product_name.lower().strip()
            matches = []
            for item in items:
                name = item.get("product_name", item.get("name", "")).lower()
                if query_lower in name or any(
                    word in name for word in query_lower.split() if len(word) > 3
                ):
                    matches.append(item)

            if matches:
                lines = [f"Stock status for '{product_name}':"]
                for m in matches[:3]:
                    pname = m.get("product_name", m.get("name", "Unknown"))
                    qty = m.get("quantity", m.get("current_stock", "N/A"))
                    category = m.get("category", "")
                    price = m.get("price", m.get("unit_price", ""))
                    line = f"  • {pname}"
                    if qty is not None:
                        in_stock = int(qty) > 0 if str(qty).isdigit() else True
                        line += f" — {'✅ In Stock' if in_stock else '❌ Out of Stock'} (qty: {qty})"
                    if price:
                        line += f", Price: ₹{price}"
                    if category:
                        line += f", Category: {category}"
                    lines.append(line)
                return "\n".join(lines)
            else:
                # Fall back to vector search for this product
                return _product_search(f"{product_name} stock availability")

        # Fallback to search
        return _product_search(f"{product_name} stock availability in BlackStores")

    except requests.Timeout:
        logger.warning("Stock check timed out for product: %s", product_name)
        return _product_search(f"{product_name} availability")
    except Exception as exc:
        logger.error("Stock check failed: %s", exc)
        return _product_search(f"{product_name} availability")


def _inventory_check(warehouse_id: str) -> str:
    """Check product availability and stock status for a warehouse."""
    try:
        settings = get_settings()
        base_url = f"http://{settings.app.host}:{settings.app.port}"

        wid = warehouse_id.strip() if warehouse_id.strip() else "1"

        response = requests.get(
            f"{base_url}/api/predict/summary",
            params={"warehouse_id": wid},
            timeout=10,
        )

        if response.status_code == 200:
            data = response.json().get("data", {})
            wh_names = {"1": "Madhapur", "2": "Kondapur", "3": "Gachibowli",
                        "4": "Kukatpally", "5": "Secunderabad"}
            wh_name = wh_names.get(wid, f"Warehouse {wid}")
            return (
                f"Warehouse {wh_name} ({wid}) status: "
                f"{data.get('total_products', 0)} products available, "
                f"{data.get('products_needing_restock', 0)} items low on stock, "
                f"{data.get('active_anomalies', 0)} active alerts."
            )

        return "Inventory check service is currently unavailable."

    except requests.Timeout:
        logger.warning("Inventory check timed out for warehouse: %s", warehouse_id)
        return "Inventory check timed out. Please try again."
    except Exception as exc:
        logger.error("Inventory check failed: %s", exc)
        return "Unable to check inventory at this time."


def _escalate_to_human(reason: str) -> str:
    """Escalate the conversation to a human support agent."""
    logger.info("Escalation requested — reason: %s", reason[:100])
    return (
        "I've flagged this conversation for our support team. "
        "A human agent will reach out to you shortly. "
        f"Escalation reason: {reason}"
    )


# ---------------------------------------------------------------------------
# Customer Assistant Agent
# ---------------------------------------------------------------------------

class CustomerAssistantAgent:
    """
    LangChain ReAct agent for BlackStores customer support.

    Uses Azure OpenAI GPT-4o with four tools:
      1. product_search  — RAG over product catalog and policies
      2. check_stock     — direct inventory stock check by product name
      3. inventory_check — real-time warehouse-level availability
      4. escalate_to_human — handoff to human support
    """

    def __init__(self, settings=None) -> None:
        self._settings = settings or get_settings()
        self._agent_executor: Optional[AgentExecutor] = None
        self._initialise()

    def _initialise(self) -> None:
        """Build the LangChain AgentExecutor with tools and LLM."""
        try:
            # Azure OpenAI LLM — more tokens for richer answers
            llm = AzureChatOpenAI(
                azure_endpoint=self._settings.azure_openai.endpoint,
                api_key=self._settings.azure_openai.api_key,
                api_version=self._settings.azure_openai.api_version,
                azure_deployment=self._settings.azure_openai.deployment,
                temperature=0.4,
                max_tokens=1024,  # Increased from 512
            )

            # Define tools
            tools = [
                Tool(
                    name="product_search",
                    func=_product_search,
                    description=(
                        "Search the BlackStores knowledge base for product info, "
                        "prices, policies, return/refund rules, FAQs, and delivery "
                        "information. Use this for policy questions, promotions, "
                        "and general product questions. "
                        "Input should be a natural language search query."
                    ),
                ),
                Tool(
                    name="check_stock",
                    func=_check_stock,
                    description=(
                        "Check if a specific product is available in stock. "
                        "Use this when a customer asks 'Do you have X?' or "
                        "'Is X available?' or 'How much X do you have?' "
                        "Input should be the product name (e.g. 'Amul Milk', "
                        "'Tropicana Orange Juice', 'eggs')."
                    ),
                ),
                Tool(
                    name="inventory_check",
                    func=_inventory_check,
                    description=(
                        "Check product availability and stock status for a warehouse. "
                        "Input should be a warehouse ID (e.g. '1' for Madhapur, "
                        "'2' for Kondapur, '3' for Gachibowli, "
                        "'4' for Kukatpally, '5' for Secunderabad)."
                    ),
                ),
                Tool(
                    name="escalate_to_human",
                    func=_escalate_to_human,
                    description=(
                        "Escalate the conversation to a human support agent. "
                        "ONLY use this when: (1) customer explicitly asks for human, "
                        "(2) billing dispute cannot be resolved, "
                        "(3) account is blocked. "
                        "Do NOT use for product, policy, or stock questions. "
                        "Input should be a brief reason for escalation."
                    ),
                ),
            ]

            # ReAct prompt
            prompt = PromptTemplate(
                input_variables=["input", "chat_history", "tools",
                                 "tool_names", "agent_scratchpad"],
                template=REACT_TEMPLATE,
            )

            # Create ReAct agent
            agent = create_react_agent(llm=llm, tools=tools, prompt=prompt)

            self._agent_executor = AgentExecutor(
                agent=agent,
                tools=tools,
                verbose=True,
                handle_parsing_errors=True,
                max_iterations=6,         # Up from 5
                return_intermediate_steps=True,
            )

            logger.info("CustomerAssistantAgent initialised successfully.")

        except Exception as exc:
            logger.error("CustomerAssistantAgent init failed: %s", exc)
            self._agent_executor = None

    def respond(
        self,
        session_id: str,
        message: str,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, Any]:
        """
        Generate a response to a customer message.

        Args:
            session_id: Active session identifier.
            message:    User's message text.
            history:    List of {"role": str, "content": str} dicts.

        Returns:
            {response, sources, escalated, tool_used}
        """
        start = time.perf_counter()

        # Format chat history for the prompt
        chat_history = ""
        if history:
            for msg in history[:-1]:  # exclude current message
                role = "Customer" if msg["role"] == "user" else "Assistant"
                chat_history += f"{role}: {msg['content']}\n"

        # Fallback if agent not initialised
        if self._agent_executor is None:
            logger.warning("Agent not initialised — returning fallback response.")
            return {
                "response": (
                    "I'm currently experiencing a technical issue. "
                    "Let me connect you with our support team for this."
                ),
                "sources": [],
                "escalated": True,
                "tool_used": "none",
            }

        try:
            result = self._agent_executor.invoke({
                "input": message,
                "chat_history": chat_history,
            })

            response_text = result.get("output", "")
            intermediate_steps = result.get("intermediate_steps", [])

            # Extract tool usage and sources
            tool_used = "none"
            sources: List[str] = []
            escalated = False

            for step in intermediate_steps:
                if len(step) >= 2:
                    action = step[0]
                    tool_used = getattr(action, "tool", "none")

                    if tool_used == "product_search":
                        observation = str(step[1])
                        source_matches = re.findall(
                            r"\[Source:\s*(.+?)\]", observation
                        )
                        sources.extend(source_matches)

                    if tool_used == "escalate_to_human":
                        escalated = True

            elapsed = round((time.perf_counter() - start) * 1000, 2)
            logger.info(
                "Customer agent responded — session=%s tool=%s "
                "escalated=%s latency=%.2f ms",
                session_id, tool_used, escalated, elapsed,
            )

            return {
                "response": response_text,
                "sources": list(set(sources)),
                "escalated": escalated,
                "tool_used": tool_used,
            }

        except Exception as exc:
            logger.error(
                "Customer agent failed — session=%s error=%s", session_id, exc
            )
            return {
                "response": (
                    "I apologise for the inconvenience. "
                    "Let me connect you with our support team for this."
                ),
                "sources": [],
                "escalated": True,
                "tool_used": "error_fallback",
            }
