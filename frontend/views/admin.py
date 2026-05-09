"""
BlackStores UI — Admin Console
Real API data: restock alerts, AI assistant, inventory status,
warehouse performance — matching project database.
"""

import os
from datetime import datetime, timezone

import plotly.graph_objects as go
import requests
import streamlit as st

from assets.styles import COLORS

BACKEND_URL = os.getenv(
    "BACKEND_URL",
    "https://blackstores-api.bravedune-feae9186.uaenorth.azurecontainerapps.io",
)

WAREHOUSES = {
    "1": "Madhapur",  "2": "Kondapur",  "3": "Gachibowli",
    "4": "Kukatpally", "5": "Secunderabad",
}

WH_CODES = {
    "1": "WH-MAD-01", "2": "WH-KON-02", "3": "WH-GAC-03",
    "4": "WH-KUK-04", "5": "WH-SEC-05",
}


# ===================================================================== #
#  API Helpers                                                            #
# ===================================================================== #

@st.cache_data(ttl=30, show_spinner=False)
def _fetch_summary(wid):
    try:
        r = requests.get(f"{BACKEND_URL}/api/predict/summary",
                         params={"warehouse_id": wid}, timeout=10)
        if r.status_code == 200:
            return r.json().get("data", {})
    except Exception:
        pass
    return {}

@st.cache_data(ttl=30, show_spinner=False)
def _fetch_restock(wid):
    try:
        r = requests.get(f"{BACKEND_URL}/api/predict/restock-alerts",
                         params={"warehouse_id": wid}, timeout=10)
        if r.status_code == 200:
            d = r.json().get("data", {})
            return d.get("alerts", d.get("restock_alerts", []))
    except Exception:
        pass
    return []

@st.cache_data(ttl=60, show_spinner=False)
def _fetch_all_summaries():
    results = {}
    for wid in WAREHOUSES:
        results[wid] = _fetch_summary(wid)
    return results


# ===================================================================== #
#  Health score helper                                                    #
# ===================================================================== #

def _health(s):
    rc = s.get("products_needing_restock", 0)
    ac = s.get("active_anomalies", 0)
    total = s.get("total_products", 20)
    return max(0, min(100, int(100 - (rc / max(1, total) * 50) - (ac * 10))))


# ===================================================================== #
#  Charts                                                                 #
# ===================================================================== #

def _sales_chart(all_summaries):
    """Bar chart of per-warehouse product counts vs restock counts."""
    names = [WAREHOUSES.get(w, w) for w in all_summaries]
    restock_counts = [s.get("products_needing_restock", 0) for s in all_summaries.values()]
    total_products = [s.get("total_products", 0) for s in all_summaries.values()]

    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=names, y=total_products,
        name='Total Products',
        marker=dict(color=COLORS["chart_bar"]),
    ))
    fig.add_trace(go.Bar(
        x=names, y=restock_counts,
        name='Needs Restock',
        marker=dict(color=COLORS["warning"]),
    ))
    fig.update_layout(
        barmode='group',
        plot_bgcolor=COLORS["chart_bg"],
        paper_bgcolor=COLORS["chart_bg"],
        font=dict(family="Inter", color=COLORS["text_muted"], size=11),
        xaxis=dict(gridcolor=COLORS["chart_grid"], showgrid=False),
        yaxis=dict(gridcolor=COLORS["chart_grid"], showgrid=True, zeroline=False),
        margin=dict(l=40, r=20, t=10, b=40),
        height=280,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, font=dict(size=11)),
    )
    return fig


# ===================================================================== #
#  Render Helpers                                                         #
# ===================================================================== #

def _kpi_card(label, value, icon, color=None):
    icon_color = color or COLORS["accent"]
    st.markdown(f"""
    <div style="background:{COLORS['card']}; border:1px solid {COLORS['border']};
         border-radius:14px; padding:18px; box-shadow:0 1px 4px {COLORS['shadow']};">
        <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:8px;">
            <div style="font-size:11px; font-weight:600; color:{COLORS['text_secondary']};
                 letter-spacing:1px; text-transform:uppercase; font-family:JetBrains Mono,monospace;">
                {label}
            </div>
            <div style="font-size:18px; color:{icon_color};">{icon}</div>
        </div>
        <div style="font-size:28px; font-weight:800; color:{COLORS['text']};
             font-family:JetBrains Mono,monospace; letter-spacing:-1px;">
            {value}
        </div>
    </div>
    """, unsafe_allow_html=True)


def _insight_card(category, color, bg_color, text):
    st.markdown(f"""
    <div style="background:{bg_color}; border-left:3px solid {color};
         border-radius:8px; padding:14px; margin-bottom:10px;">
        <div style="font-size:11px; font-weight:700; color:{color};
             letter-spacing:1px; margin-bottom:4px;">{category}</div>
        <div style="font-size:12px; color:{COLORS['text']}; line-height:1.5;">{text}</div>
    </div>
    """, unsafe_allow_html=True)


def _warehouse_perf_card(name, code, health_score, restock_ct, total, mape):
    hc = COLORS["success"] if health_score >= 90 else COLORS["accent"] if health_score >= 75 else COLORS["warning"] if health_score >= 50 else COLORS["critical"]
    accuracy = max(0, 100 - mape)
    st.markdown(f"""
    <div style="background:{COLORS['card']}; border:1px solid {COLORS['border']};
         border-radius:14px; padding:18px; box-shadow:0 1px 4px {COLORS['shadow']};">
        <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:12px;">
            <div style="font-size:15px; font-weight:700; color:{COLORS['text']};">{name}</div>
            <span style="font-size:11px; color:{COLORS['text_muted']};
                  font-family:JetBrains Mono,monospace;">{code}</span>
        </div>
        <div style="display:grid; grid-template-columns:1fr 1fr 1fr; gap:8px;">
            <div>
                <div style="font-size:10px; color:{COLORS['text_muted']}; text-transform:uppercase;">Health</div>
                <div style="font-size:18px; font-weight:700; color:{hc};
                     font-family:JetBrains Mono,monospace;">{health_score}%</div>
            </div>
            <div>
                <div style="font-size:10px; color:{COLORS['text_muted']}; text-transform:uppercase;">Products</div>
                <div style="font-size:18px; font-weight:700; color:{COLORS['text']};
                     font-family:JetBrains Mono,monospace;">{total}</div>
            </div>
            <div>
                <div style="font-size:10px; color:{COLORS['text_muted']}; text-transform:uppercase;">Accuracy</div>
                <div style="font-size:18px; font-weight:700; color:{COLORS['text']};
                     font-family:JetBrains Mono,monospace;">{accuracy:.0f}%</div>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)


# ===================================================================== #
#  Page Entry Point                                                       #
# ===================================================================== #

def render():
    wid = st.session_state.get("warehouse_id", "1")
    wh_name = WAREHOUSES.get(wid, "Unknown")

    # Fetch real data
    all_summaries = _fetch_all_summaries()
    current_summary = all_summaries.get(wid, {})
    restock = _fetch_restock(wid)

    restock_count = current_summary.get("products_needing_restock", len(restock))
    anomaly_count = current_summary.get("active_anomalies", 0)
    mape = current_summary.get("avg_mape", 0)

    # ── Header ────────────────────────────────────
    st.markdown(f"""
    <div style="display:flex; align-items:flex-start; justify-content:space-between; margin-bottom:16px;">
        <div>
            <div style="font-size:11px; font-weight:600; color:{COLORS['accent']}; letter-spacing:2px;
                 text-transform:uppercase; font-family:'JetBrains Mono',monospace; margin-bottom:4px;">
                WAREHOUSE OPERATIONS
            </div>
            <div style="font-size:30px; font-weight:800; letter-spacing:-0.5px;
                 background: linear-gradient(135deg, {COLORS['accent']}, {COLORS['secondary']});
                 -webkit-background-clip: text; -webkit-text-fill-color: transparent;
                 background-clip: text; font-family:'Inter',sans-serif;">
                Admin Console
            </div>
            <div style="font-size:13px; color:{COLORS['text_secondary']}; margin-top:2px;">
                {wh_name} · Restock alerts, AI inventory insights and operational health.
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # ── 4 KPI Cards ───────────────────────────────
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        _kpi_card("Restock Needed", str(restock_count), "🎯", COLORS["critical"])
    with k2:
        _kpi_card("Forecast Accuracy", f"{max(0, 100 - mape):.1f}%", "📈", COLORS["success"])
    with k3:
        _kpi_card("Active Anomalies", str(anomaly_count), "⚠️", COLORS["warning"])
    with k4:
        total_products = current_summary.get("total_products", 0)
        _kpi_card("Total Products", str(total_products), "📦", COLORS["accent"])

    st.markdown("<div style='margin:16px 0;'></div>", unsafe_allow_html=True)

    # ── Row 2: Warehouse Chart + AI Assistant ─────
    chart_col, ai_col = st.columns([7, 3])

    with chart_col:
        st.markdown(f"""
        <div style="background:{COLORS['card']}; border:1px solid {COLORS['border']};
             border-radius:14px; padding:18px; box-shadow:0 1px 4px {COLORS['shadow']};">
            <div style="font-size:16px; font-weight:700; color:{COLORS['text']};
                 font-family:'Inter',sans-serif;">
                Inventory Status — All Warehouses
            </div>
            <div style="font-size:12px; color:{COLORS['text_muted']}; margin-top:2px;">
                Products vs restock needs across 5 dark stores
            </div>
        </div>
        """, unsafe_allow_html=True)

        fig = _sales_chart(all_summaries)
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

    with ai_col:
        # Build insights from real data
        worst_wh_id = max(all_summaries, key=lambda w: all_summaries[w].get("products_needing_restock", 0))
        worst_wh_name = WAREHOUSES.get(worst_wh_id, "Unknown")
        worst_restock = all_summaries[worst_wh_id].get("products_needing_restock", 0)

        best_wh_id = min(all_summaries, key=lambda w: all_summaries[w].get("avg_mape", 100))
        best_acc = max(0, 100 - all_summaries[best_wh_id].get("avg_mape", 0))

        total_restock_all = sum(s.get("products_needing_restock", 0) for s in all_summaries.values())

        st.markdown(f"""
        <div style="background:{COLORS['card']}; border:1px solid {COLORS['border']};
             border-radius:14px; padding:18px; box-shadow:0 1px 4px {COLORS['shadow']};">
            <div style="display:flex; align-items:center; gap:8px; margin-bottom:14px;">
                <span style="font-size:16px;">🤖</span>
                <span style="font-size:15px; font-weight:700; color:{COLORS['text']};
                      font-family:'Inter',sans-serif;">AI Operations Assistant</span>
            </div>
        """, unsafe_allow_html=True)

        top_restock_name = restock[0].get("product_name", "Unknown") if restock else "Multiple items"

        _insight_card("INSIGHT", COLORS["accent"], COLORS["accent_light"],
                      f"{worst_wh_name} has {worst_restock} products below reorder point — highest across all stores. Prioritize restocking.")
        _insight_card("RISK", COLORS["critical"], COLORS["critical_bg"],
                      f"{total_restock_all} products across all warehouses need restocking. {top_restock_name} is most urgent at {wh_name}.")
        _insight_card("OPTIMIZE", COLORS["warning"], COLORS["warning_bg"],
                      f"Best forecast accuracy is {best_acc:.0f}% at {WAREHOUSES.get(best_wh_id, 'Unknown')}. Consider retraining models for warehouses with MAPE > 40%.")

        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("<div style='margin:16px 0;'></div>", unsafe_allow_html=True)

    # ── Restock Alerts Table (native st.dataframe) ─
    st.markdown(f"""
    <div style="background:{COLORS['card']}; border:1px solid {COLORS['border']};
         border-radius:14px; padding:18px 18px 6px; box-shadow:0 1px 4px {COLORS['shadow']}; margin-bottom:4px;">
        <div style="display:flex; align-items:center; justify-content:space-between;">
            <div style="font-size:16px; font-weight:700; color:{COLORS['text']};
                 font-family:'Inter',sans-serif;">⚠️ Restock Alerts — {wh_name}</div>
            <span style="font-size:12px; color:{COLORS['text_muted']};">
                {len(restock)} alert(s)</span>
        </div>
    </div>
    """, unsafe_allow_html=True)

    if restock:
        import pandas as pd
        rows = []
        for alert in restock:
            urgency = alert.get("urgency_level", "MEDIUM").upper()
            urg_icon = "🔴" if urgency == "CRITICAL" else "🟠" if urgency == "HIGH" else "🟡"
            rows.append({
                "Product": alert.get("product_name", "Unknown"),
                "Current Stock": alert.get("current_stock", 0),
                "Reorder Point": alert.get("reorder_point", 0),
                "7d Forecast": alert.get("predicted_demand_7d", 0),
                "Urgency": f"{urg_icon} {urgency}",
            })
        df = pd.DataFrame(rows)
        st.dataframe(df, use_container_width=True, hide_index=True, height=min(400, 45 + len(rows) * 38))
    else:
        st.success("✅ All stock levels healthy — no restock needed")

    # ── Warehouse Performance Cards ───────────────
    st.markdown(f"""
    <div style="font-size:16px; font-weight:700; color:{COLORS['text']};
         font-family:'Inter',sans-serif; margin-bottom:12px;">
        🏭 Warehouse Performance
    </div>
    """, unsafe_allow_html=True)

    # Row 1: first 3 warehouses
    wh_list = list(WAREHOUSES.items())
    cols1 = st.columns(3)
    for col, (wid_k, name) in zip(cols1, wh_list[:3]):
        s = all_summaries.get(wid_k, {})
        with col:
            _warehouse_perf_card(
                name, WH_CODES.get(wid_k, ""),
                _health(s),
                s.get("products_needing_restock", 0),
                s.get("total_products", 0),
                s.get("avg_mape", 0),
            )

    # Row 2: remaining 2 warehouses
    cols2 = st.columns(3)
    for i, (wid_k, name) in enumerate(wh_list[3:]):
        s = all_summaries.get(wid_k, {})
        with cols2[i]:
            _warehouse_perf_card(
                name, WH_CODES.get(wid_k, ""),
                _health(s),
                s.get("products_needing_restock", 0),
                s.get("total_products", 0),
                s.get("avg_mape", 0),
            )
