"""
BlackStores UI — AI Agents Page
Overview of all AI agents with status, activity, and performance metrics.
"""

import streamlit as st
from assets.styles import COLORS


def render():
    # ── Header ────────────────────────────────────
    st.markdown(f"""
    <div style="margin-bottom:16px;">
        <div style="font-size:11px; font-weight:600; color:{COLORS['accent']}; letter-spacing:2px;
             text-transform:uppercase; font-family:'JetBrains Mono',monospace; margin-bottom:4px;">
            AGENT FRAMEWORK
        </div>
        <div style="font-size:30px; font-weight:800; letter-spacing:-0.5px;
             background: linear-gradient(135deg, {COLORS['accent']}, {COLORS['secondary']});
             -webkit-background-clip: text; -webkit-text-fill-color: transparent;
             background-clip: text; font-family:'Inter',sans-serif;">
            AI Agents
        </div>
        <div style="font-size:13px; color:{COLORS['text_secondary']}; margin-top:2px;">
            LangChain ReAct agents powered by GPT-4o with specialized tools for each domain.
        </div>
    </div>
    """, unsafe_allow_html=True)

    # ── Agent Cards ───────────────────────────────
    agents = [
        {
            "name": "Customer Agent",
            "icon": "💬",
            "status": "Active",
            "desc": "RAG-powered customer service with stock checks, order tracking, and policy Q&A.",
            "tools": ["check_stock", "search_knowledge", "track_order"],
            "queries": 1204, "accuracy": "96%", "avg_time": "1.2s",
        },
        {
            "name": "Inventory Analyst",
            "icon": "📦",
            "status": "Active",
            "desc": "Warehouse monitoring, restock alerts, demand forecasting and health scoring.",
            "tools": ["get_restock_alerts", "get_forecast", "get_summary"],
            "queries": 342, "accuracy": "92%", "avg_time": "2.8s",
        },
        {
            "name": "Anomaly Detector",
            "icon": "⚠️",
            "status": "Active",
            "desc": "Isolation Forest ML model for detecting demand spikes, stockouts, and SLA breaches.",
            "tools": ["detect_anomalies", "explain_anomaly", "generate_report"],
            "queries": 89, "accuracy": "94%", "avg_time": "1.5s",
        },
        {
            "name": "Orchestrator",
            "icon": "🤖",
            "status": "Active",
            "desc": "Intent classification and query routing across all specialized agents.",
            "tools": ["classify_intent", "route_query", "escalate"],
            "queries": 1635, "accuracy": "98%", "avg_time": "0.3s",
        },
    ]

    for i in range(0, len(agents), 2):
        cols = st.columns(2)
        for j, col in enumerate(cols):
            if i + j < len(agents):
                agent = agents[i + j]
                with col:
                    tools_html = "".join(
                        f'<span style="background:{COLORS["accent_light"]}; color:{COLORS["accent"]};'
                        f'padding:3px 10px; border-radius:12px; font-size:10px; font-weight:500;'
                        f'font-family:JetBrains Mono,monospace; margin-right:4px;">{t}</span>'
                        for t in agent["tools"]
                    )

                    st.markdown(f"""
                    <div style="background:{COLORS['card']}; border:1px solid {COLORS['border']};
                         border-radius:14px; padding:22px; box-shadow:0 1px 4px {COLORS['shadow']};
                         margin-bottom:16px;">
                        <div style="display:flex; align-items:center; justify-content:space-between;
                             margin-bottom:12px;">
                            <div style="display:flex; align-items:center; gap:10px;">
                                <span style="font-size:24px;">{agent['icon']}</span>
                                <div>
                                    <div style="font-size:16px; font-weight:700; color:{COLORS['text']};">
                                        {agent['name']}</div>
                                    <span style="background:{COLORS['success_bg']}; color:{COLORS['success']};
                                          padding:2px 8px; border-radius:8px; font-size:10px;
                                          font-weight:600;">● {agent['status']}</span>
                                </div>
                            </div>
                        </div>
                        <div style="font-size:13px; color:{COLORS['text_secondary']}; line-height:1.5;
                             margin-bottom:14px;">{agent['desc']}</div>
                        <div style="margin-bottom:14px;">{tools_html}</div>
                        <div style="display:grid; grid-template-columns:1fr 1fr 1fr; gap:8px;
                             padding-top:12px; border-top:1px solid {COLORS['border']};">
                            <div style="text-align:center;">
                                <div style="font-size:18px; font-weight:700; color:{COLORS['accent']};
                                     font-family:JetBrains Mono,monospace;">{agent['queries']}</div>
                                <div style="font-size:10px; color:{COLORS['text_muted']};">Queries</div>
                            </div>
                            <div style="text-align:center;">
                                <div style="font-size:18px; font-weight:700; color:{COLORS['success']};
                                     font-family:JetBrains Mono,monospace;">{agent['accuracy']}</div>
                                <div style="font-size:10px; color:{COLORS['text_muted']};">Accuracy</div>
                            </div>
                            <div style="text-align:center;">
                                <div style="font-size:18px; font-weight:700; color:{COLORS['text']};
                                     font-family:JetBrains Mono,monospace;">{agent['avg_time']}</div>
                                <div style="font-size:10px; color:{COLORS['text_muted']};">Avg Time</div>
                            </div>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)
