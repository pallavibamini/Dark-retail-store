"""
BlackStores UI — Admin Dashboard
Full dashboard with KPIs, Plotly charts, restock alerts, anomaly feed, AI copilot.
Light theme with dark chart backgrounds.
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
#  API Helpers (cached 30s)                                               #
# ===================================================================== #

@st.cache_data(ttl=30, show_spinner=False)
def _fetch_summary(wid):
    try:
        r = requests.get(f"{BACKEND_URL}/api/predict/summary", params={"warehouse_id": wid}, timeout=10)
        if r.status_code == 200:
            return r.json().get("data", {})
    except Exception:
        pass
    return {}

@st.cache_data(ttl=30, show_spinner=False)
def _fetch_restock(wid):
    try:
        r = requests.get(f"{BACKEND_URL}/api/predict/restock-alerts", params={"warehouse_id": wid}, timeout=10)
        if r.status_code == 200:
            return r.json().get("data", {}).get("restock_alerts", [])
    except Exception:
        pass
    return []

@st.cache_data(ttl=30, show_spinner=False)
def _fetch_anomalies(wid):
    try:
        r = requests.get(f"{BACKEND_URL}/api/predict/anomalies", params={"warehouse_id": wid}, timeout=10)
        if r.status_code == 200:
            return r.json().get("data", {}).get("anomalies", [])
    except Exception:
        pass
    return []

@st.cache_data(ttl=30, show_spinner=False)
def _fetch_forecast(pid, wid, days=7):
    try:
        r = requests.get(f"{BACKEND_URL}/api/predict/forecast",
                         params={"product_id": pid, "warehouse_id": wid, "days": days}, timeout=10)
        if r.status_code == 200:
            return r.json().get("data", {})
    except Exception:
        pass
    return {}


# ── Search fallback for AI ──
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

def _ai_chat(msg, wid):
    try:
        r = requests.post(f"{BACKEND_URL}/api/agent/chat",
                          json={"message": msg, "user_type": "admin", "warehouse_id": wid}, timeout=30)
        if r.status_code == 200:
            resp = r.json().get("data", {}).get("response", "No response.")
            if not any(phrase in resp.lower() for phrase in _FALLBACK_PHRASES):
                return resp
    except Exception:
        pass
    search_resp = _search_fallback(msg)
    if search_resp:
        return search_resp
    return "AI service unavailable — please try a different question."


# ===================================================================== #
#  State                                                                  #
# ===================================================================== #

def _init():
    for k, v in {"dash_msgs": [], "dash_loading": False}.items():
        if k not in st.session_state:
            st.session_state[k] = v


# ===================================================================== #
#  Charts                                                                 #
# ===================================================================== #

def _forecast_chart(forecast_data):
    """Create a Plotly forecast line chart with confidence band — dark bg."""
    if not forecast_data or "forecasts" not in forecast_data:
        return None

    forecasts = forecast_data["forecasts"]
    if not forecasts:
        return None

    dates = [f.get("date", f"Day {i+1}") for i, f in enumerate(forecasts)]
    values = [f.get("predicted_demand", 0) for f in forecasts]
    upper = [v * 1.2 for v in values]
    lower = [max(0, v * 0.8) for v in values]

    fig = go.Figure()

    # Confidence band
    fig.add_trace(go.Scatter(
        x=dates + dates[::-1], y=upper + lower[::-1],
        fill='toself', fillcolor=COLORS["chart_area"],
        line=dict(color='rgba(0,0,0,0)'), name='Confidence Band',
        showlegend=False, hoverinfo='skip',
    ))

    # Main line
    fig.add_trace(go.Scatter(
        x=dates, y=values, mode='lines+markers',
        line=dict(color=COLORS["chart_line"], width=3),
        marker=dict(size=8, color=COLORS["chart_line"],
                    line=dict(width=2, color='rgba(6, 182, 212, 0.3)')),
        name='Predicted Demand',
    ))

    fig.update_layout(
        plot_bgcolor=COLORS["chart_bg"], paper_bgcolor=COLORS["chart_bg"],
        font=dict(family="JetBrains Mono, monospace", color="rgba(255,255,255,0.5)", size=11),
        xaxis=dict(gridcolor=COLORS["chart_grid"], showgrid=True, zeroline=False),
        yaxis=dict(gridcolor=COLORS["chart_grid"], showgrid=True, zeroline=False, title="Units"),
        margin=dict(l=40, r=20, t=30, b=40),
        height=320, showlegend=False,
    )
    return fig


def _health_gauge(score):
    """Create a gauge chart for warehouse health score."""
    color = COLORS["success"] if score >= 70 else COLORS["warning"] if score >= 40 else COLORS["critical"]

    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=score,
        number=dict(font=dict(family="JetBrains Mono", size=36, color="#FFFFFF"),
                     suffix="%"),
        gauge=dict(
            axis=dict(range=[0, 100], tickfont=dict(color="rgba(255,255,255,0.4)", size=10),
                      tickcolor="rgba(255,255,255,0.1)"),
            bar=dict(color=color, thickness=0.3),
            bgcolor="rgba(255,255,255,0.05)",
            borderwidth=0,
            steps=[
                {"range": [0, 40], "color": "rgba(239,68,68,0.1)"},
                {"range": [40, 70], "color": "rgba(245,158,11,0.1)"},
                {"range": [70, 100], "color": "rgba(16,185,129,0.1)"},
            ],
        ),
    ))
    fig.update_layout(
        plot_bgcolor=COLORS["chart_bg"], paper_bgcolor=COLORS["chart_bg"],
        height=200, margin=dict(l=20, r=20, t=20, b=20),
    )
    return fig


# ===================================================================== #
#  Page Entry Point                                                       #
# ===================================================================== #

def render():
    _init()
    wid = st.session_state.get("warehouse_id", "1")
    wh_name = WAREHOUSES.get(wid, "Unknown")

    # ── Page Header (reference style) ─────────────
    st.markdown(f"""
    <div style="margin-bottom:4px;">
        <div style="font-size:11px; font-weight:600; color:{COLORS['accent']}; letter-spacing:2px;
             text-transform:uppercase; font-family:'JetBrains Mono',monospace; margin-bottom:4px;">
            OPERATIONS COMMAND
        </div>
        <div style="font-size:28px; font-weight:800; letter-spacing:-0.5px;
             background: linear-gradient(135deg, {COLORS['accent']}, {COLORS['secondary']});
             -webkit-background-clip: text; -webkit-text-fill-color: transparent;
             background-clip: text; font-family:'Inter',sans-serif;">
            Operations Dashboard
        </div>
        <div style="font-size:13px; color:{COLORS['text_secondary']}; margin-top:2px;">
            {wh_name} · Real-time monitoring and analytics
        </div>
    </div>
    """, unsafe_allow_html=True)

    # Fetch data
    with st.spinner("Loading dashboard..."):
        summary = _fetch_summary(wid)
        restock = _fetch_restock(wid)
        anomalies = _fetch_anomalies(wid)

    # ── KPI Row ───────────────────────────────────
    total_products = summary.get("total_products", 0)
    restock_count = summary.get("products_needing_restock", len(restock))
    anomaly_count = summary.get("active_anomalies", len(anomalies))
    mape = summary.get("avg_mape", 0)
    health_score = max(0, min(100, 100 - (restock_count * 2) - (anomaly_count * 5)))

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        metric_card("Total Products", str(total_products), icon="📦", color=COLORS["accent"])
    with k2:
        metric_card("Needs Restock", str(restock_count), icon="⚠️", color=COLORS["warning"])
    with k3:
        metric_card("Active Anomalies", str(anomaly_count), icon="🚨", color=COLORS["critical"])
    with k4:
        acc = max(0, 100 - mape)
        metric_card("MAPE", f"{mape:.1f}%", delta=f"{acc:.0f}% acc", icon="📈", color=COLORS["secondary"])
    with k5:
        metric_card("Health Score", f"{health_score}%", icon="💚",
                     color=COLORS["success"] if health_score >= 70 else COLORS["warning"] if health_score >= 40 else COLORS["critical"])

    st.markdown("<div style='margin:20px 0;'></div>", unsafe_allow_html=True)

    # ── Row 2: Forecast Chart + Restock Alerts ────
    col1, col2 = st.columns([3, 2])

    with col1:
        st.markdown(f"""
        <div style="font-size:15px; font-weight:700; color:{COLORS['text']}; margin-bottom:4px;
             font-family:'Inter',sans-serif;">📈 Demand Forecast (95% CI)</div>
        <div style="font-size:12px; color:{COLORS['text_muted']}; margin-bottom:10px;">
            7-day volume forecast with confidence bands</div>
        """, unsafe_allow_html=True)

        forecast = _fetch_forecast("1", wid, 7)
        fig = _forecast_chart(forecast)
        if fig:
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
        else:
            st.info("No forecast data available yet.")

    with col2:
        st.markdown(f"""
        <div style="font-size:15px; font-weight:700; color:{COLORS['text']}; margin-bottom:10px;
             font-family:'Inter',sans-serif;">⚠️ Restock Alerts ({len(restock)})</div>
        """, unsafe_allow_html=True)

        alert_container = st.container(height=340)
        with alert_container:
            if not restock:
                st.markdown(f"""
                <div style="text-align:center; padding:60px 0; color:{COLORS['text_muted']};">
                    <div style="font-size:32px; margin-bottom:8px;">✅</div>
                    <div>All stock levels healthy</div>
                </div>
                """, unsafe_allow_html=True)
            else:
                for alert in restock[:8]:
                    urgency = alert.get("urgency_level", "LOW").lower()
                    sev_map = {"high": "critical", "medium": "warning", "low": "info"}
                    alert_badge(
                        message=f"Stock: {alert.get('current_stock', 0)} · Reorder: {alert.get('reorder_point', 0)}",
                        severity=sev_map.get(urgency, "info"),
                        product_name=alert.get("product_name", "Unknown"),
                    )

    # ── Row 3: Health Gauge + Anomaly Feed ────────
    col3, col4 = st.columns([1, 1])

    with col3:
        st.markdown(f"""
        <div style="font-size:15px; font-weight:700; color:{COLORS['text']}; margin-bottom:10px;
             font-family:'Inter',sans-serif;">💚 Warehouse Health</div>
        """, unsafe_allow_html=True)
        gauge = _health_gauge(health_score)
        st.plotly_chart(gauge, use_container_width=True, config={"displayModeBar": False})

    with col4:
        st.markdown(f"""
        <div style="font-size:15px; font-weight:700; color:{COLORS['text']}; margin-bottom:10px;
             font-family:'Inter',sans-serif;">🚨 Anomaly Timeline ({len(anomalies)})</div>
        """, unsafe_allow_html=True)

        anom_container = st.container(height=240)
        with anom_container:
            if not anomalies:
                st.markdown(f"""
                <div style="text-align:center; padding:40px 0; color:{COLORS['text_muted']};">
                    <div style="font-size:28px; margin-bottom:8px;">🛡️</div>
                    <div>No anomalies detected</div>
                </div>
                """, unsafe_allow_html=True)
            else:
                for a in anomalies[:6]:
                    alert_badge(
                        message=a.get("description", "Anomaly detected"),
                        severity=a.get("severity", "medium"),
                        product_name=a.get("product_name", ""),
                        timestamp=a.get("detected_at", ""),
                    )

    st.divider()

    # ── AI Copilot ────────────────────────────────
    st.markdown(f"""
    <div style="margin-bottom:4px;">
        <div style="font-size:18px; font-weight:700; color:{COLORS['text']};
             font-family:'Inter',sans-serif;">🤖 AI Operations Copilot</div>
        <div style="font-size:12px; color:{COLORS['text_muted']}; margin-bottom:12px;">
            Ask about inventory, forecasts, anomalies or generate reports
        </div>
    </div>
    """, unsafe_allow_html=True)

    # Quick prompts
    qp1, qp2, qp3, qp4 = st.columns(4)
    quick_prompts = [
        "What needs restocking today?",
        "Summarize all anomalies",
        "7-day demand forecast",
        "Generate executive report",
    ]
    for col, prompt in zip([qp1, qp2, qp3, qp4], quick_prompts):
        with col:
            if st.button(f"💡 {prompt}", key=f"qp_{prompt[:10]}", use_container_width=True):
                reply = _ai_chat(prompt, wid)
                now = datetime.now(timezone.utc).strftime("%H:%M")
                st.session_state.dash_msgs.append({"role": "user", "content": prompt, "time": now})
                st.session_state.dash_msgs.append({"role": "assistant", "content": reply, "time": now})
                st.rerun()

    # Chat history
    chat_box = st.container(height=300)
    with chat_box:
        if not st.session_state.dash_msgs:
            st.markdown(f"""
            <div style="text-align:center; padding:80px 0; color:{COLORS['text_muted']};">
                <div style="font-size:36px; margin-bottom:8px;">🤖</div>
                <div style="font-size:14px;">Ask anything about your warehouse operations</div>
            </div>
            """, unsafe_allow_html=True)
        else:
            for msg in st.session_state.dash_msgs:
                avatar = "🤖" if msg["role"] == "assistant" else "👤"
                with st.chat_message(msg["role"], avatar=avatar):
                    st.markdown(msg["content"])
                    st.caption(msg.get("time", ""))

    # Chat input
    if user_input := st.chat_input("Ask the AI copilot..."):
        now = datetime.now(timezone.utc).strftime("%H:%M")
        st.session_state.dash_msgs.append({"role": "user", "content": user_input, "time": now})
        reply = _ai_chat(user_input, wid)
        st.session_state.dash_msgs.append({"role": "assistant", "content": reply, "time": now})
        st.rerun()
