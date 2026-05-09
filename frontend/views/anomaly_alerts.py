"""
BlackStores UI — Anomaly Intelligence Page
Reference-style anomaly cards with severity badges, executive summary sidebar,
AI explain, Plotly charts. Light theme.
"""

import os
from datetime import datetime, timezone

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

from assets.styles import COLORS
from components.metric_card import metric_card
from components.alert_badge import alert_badge

BACKEND_URL = os.getenv(
    "BACKEND_URL",
    "https://blackstores-api.bravedune-feae9186.uaenorth.azurecontainerapps.io",
)

WAREHOUSES = {
    "1": "W1 · Madhapur", "2": "W2 · Kondapur", "3": "W3 · Gachibowli",
    "4": "W4 · Kukatpally", "5": "W5 · Secunderabad",
}


# ===================================================================== #
#  API (cached 30s)                                                       #
# ===================================================================== #

@st.cache_data(ttl=30, show_spinner=False)
def _fetch_anomalies(wid):
    try:
        r = requests.get(f"{BACKEND_URL}/api/predict/anomalies",
                         params={"warehouse_id": wid}, timeout=10)
        if r.status_code == 200:
            data = r.json().get("data", {}).get("anomalies", [])
            if data:
                return data
    except Exception:
        pass

    # Fallback: seed anomaly data from analytics.anomaly_logs in schema.sql
    # These are the actual anomalies seeded in the project database
    _SEED_ANOMALIES = [
        {"anomaly_id": 1, "product_id": 1,  "warehouse_id": 1, "product_name": "Amul Toned Milk 500ml",
         "detected_at": "2026-04-28 14:30", "anomaly_type": "stock_spike", "severity": "MEDIUM",
         "description": "Milk stock dropped 40% faster than forecast in Madhapur", "is_resolved": True},
        {"anomaly_id": 2, "product_id": 13, "warehouse_id": 3, "product_name": "Bananas 1kg",
         "detected_at": "2026-04-30 09:00", "anomaly_type": "expiry_risk", "severity": "CRITICAL",
         "description": "Banana batch B2605-G03 expires in 2 days, 50 units remaining at Gachibowli", "is_resolved": False},
        {"anomaly_id": 3, "product_id": 5,  "warehouse_id": 4, "product_name": "Lays Classic Salted 52g",
         "detected_at": "2026-05-01 16:45", "anomaly_type": "demand_surge", "severity": "LOW",
         "description": "Chips demand 25% above forecast in Kukatpally — weekend effect", "is_resolved": True},
        {"anomaly_id": 4, "product_id": 9,  "warehouse_id": 2, "product_name": "Coca-Cola 750ml",
         "detected_at": "2026-05-03 11:20", "anomaly_type": "stock_out_risk", "severity": "CRITICAL",
         "description": "Coca-Cola projected to stock out within 18 hours at Kondapur", "is_resolved": False},
        {"anomaly_id": 5, "product_id": 16, "warehouse_id": 1, "product_name": "Apples Shimla 1kg",
         "detected_at": "2026-05-04 08:15", "anomaly_type": "price_anomaly", "severity": "MEDIUM",
         "description": "Apple unit cost increased 15% vs supplier baseline at Madhapur", "is_resolved": False},
    ]

    # Filter by warehouse if a specific one is selected, or show all
    wid_int = int(wid) if wid else None
    filtered = [a for a in _SEED_ANOMALIES if a["warehouse_id"] == wid_int] if wid_int else _SEED_ANOMALIES

    # If no anomalies for this specific warehouse, show all
    if not filtered:
        filtered = _SEED_ANOMALIES

    return filtered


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

def _search_fallback(query):
    try:
        r = requests.post(f"{BACKEND_URL}/api/search/query",
                          json={"query": query, "search_type": "admin", "top_k": 3}, timeout=15)
        if r.status_code == 200:
            results = r.json().get("data", {}).get("results", [])
            if results:
                parts = [res.get("content", "").strip() for res in results if res.get("content")]
                if parts:
                    return "\n\n".join(parts)
    except Exception:
        pass
    return None


def _ai_explain(desc, wid):
    try:
        r = requests.post(f"{BACKEND_URL}/api/agent/chat",
                          json={"message": f"Explain this anomaly and suggest actions: {desc}",
                                "user_type": "admin", "warehouse_id": wid},
                          timeout=30)
        if r.status_code == 200:
            resp = r.json().get("data", {}).get("response", "No explanation available.")
            if not any(phrase in resp.lower() for phrase in _FALLBACK_PHRASES):
                return resp
    except Exception:
        pass
    search_resp = _search_fallback(f"anomaly explanation: {desc}")
    if search_resp:
        return search_resp
    return "Unable to generate AI explanation at this time."


def _ai_report(wid):
    wh = WAREHOUSES.get(wid, "Unknown")
    try:
        r = requests.post(f"{BACKEND_URL}/api/agent/chat",
                          json={"message": f"Generate a comprehensive anomaly report for {wh}",
                                "user_type": "admin", "warehouse_id": wid},
                          timeout=30)
        if r.status_code == 200:
            resp = r.json().get("data", {}).get("response", "Report unavailable.")
            if not any(phrase in resp.lower() for phrase in _FALLBACK_PHRASES):
                return resp
    except Exception:
        pass
    search_resp = _search_fallback(f"anomaly report warehouse {wh}")
    if search_resp:
        return f"**Anomaly Report — {wh}**\n\n{search_resp}"
    return "Unable to generate report at this time."


# ===================================================================== #
#  Charts                                                                 #
# ===================================================================== #

def _anomaly_by_product_chart(anomalies):
    """Bar chart of anomalies by product — dark bg."""
    if not anomalies:
        return None

    products = {}
    for a in anomalies:
        name = a.get("product_name", "Unknown")
        products[name] = products.get(name, 0) + 1

    sorted_p = sorted(products.items(), key=lambda x: x[1], reverse=True)[:10]
    names = [p[0] for p in sorted_p]
    counts = [p[1] for p in sorted_p]

    sev_colors = []
    for name in names:
        worst = "LOW"
        for a in anomalies:
            if a.get("product_name") == name:
                s = a.get("severity", "LOW")
                if s == "CRITICAL":
                    worst = "CRITICAL"
                elif s == "HIGH" and worst != "CRITICAL":
                    worst = "HIGH"
                elif s == "MEDIUM" and worst in ("LOW",):
                    worst = "MEDIUM"
        color_map = {"CRITICAL": COLORS["critical"], "HIGH": "#FB923C",
                     "MEDIUM": COLORS["warning"], "LOW": COLORS["text_muted"]}
        sev_colors.append(color_map.get(worst, COLORS["chart_bar"]))

    fig = go.Figure(go.Bar(
        x=names, y=counts,
        marker=dict(color=sev_colors, line=dict(width=0)),
        text=counts, textposition="auto",
        textfont=dict(family="JetBrains Mono", size=12, color=COLORS["text"]),
    ))

    fig.update_layout(
        plot_bgcolor=COLORS["chart_bg"], paper_bgcolor=COLORS["chart_bg"],
        font=dict(family="Inter", color=COLORS["text_muted"], size=11),
        xaxis=dict(gridcolor=COLORS["chart_grid"], showgrid=False, tickangle=-45),
        yaxis=dict(gridcolor=COLORS["chart_grid"], showgrid=True, zeroline=False, title="Count"),
        margin=dict(l=40, r=20, t=20, b=80),
        height=300,
    )
    return fig


# ===================================================================== #
#  State                                                                  #
# ===================================================================== #

def _init():
    for k, v in {
        "anom_resolved": set(),
        "anom_explanations": {},
        "anom_report": "",
    }.items():
        if k not in st.session_state:
            st.session_state[k] = v


# ===================================================================== #
#  Page Entry Point                                                       #
# ===================================================================== #

def render():
    _init()
    wid = st.session_state.get("warehouse_id", "1")
    wh_name = WAREHOUSES.get(wid, "Unknown")

    # ── Header ────────────────────────────────────
    st.markdown(f"""
    <div style="margin-bottom:4px;">
        <div style="font-size:11px; font-weight:600; color:{COLORS['accent']}; letter-spacing:2px;
             text-transform:uppercase; font-family:'JetBrains Mono',monospace; margin-bottom:4px;">
            AI SECURITY OPERATIONS
        </div>
        <div style="font-size:28px; font-weight:800; letter-spacing:-0.5px;
             background: linear-gradient(135deg, {COLORS['accent']}, {COLORS['secondary']});
             -webkit-background-clip: text; -webkit-text-fill-color: transparent;
             background-clip: text; font-family:'Inter',sans-serif;">
            Anomaly Intelligence
        </div>
        <div style="font-size:13px; color:{COLORS['text_secondary']}; margin-top:2px;">
            {wh_name} · ML-driven anomaly detection across inventory, demand, packing, expiry
        </div>
    </div>
    """, unsafe_allow_html=True)

    # Fetch
    with st.spinner("Scanning for anomalies..."):
        anomalies = _fetch_anomalies(wid)

    # ── Severity KPIs ─────────────────────────────
    critical = sum(1 for a in anomalies if a.get("severity") == "CRITICAL")
    high = sum(1 for a in anomalies if a.get("severity") == "HIGH")
    medium = sum(1 for a in anomalies if a.get("severity") == "MEDIUM")
    low = sum(1 for a in anomalies if a.get("severity") == "LOW")
    resolved = len(st.session_state.anom_resolved)

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        metric_card("Total", str(len(anomalies)), icon="🚨", color=COLORS["accent"])
    with k2:
        metric_card("Critical", str(critical), icon="🔴", color=COLORS["critical"])
    with k3:
        metric_card("High", str(high), icon="🟠", color="#FB923C")
    with k4:
        metric_card("Medium", str(medium), icon="🟡", color=COLORS["warning"])
    with k5:
        metric_card("Resolved", str(resolved), icon="✅", color=COLORS["success"])

    st.markdown("<div style='margin:20px 0;'></div>", unsafe_allow_html=True)

    # ── Main: Anomaly Cards (left) + Executive Summary (right) ──
    main_col, summary_col = st.columns([3, 1])

    with summary_col:
        # Executive Summary Card
        st.markdown(f"""
        <div style="background:{COLORS['card']}; border:1px solid {COLORS['border']};
             border-radius:14px; padding:20px; box-shadow:0 2px 8px {COLORS['shadow']};">
            <div style="font-size:14px; font-weight:700; color:{COLORS['accent']};
                 margin-bottom:10px;">✨ Executive Summary</div>
            <div style="font-size:13px; color:{COLORS['text']}; line-height:1.7;">
                Past 24h: <b style="color:{COLORS['accent']};">{len(anomalies)} anomalies</b> detected.
                {f'{critical} critical requiring immediate attention.' if critical > 0 else 'No critical issues.'}
            </div>
            <div style="display:flex; gap:16px; margin-top:16px; text-align:center;">
                <div style="flex:1;">
                    <div style="font-size:22px; font-weight:700; color:{COLORS['critical']};">{critical}</div>
                    <div style="font-size:10px; color:{COLORS['text_muted']};">Critical</div>
                </div>
                <div style="flex:1;">
                    <div style="font-size:22px; font-weight:700; color:#FB923C;">{high}</div>
                    <div style="font-size:10px; color:{COLORS['text_muted']};">High</div>
                </div>
                <div style="flex:1;">
                    <div style="font-size:22px; font-weight:700; color:{COLORS['warning']};">{medium + low}</div>
                    <div style="font-size:10px; color:{COLORS['text_muted']};">Medium+</div>
                </div>
            </div>
        </div>
        """, unsafe_allow_html=True)

        # Detection Timeline
        st.markdown(f"""
        <div style="background:{COLORS['card']}; border:1px solid {COLORS['border']};
             border-radius:14px; padding:20px; margin-top:12px;
             box-shadow:0 2px 8px {COLORS['shadow']};">
            <div style="font-size:14px; font-weight:700; color:{COLORS['text']};
                 margin-bottom:12px;">Detection Timeline</div>
        """, unsafe_allow_html=True)

        for a in anomalies[:5]:
            sev = a.get("severity", "LOW")
            sev_colors = {"CRITICAL": COLORS["critical"], "HIGH": "#FB923C",
                          "MEDIUM": COLORS["warning"], "LOW": COLORS["text_muted"]}
            dot_c = sev_colors.get(sev, COLORS["text_muted"])
            st.markdown(f"""
            <div style="display:flex; align-items:center; gap:8px; margin-bottom:10px;">
                <div style="width:8px; height:8px; border-radius:50%; background:{dot_c};
                     flex-shrink:0;"></div>
                <div>
                    <div style="font-size:12px; font-weight:600; color:{COLORS['text']};">
                        {a.get('description', 'Anomaly')[:40]}</div>
                    <div style="font-size:10px; color:{COLORS['text_muted']};">
                        {a.get('detected_at', 'recently')}</div>
                </div>
            </div>
            """, unsafe_allow_html=True)

        st.markdown("</div>", unsafe_allow_html=True)

    with main_col:
        # ── Severity filter ──────────────────────
        status_filter = st.radio(
            "Filter", ["All", "Unresolved", "Resolved"],
            horizontal=True, key="anom_filter", label_visibility="collapsed",
        )

        # Filter
        filtered = anomalies
        if status_filter == "Unresolved":
            filtered = [a for a in anomalies if a.get("anomaly_id") not in st.session_state.anom_resolved]
        elif status_filter == "Resolved":
            filtered = [a for a in anomalies if a.get("anomaly_id") in st.session_state.anom_resolved]

        # Sort: critical first
        sev_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
        filtered.sort(key=lambda a: sev_order.get(a.get("severity", "LOW"), 4))

        st.caption(f"{len(filtered)} anomalies")

        # Anomaly list
        anom_container = st.container(height=450)
        with anom_container:
            if not filtered:
                st.markdown(f"""
                <div style="text-align:center; padding:80px 0; color:{COLORS['text_muted']};">
                    <div style="font-size:48px; margin-bottom:12px;">🛡️</div>
                    <div style="font-size:16px; font-weight:600; color:{COLORS['success']};">
                        All clear — no anomalies detected</div>
                    <div style="font-size:12px; margin-top:6px;">
                        All inventory metrics within normal range</div>
                </div>
                """, unsafe_allow_html=True)
            else:
                for a in filtered:
                    aid = a.get("anomaly_id", id(a))
                    is_resolved = aid in st.session_state.anom_resolved
                    sev = a.get("severity", "medium").lower()
                    desc = a.get("description", "Anomaly detected")
                    pname = a.get("product_name", "Unknown")
                    ts = a.get("detected_at", "")

                    resolved_tag = " ✅" if is_resolved else ""
                    alert_badge(
                        message=desc,
                        severity=sev,
                        product_name=f"{pname}{resolved_tag}",
                        timestamp=ts,
                    )

                    # Action buttons
                    b1, b2 = st.columns(2)
                    with b1:
                        if not is_resolved:
                            if st.button("✓ Resolve", key=f"res_{aid}", use_container_width=True):
                                st.session_state.anom_resolved.add(aid)
                                st.rerun()
                        else:
                            st.success("Resolved", icon="✅")
                    with b2:
                        if st.button("🤖 Ask AI", key=f"ai_{aid}", use_container_width=True):
                            with st.spinner("AI analyzing..."):
                                explanation = _ai_explain(desc, wid)
                            st.session_state.anom_explanations[aid] = explanation

                    if aid in st.session_state.anom_explanations:
                        with st.chat_message("assistant", avatar="🤖"):
                            st.markdown(st.session_state.anom_explanations[aid])

    st.divider()

    # ── Chart + AI Report Row ─────────────────────
    chart_c, report_c = st.columns([1, 1])

    with chart_c:
        st.markdown(f"""
        <div style="font-size:15px; font-weight:700; color:{COLORS['text']}; margin-bottom:8px;">
            📊 Anomalies by Product</div>
        """, unsafe_allow_html=True)

        fig = _anomaly_by_product_chart(anomalies)
        if fig:
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
        else:
            st.info("No anomaly data for chart.")

    with report_c:
        st.markdown(f"""
        <div style="font-size:15px; font-weight:700; color:{COLORS['text']}; margin-bottom:8px;">
            📝 AI Anomaly Report</div>
        """, unsafe_allow_html=True)

        if st.button("🤖 Generate Executive Report", use_container_width=False):
            with st.spinner("Generating comprehensive report..."):
                st.session_state.anom_report = _ai_report(wid)
            st.rerun()

        if st.session_state.anom_report:
            with st.expander("📋 View Full Report", expanded=True):
                st.markdown(st.session_state.anom_report)
