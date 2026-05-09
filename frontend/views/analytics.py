"""
BlackStores UI — Analytics Page
Performance charts, model metrics, and operational analytics.
"""

import random

import plotly.graph_objects as go
import streamlit as st

from assets.styles import COLORS


def render():
    # ── Header ────────────────────────────────────
    st.markdown(f"""
    <div style="margin-bottom:16px;">
        <div style="font-size:11px; font-weight:600; color:{COLORS['accent']}; letter-spacing:2px;
             text-transform:uppercase; font-family:'JetBrains Mono',monospace; margin-bottom:4px;">
            PERFORMANCE INSIGHTS
        </div>
        <div style="font-size:30px; font-weight:800; letter-spacing:-0.5px;
             background: linear-gradient(135deg, {COLORS['accent']}, {COLORS['secondary']});
             -webkit-background-clip: text; -webkit-text-fill-color: transparent;
             background-clip: text; font-family:'Inter',sans-serif;">
            Analytics
        </div>
        <div style="font-size:13px; color:{COLORS['text_secondary']}; margin-top:2px;">
            Model performance, system metrics, and operational analytics.
        </div>
    </div>
    """, unsafe_allow_html=True)

    # ── KPIs ──────────────────────────────────────
    k1, k2, k3, k4 = st.columns(4)
    metrics = [
        ("Model Accuracy", "92.4%", "📊", COLORS["accent"]),
        ("Anomaly Precision", "94.1%", "🎯", COLORS["success"]),
        ("Avg Response Time", "1.2s", "⚡", COLORS["secondary"]),
        ("Data Points", "2.4M", "📈", COLORS["info"]),
    ]
    for col, (label, val, icon, color) in zip([k1, k2, k3, k4], metrics):
        with col:
            st.markdown(f"""
            <div style="background:{COLORS['card']}; border:1px solid {COLORS['border']};
                 border-radius:14px; padding:18px; box-shadow:0 1px 4px {COLORS['shadow']};">
                <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:8px;">
                    <span style="font-size:11px; font-weight:600; color:{COLORS['text_secondary']};
                         letter-spacing:1px; text-transform:uppercase;
                         font-family:JetBrains Mono,monospace;">{label}</span>
                    <span style="font-size:18px; color:{color};">{icon}</span>
                </div>
                <div style="font-size:28px; font-weight:800; color:{COLORS['text']};
                     font-family:JetBrains Mono,monospace;">{val}</div>
            </div>
            """, unsafe_allow_html=True)

    st.markdown("<div style='margin:16px 0;'></div>", unsafe_allow_html=True)

    # ── Charts Row ────────────────────────────────
    c1, c2 = st.columns(2)

    with c1:
        st.markdown(f"""
        <div style="background:{COLORS['card']}; border:1px solid {COLORS['border']};
             border-radius:14px; padding:18px; box-shadow:0 1px 4px {COLORS['shadow']};">
            <div style="font-size:16px; font-weight:700; color:{COLORS['text']};">
                🎯 Model Accuracy Trend</div>
            <div style="font-size:12px; color:{COLORS['text_muted']}; margin-top:2px;">
                XGBoost demand classifier — last 30 days</div>
        </div>
        """, unsafe_allow_html=True)

        random.seed(77)
        days = list(range(1, 31))
        accuracy = [88 + random.uniform(0, 6) for _ in days]

        fig = go.Figure(go.Scatter(
            x=days, y=accuracy, mode='lines',
            line=dict(color=COLORS["accent"], width=2.5),
            fill='tozeroy', fillcolor='rgba(45,159,127,0.08)',
        ))
        fig.update_layout(
            plot_bgcolor=COLORS["chart_bg"], paper_bgcolor=COLORS["chart_bg"],
            font=dict(family="Inter", color=COLORS["text_muted"], size=11),
            xaxis=dict(gridcolor=COLORS["chart_grid"], showgrid=True, title="Day"),
            yaxis=dict(gridcolor=COLORS["chart_grid"], showgrid=True, range=[85, 100], title="Accuracy %"),
            margin=dict(l=50, r=20, t=10, b=40), height=280,
        )
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

    with c2:
        st.markdown(f"""
        <div style="background:{COLORS['card']}; border:1px solid {COLORS['border']};
             border-radius:14px; padding:18px; box-shadow:0 1px 4px {COLORS['shadow']};">
            <div style="font-size:16px; font-weight:700; color:{COLORS['text']};">
                📊 Agent Query Distribution</div>
            <div style="font-size:12px; color:{COLORS['text_muted']}; margin-top:2px;">
                Queries processed by each agent — today</div>
        </div>
        """, unsafe_allow_html=True)

        labels = ["Customer", "Inventory", "Anomaly", "Orchestrator"]
        values = [1204, 342, 89, 1635]
        colors = [COLORS["accent"], COLORS["chart_bar"], COLORS["warning"], COLORS["secondary"]]

        fig = go.Figure(go.Pie(
            labels=labels, values=values,
            marker=dict(colors=colors),
            textinfo='label+percent', textfont=dict(size=12),
            hole=0.55,
        ))
        fig.update_layout(
            plot_bgcolor=COLORS["chart_bg"], paper_bgcolor=COLORS["chart_bg"],
            font=dict(family="Inter", color=COLORS["text"], size=11),
            margin=dict(l=20, r=20, t=10, b=20), height=280,
            showlegend=False,
        )
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
