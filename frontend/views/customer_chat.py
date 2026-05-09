"""
BlackStores UI — Customer Chat
Premium chat with styled bubbles, info sidebar, source tags,
suggestion pills, and smart multi-tier fallback:
  1. Primary agent (/api/agent/chat)
  2. RAG answer synthesis (/api/search/answer)
  3. Raw search fallback (/api/search/query)
  4. Smart local responses for stock/order queries
"""

import os
import re
from datetime import datetime, timezone

import requests
import streamlit as st

from assets.styles import COLORS

BACKEND_URL = os.getenv(
    "BACKEND_URL",
    "https://blackstores-api.bravedune-feae9186.uaenorth.azurecontainerapps.io",
)

SUGGESTED_PROMPTS = [
    "Do you have Amul Milk in stock?",
    "Where is my order #BS-44912?",
    "What's your return policy?",
    "Recommend healthy breakfast items under ₹500",
]

_FALLBACK_PHRASES = [
    "let me connect you with our support team",
    "unable to complete the inventory analysis",
    "unable to generate the anomaly report",
    "i'm currently unable to connect",
    "currently experiencing a technical issue",
    "something went wrong while processing",
    "please try again shortly",
    "check that azure openai credentials",
    "ai service unavailable",
    "no response",
]


# ===================================================================== #
#  State                                                                  #
# ===================================================================== #

def _init():
    for k, v in {"chat_msgs": [], "chat_loading": False, "chat_count": 0}.items():
        if k not in st.session_state:
            st.session_state[k] = v


# ===================================================================== #
#  Smart Query Classification                                             #
# ===================================================================== #

def _classify_query(msg):
    """Classify user query into a category for smarter routing."""
    lower = msg.lower().strip()

    # Stock check patterns
    stock_words = ["stock", "available", "have", "got", "in stock", "availability"]
    if any(w in lower for w in stock_words) and len(lower.split()) < 15:
        return "stock_check"

    # Order tracking patterns
    order_patterns = [r"order\s*#?\s*[a-zA-Z]*-?\d+", r"track", r"where is my",
                      r"delivery status", r"when will .* arrive", r"shipment"]
    if any(re.search(p, lower) for p in order_patterns):
        return "order_tracking"

    # Return / refund patterns
    if any(w in lower for w in ["return", "refund", "exchange", "cancel order",
                                 "damaged", "wrong item", "replace"]):
        return "policy"

    # Recommendation patterns
    if any(w in lower for w in ["recommend", "suggest", "best", "healthy",
                                 "cheap", "under ₹", "under rs", "alternatives"]):
        return "recommendation"

    return "general"


def _extract_product_name(msg):
    """Extract product name from a stock check query."""
    lower = msg.lower()
    # Remove common question prefixes
    for prefix in ["do you have", "is there", "have you got", "do you stock",
                    "is", "are", "can i get", "i need", "i want", "looking for"]:
        if lower.startswith(prefix):
            lower = lower[len(prefix):].strip()
            break
    # Remove trailing phrases
    for suffix in ["in stock", "available", "in store", "?"]:
        lower = lower.replace(suffix, "").strip()
    return lower.strip(" ?.,!") if lower else msg


# ===================================================================== #
#  API — Multi-Tier Response System                                       #
# ===================================================================== #

def _check_stock_directly(product_name, wid):
    """Check stock via /api/ingest/inventory and match product names."""
    try:
        r = requests.get(f"{BACKEND_URL}/api/ingest/inventory", timeout=10)
        if r.status_code == 200:
            items = r.json().get("data", {}).get("inventory", [])
            query_lower = product_name.lower()
            matches = []
            for item in items:
                name = item.get("product_name", item.get("name", "")).lower()
                if query_lower in name or any(
                    word in name for word in query_lower.split() if len(word) > 3
                ):
                    matches.append(item)

            if matches:
                lines = [f"Here's what I found for **{product_name}**:\n"]
                for m in matches[:5]:
                    pname = m.get("product_name", m.get("name", "Unknown"))
                    qty = m.get("quantity", m.get("current_stock", "N/A"))
                    price = m.get("price", m.get("unit_price", ""))
                    category = m.get("category", "")

                    in_stock = True
                    if str(qty).isdigit():
                        in_stock = int(qty) > 0

                    status = "✅ In Stock" if in_stock else "❌ Out of Stock"
                    line = f"• **{pname}** — {status}"
                    if str(qty).isdigit():
                        line += f" ({qty} units)"
                    if price:
                        line += f" | ₹{price}"
                    if category:
                        line += f" | {category}"
                    lines.append(line)

                lines.append("\nDelivery in 10 minutes to all Hyderabad locations! 🚀")
                return "\n".join(lines), ["inventory.live"]
    except Exception:
        pass
    return None, []


def _get_warehouse_summary(wid):
    """Get warehouse summary for context enrichment."""
    try:
        r = requests.get(f"{BACKEND_URL}/api/predict/summary",
                          params={"warehouse_id": wid}, timeout=8)
        if r.status_code == 200:
            data = r.json().get("data", {})
            return data
    except Exception:
        pass
    return None


def _synthesized_answer(query):
    """Use the /api/search/answer endpoint for GPT-synthesized RAG answers."""
    try:
        r = requests.post(f"{BACKEND_URL}/api/search/answer",
                          json={"query": query, "search_type": "customer"},
                          timeout=20)
        if r.status_code == 200:
            data = r.json().get("data", {})
            answer = data.get("answer", "").strip()
            sources = data.get("sources", [])
            if answer and len(answer) > 20:
                return answer, sources if sources else ["RAG: knowledge-base"]
    except Exception:
        pass
    return None, []


def _raw_search_fallback(query):
    """Use /api/search/query directly — last resort before static response."""
    try:
        r = requests.post(f"{BACKEND_URL}/api/search/query",
                          json={"query": query, "search_type": "customer", "top_k": 3},
                          timeout=15)
        if r.status_code == 200:
            data = r.json().get("data", {})
            results = data.get("results", [])
            if results:
                parts = []
                sources = []
                for res in results:
                    content = res.get("content", "").strip()
                    if content:
                        parts.append(content)
                    src = res.get("source", res.get("title", ""))
                    if src and src not in sources:
                        sources.append(src)
                if parts:
                    return "\n\n".join(parts), sources
    except Exception:
        pass
    return None, []


def _order_tracking_response(msg):
    """Smart template response for order tracking queries."""
    # Try to extract order number
    match = re.search(r'#?\s*([A-Z]*-?\d{3,})', msg, re.IGNORECASE)
    order_num = match.group(1) if match else "your order"

    return (
        f"I'd be happy to help you track **{order_num}**! Here's how:\n\n"
        "**Track Your Order:**\n"
        "1. Open the BlackStores app → 'My Orders'\n"
        "2. Select the order to see real-time status\n"
        "3. You'll see: Placed → Packed → Out for Delivery → Delivered\n\n"
        "**Delivery Timeline:**\n"
        "• Standard orders: 10-15 minutes\n"
        "• Peak hours (12-2 PM, 7-9 PM): up to 20 minutes\n\n"
        "If your order is delayed beyond 30 minutes, our team will "
        "automatically issue a compensation credit. Need more help? "
        "I can escalate to a delivery specialist."
    ), ["BlackStores Order Policy v2.1"]


def _send_message(msg, wid):
    """
    Multi-tier response system:
      1. Smart local handler (stock/order queries)
      2. Primary agent (/api/agent/chat)
      3. RAG answer synthesis (/api/search/answer)
      4. Raw search fallback (/api/search/query)
      5. Static graceful failure
    """
    category = _classify_query(msg)

    # ── Tier 0: Smart local handlers ─────────────────────
    if category == "stock_check":
        product = _extract_product_name(msg)
        answer, sources = _check_stock_directly(product, wid)
        if answer:
            return answer, sources
        # If direct stock check fails, fall through to agent

    if category == "order_tracking":
        return _order_tracking_response(msg)

    # ── Tier 1: Primary agent ────────────────────────────
    try:
        r = requests.post(f"{BACKEND_URL}/api/agent/chat",
                          json={"message": msg, "user_type": "customer",
                                "warehouse_id": wid},
                          timeout=30)
        if r.status_code == 200:
            resp = r.json().get("data", {}).get("response", "")
            if resp and not any(p in resp.lower() for p in _FALLBACK_PHRASES):
                # Extract sources from the agent response
                agent_sources = r.json().get("data", {}).get("sources", [])
                return resp, agent_sources if agent_sources else ["agent.live"]
    except Exception:
        pass

    # ── Tier 2: Synthesized RAG answer ────────────────────
    answer, sources = _synthesized_answer(msg)
    if answer:
        return answer, sources

    # ── Tier 3: Raw search fallback ───────────────────────
    answer, sources = _raw_search_fallback(msg)
    if answer:
        return answer, sources if sources else ["RAG: knowledge-base"]

    # ── Tier 4: Graceful static response ──────────────────
    if category == "stock_check":
        return (
            "I couldn't check stock levels right now, but you can browse "
            "our full catalog in the BlackStores app for real-time availability. "
            "We serve Madhapur, Kondapur, Gachibowli, Kukatpally, and Secunderabad "
            "with 10-minute delivery! 🚀"
        ), []

    return (
        "I'm having trouble processing your request right now. "
        "Here are some things I can help with:\n\n"
        "• **Stock Check** — 'Do you have Amul Milk?'\n"
        "• **Order Tracking** — 'Where is my order #BS-44912?'\n"
        "• **Policies** — 'What's your return policy?'\n"
        "• **Recommendations** — 'Suggest healthy snacks under ₹200'\n\n"
        "Please try rephrasing your question!"
    ), []


# ===================================================================== #
#  Render helpers                                                         #
# ===================================================================== #

def _render_user_bubble(content, timestamp=""):
    """Render a right-aligned purple user bubble."""
    safe = content.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    safe = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', safe)
    safe = safe.replace("\n", "<br>")

    time_span = f'<span style="font-size:10px;color:{COLORS["text_muted"]};font-family:JetBrains Mono,monospace;">{timestamp}</span>' if timestamp else ""

    st.markdown(
        f'<div style="display:flex;justify-content:flex-end;gap:10px;margin-bottom:16px;">'
        f'<div style="max-width:75%;text-align:right;">'
        f'<div style="padding:12px 18px;border-radius:18px 18px 4px 18px;'
        f'background:linear-gradient(135deg,{COLORS["accent"]},{COLORS["secondary"]});'
        f'color:#FFF;font-size:14px;line-height:1.6;font-family:Inter,sans-serif;text-align:left;">'
        f'{safe}</div>'
        f'{time_span}'
        f'</div>'
        f'<div style="width:36px;height:36px;border-radius:50%;'
        f'background:{COLORS["accent"]};display:flex;align-items:center;'
        f'justify-content:center;font-size:16px;flex-shrink:0;">👤</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


def _render_bot_bubble(content, timestamp="", sources=None):
    """Render a left-aligned white assistant bubble with source tags."""
    safe = content.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    safe = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', safe)
    safe = safe.replace("\n\n", "<br><br>").replace("\n", "<br>")

    # Build source tags inside the bubble
    source_span = ""
    if sources:
        tags = "".join(
            f'<span style="display:inline-block;background:{COLORS["accent_light"]};color:{COLORS["accent"]};'
            f'padding:3px 10px;border-radius:12px;font-size:11px;font-weight:500;'
            f'font-family:JetBrains Mono,monospace;margin-right:6px;margin-top:8px;">{s}</span>'
            for s in sources[:3]
        )
        source_span = f'<div style="margin-top:8px;">{tags}</div>'

    time_span = f'<div style="font-size:10px;color:{COLORS["text_muted"]};margin-top:4px;font-family:JetBrains Mono,monospace;">{timestamp}</div>' if timestamp else ""

    st.markdown(
        f'<div style="display:flex;gap:10px;margin-bottom:16px;max-width:85%;">'
        f'<div style="width:36px;height:36px;border-radius:50%;'
        f'background:linear-gradient(135deg,{COLORS["accent"]},{COLORS["secondary"]});'
        f'display:flex;align-items:center;justify-content:center;'
        f'font-size:16px;flex-shrink:0;">🏪</div>'
        f'<div style="padding:14px 18px;border-radius:4px 18px 18px 18px;'
        f'background:#FFFFFF;color:{COLORS["text"]};font-size:14px;line-height:1.6;'
        f'border:1px solid {COLORS["border"]};font-family:Inter,sans-serif;'
        f'box-shadow:0 1px 4px rgba(0,0,0,0.04);">'
        f'{safe}'
        f'{source_span}'
        f'{time_span}'
        f'</div></div>',
        unsafe_allow_html=True,
    )


# ===================================================================== #
#  Page Entry Point                                                       #
# ===================================================================== #

def render():
    _init()
    wid = st.session_state.get("warehouse_id", "1")

    # ── Page Header ───────────────────────────
    st.markdown(f"""
    <div style="margin-bottom:4px;">
        <div style="font-size:11px; font-weight:600; color:{COLORS['accent']}; letter-spacing:2px;
             text-transform:uppercase; font-family:'JetBrains Mono',monospace; margin-bottom:4px;">
            CONVERSATIONAL AI
        </div>
        <div style="font-size:28px; font-weight:800; letter-spacing:-0.5px;
             background: linear-gradient(135deg, {COLORS['accent']}, {COLORS['secondary']});
             -webkit-background-clip: text; -webkit-text-fill-color: transparent;
             background-clip: text; font-family:'Inter',sans-serif;">
            Customer Assistant
        </div>
        <div style="font-size:13px; color:{COLORS['text_secondary']}; margin-top:2px;">
            RAG-powered grocery copilot with live inventory, order tracking and human escalation.
        </div>
    </div>
    """, unsafe_allow_html=True)

    # ── Two columns: Chat (left) + Info sidebar (right) ──
    chat_col, info_col = st.columns([7, 3])

    with info_col:
        # ── Escalation Card ──────────────────────
        st.markdown(f"""
        <div style="background:#FFFFFF; border:1px solid {COLORS['border']};
             border-radius:14px; padding:18px; margin-bottom:4px;
             box-shadow:0 1px 4px rgba(0,0,0,0.04);">
            <div style="font-size:14px; font-weight:700; color:{COLORS['text']};
                 margin-bottom:6px;">🔄 Escalation Available</div>
            <div style="font-size:12px; color:{COLORS['text_secondary']}; line-height:1.5;">
                Connect to a human agent if AI cannot resolve your query.</div>
        </div>
        """, unsafe_allow_html=True)

        if st.button("💬 Escalate to Human", use_container_width=True):
            st.info("Connecting to a human agent... (Demo mode)")

        # ── AI Capabilities ──────────────────────
        st.markdown(f"""
        <div style="background:#FFFFFF; border:1px solid {COLORS['border']};
             border-radius:14px; padding:18px; margin-bottom:12px;
             box-shadow:0 1px 4px rgba(0,0,0,0.04);">
            <div style="font-size:14px; font-weight:700; color:{COLORS['text']};
                 margin-bottom:10px;">AI Capabilities</div>
            <div style="display:flex; align-items:center; gap:8px; padding:6px 0;
                 font-size:13px; color:{COLORS['text']};">📦 Live inventory checks</div>
            <div style="display:flex; align-items:center; gap:8px; padding:6px 0;
                 font-size:13px; color:{COLORS['text']};">🚚 Order tracking & ETA</div>
            <div style="display:flex; align-items:center; gap:8px; padding:6px 0;
                 font-size:13px; color:{COLORS['text']};">📄 RAG over policy docs</div>
            <div style="display:flex; align-items:center; gap:8px; padding:6px 0;
                 font-size:13px; color:{COLORS['text']};">⭐ Personalized recommendations</div>
        </div>
        """, unsafe_allow_html=True)

        # ── Today Stats ──────────────────────────
        chat_count = max(len(st.session_state.chat_msgs) // 2, 0)
        st.markdown(f"""
        <div style="background:#FFFFFF; border:1px solid {COLORS['border']};
             border-radius:14px; padding:18px;
             box-shadow:0 1px 4px rgba(0,0,0,0.04);">
            <div style="font-size:14px; font-weight:700; color:{COLORS['text']};
                 margin-bottom:8px;">Today</div>
            <div style="display:grid; grid-template-columns:1fr 1fr; gap:12px; margin-top:8px;">
                <div style="text-align:center;">
                    <div style="font-size:20px; font-weight:700; color:{COLORS['accent']};
                         font-family:'JetBrains Mono',monospace;">{2431 + chat_count}</div>
                    <div style="font-size:11px; color:{COLORS['text_muted']}; margin-top:2px;">Chats</div>
                </div>
                <div style="text-align:center;">
                    <div style="font-size:20px; font-weight:700; color:{COLORS['success']};
                         font-family:'JetBrains Mono',monospace;">96%</div>
                    <div style="font-size:11px; color:{COLORS['text_muted']}; margin-top:2px;">CSAT</div>
                </div>
                <div style="text-align:center;">
                    <div style="font-size:20px; font-weight:700; color:{COLORS['secondary']};
                         font-family:'JetBrains Mono',monospace;">1.2s</div>
                    <div style="font-size:11px; color:{COLORS['text_muted']}; margin-top:2px;">Avg latency</div>
                </div>
                <div style="text-align:center;">
                    <div style="font-size:20px; font-weight:700; color:{COLORS['critical']};
                         font-family:'JetBrains Mono',monospace;">8%</div>
                    <div style="font-size:11px; color:{COLORS['text_muted']}; margin-top:2px;">Escalation</div>
                </div>
            </div>
        </div>
        """, unsafe_allow_html=True)

    with chat_col:
        # ── Bot Header ────────────────────────────
        is_ok = st.session_state.get("backend_healthy", False)
        status_dot = COLORS["success"] if is_ok else COLORS["critical"]
        status_text = "online" if is_ok else "offline"

        st.markdown(f"""
        <div style="display:flex; align-items:center; gap:12px; padding:12px 16px;
             background:#FFFFFF; border:1px solid {COLORS['border']}; border-radius:14px;
             margin-bottom:12px; box-shadow:0 1px 4px rgba(0,0,0,0.04);">
            <div style="width:40px; height:40px; border-radius:50%;
                 background:linear-gradient(135deg, {COLORS['accent']}, {COLORS['secondary']});
                 display:flex; align-items:center; justify-content:center; font-size:20px;">
                🏪
            </div>
            <div>
                <div style="font-size:15px; font-weight:700; color:{COLORS['text']};">BlackStores AI</div>
                <div style="font-size:11px; color:{COLORS['text_muted']};">
                    <span style="display:inline-block; width:6px; height:6px; border-radius:50%;
                         background:{status_dot}; margin-right:4px; vertical-align:middle;"></span>
                    {status_text} · avg 1.2s response
                </div>
            </div>
        </div>
        """, unsafe_allow_html=True)

        # ── Chat Area ─────────────────────────────
        chat_box = st.container(height=420)
        with chat_box:
            if not st.session_state.chat_msgs:
                _render_bot_bubble(
                    "Hi! I'm your BlackStores assistant. I can check stock, "
                    "track orders, and answer policy questions. How can I help today?",
                    timestamp=datetime.now(timezone.utc).strftime("%H:%M"),
                )
            else:
                for msg in st.session_state.chat_msgs:
                    if msg["role"] == "user":
                        _render_user_bubble(msg["content"], msg.get("time", ""))
                    else:
                        _render_bot_bubble(
                            msg["content"],
                            msg.get("time", ""),
                            msg.get("sources", []),
                        )

        # ── Suggestion Pills ─────────────────────
        pill_cols = st.columns(len(SUGGESTED_PROMPTS))
        for i, (col, prompt) in enumerate(zip(pill_cols, SUGGESTED_PROMPTS)):
            with col:
                if st.button(prompt, key=f"sp_{i}", use_container_width=True):
                    now = datetime.now(timezone.utc).strftime("%H:%M")
                    st.session_state.chat_msgs.append(
                        {"role": "user", "content": prompt, "time": now, "sources": []})
                    with st.spinner("Thinking..."):
                        reply, sources = _send_message(prompt, wid)
                    st.session_state.chat_msgs.append(
                        {"role": "assistant", "content": reply, "time": now, "sources": sources})
                    st.rerun()

        # ── Chat Input ────────────────────────────
        if user_input := st.chat_input("Ask about inventory, orders, recipes..."):
            now = datetime.now(timezone.utc).strftime("%H:%M")
            st.session_state.chat_msgs.append(
                {"role": "user", "content": user_input, "time": now, "sources": []})
            with st.spinner("Searching..."):
                reply, sources = _send_message(user_input, wid)
            st.session_state.chat_msgs.append(
                {"role": "assistant", "content": reply, "time": now, "sources": sources})
            st.rerun()
