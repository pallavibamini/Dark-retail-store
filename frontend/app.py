"""
BlackStores AI Platform — Main App Entry Point
Role-based routing, top bar, global CSS injection.
"""

import os
import time

import requests
import streamlit as st

from assets.styles import COLORS, inject_global_css
from components.sidebar import render_sidebar

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="BlackStores AI · Operations",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

BACKEND_URL = os.getenv(
    "BACKEND_URL",
    "https://blackstores-api.bravedune-feae9186.uaenorth.azurecontainerapps.io",
)


# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------
def _init_state():
    defaults = {
        "current_page": "dashboard",
        "role": "Warehouse Manager",
        "warehouse_id": "1",
        "backend_healthy": False,
        "last_health_check": 0,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


# ---------------------------------------------------------------------------
# Health Check
# ---------------------------------------------------------------------------
@st.cache_data(ttl=30, show_spinner=False)
def check_backend_health() -> dict:
    try:
        resp = requests.get(f"{BACKEND_URL}/health", timeout=5)
        if resp.status_code == 200:
            return {"ok": True, "data": resp.json()}
    except Exception:
        pass
    return {"ok": False, "data": {}}


# ---------------------------------------------------------------------------
# Top Bar
# ---------------------------------------------------------------------------
def _render_top_bar():
    health = check_backend_health()
    is_ok = health["ok"]
    st.session_state.backend_healthy = is_ok

    dot_color = COLORS["success"] if is_ok else COLORS["critical"]
    status_text = "ALL SYSTEMS OPERATIONAL" if is_ok else "BACKEND OFFLINE"
    ts = time.strftime("%H:%M:%S", time.gmtime())

    st.markdown(f"""
    <div style="display:flex; align-items:center; justify-content:space-between;
         padding:10px 20px; background:{COLORS['card']}; border:1px solid {COLORS['border']};
         border-radius:12px; margin-bottom:16px; box-shadow:0 1px 3px {COLORS['shadow']};">
        <div style="display:flex; align-items:center; gap:16px;">
            <div style="display:flex; align-items:center; gap:8px;">
                <div style="width:8px; height:8px; border-radius:50%; background:{dot_color};
                     animation:pulse-{'green' if is_ok else 'red'} 2s infinite;"></div>
                <span style="color:{dot_color}; font-weight:600; font-size:11px;
                      letter-spacing:1px; font-family:'JetBrains Mono',monospace;">
                    {status_text}
                </span>
            </div>
        </div>
        <div style="display:flex; align-items:center; gap:20px;">
            <span style="font-size:11px; color:{COLORS['text_muted']};
                  font-family:'JetBrains Mono',monospace;">
                🔔 3 &nbsp;|&nbsp; Updated: {ts}
            </span>
            <div style="display:flex; align-items:center; gap:8px;">
                <div style="width:32px; height:32px; border-radius:50%;
                     background:linear-gradient(135deg,{COLORS['accent']},{COLORS['secondary']});
                     display:flex; align-items:center; justify-content:center;
                     font-size:13px; font-weight:700; color:#fff;">AK</div>
                <div>
                    <div style="font-size:12px; font-weight:600; color:{COLORS['text']};">Aarav K.</div>
                    <div style="font-size:10px; color:{COLORS['text_muted']};">Ops Manager</div>
                </div>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Page Router
# ---------------------------------------------------------------------------
def _render_page():
    page = st.session_state.current_page

    if page == "dashboard":
        from views.dashboard import render
        render()
    elif page == "customer_chat":
        from views.customer_chat import render
        render()
    elif page == "admin":
        from views.admin import render
        render()
    elif page == "inventory":
        from views.inventory import render
        render()
    elif page == "anomaly_alerts":
        from views.anomaly_alerts import render
        render()
    elif page == "ai_agents":
        from views.ai_agents import render
        render()
    elif page == "analytics":
        from views.analytics import render
        render()
    elif page == "settings":
        _render_settings()
    else:
        from views.dashboard import render
        render()


def _render_settings():
    # Header
    st.markdown(f"""
    <div style="margin-bottom:16px;">
        <div style="font-size:11px; font-weight:600; color:{COLORS['accent']}; letter-spacing:2px;
             text-transform:uppercase; font-family:'JetBrains Mono',monospace; margin-bottom:4px;">
            CONFIGURATION
        </div>
        <div style="font-size:30px; font-weight:800; letter-spacing:-0.5px;
             background: linear-gradient(135deg, {COLORS['accent']}, {COLORS['secondary']});
             -webkit-background-clip: text; -webkit-text-fill-color: transparent;
             background-clip: text; font-family:'Inter',sans-serif;">
            Settings
        </div>
        <div style="font-size:13px; color:{COLORS['text_secondary']}; margin-top:2px;">
            Platform configuration, system info and preferences.
        </div>
    </div>
    """, unsafe_allow_html=True)

    col1, col2 = st.columns(2)

    # ── System Info ───────────────────────────────
    with col1:
        st.markdown(f"""
        <div style="background:{COLORS['card']}; border:1px solid {COLORS['border']};
             border-radius:14px; padding:22px; box-shadow:0 1px 4px {COLORS['shadow']}; margin-bottom:16px;">
            <div style="display:flex; align-items:center; gap:10px; margin-bottom:16px;">
                <span style="font-size:20px;">🖥️</span>
                <span style="font-size:16px; font-weight:700; color:{COLORS['text']};">System Information</span>
            </div>
            <table style="width:100%; font-family:'Inter',sans-serif; border-collapse:collapse;">
                <tr style="border-bottom:1px solid {COLORS['border']};">
                    <td style="padding:10px 0; font-size:12px; color:{COLORS['text_muted']}; font-weight:600;">Platform</td>
                    <td style="padding:10px 0; font-size:13px; color:{COLORS['text']}; text-align:right;
                        font-family:'JetBrains Mono',monospace;">BlackStores AI v2.0.0</td>
                </tr>
                <tr style="border-bottom:1px solid {COLORS['border']};">
                    <td style="padding:10px 0; font-size:12px; color:{COLORS['text_muted']}; font-weight:600;">Backend</td>
                    <td style="padding:10px 0; font-size:13px; color:{COLORS['text']}; text-align:right;
                        font-family:'JetBrains Mono',monospace;">Azure Container Apps</td>
                </tr>
                <tr style="border-bottom:1px solid {COLORS['border']};">
                    <td style="padding:10px 0; font-size:12px; color:{COLORS['text_muted']}; font-weight:600;">Region</td>
                    <td style="padding:10px 0; font-size:13px; color:{COLORS['text']}; text-align:right;
                        font-family:'JetBrains Mono',monospace;">UAE North</td>
                </tr>
                <tr style="border-bottom:1px solid {COLORS['border']};">
                    <td style="padding:10px 0; font-size:12px; color:{COLORS['text_muted']}; font-weight:600;">Database</td>
                    <td style="padding:10px 0; font-size:13px; color:{COLORS['text']}; text-align:right;
                        font-family:'JetBrains Mono',monospace;">Azure SQL</td>
                </tr>
                <tr style="border-bottom:1px solid {COLORS['border']};">
                    <td style="padding:10px 0; font-size:12px; color:{COLORS['text_muted']}; font-weight:600;">AI Model</td>
                    <td style="padding:10px 0; font-size:13px; color:{COLORS['text']}; text-align:right;
                        font-family:'JetBrains Mono',monospace;">GPT-4o (Azure OpenAI)</td>
                </tr>
                <tr style="border-bottom:1px solid {COLORS['border']};">
                    <td style="padding:10px 0; font-size:12px; color:{COLORS['text_muted']}; font-weight:600;">ML Models</td>
                    <td style="padding:10px 0; font-size:13px; color:{COLORS['text']}; text-align:right;
                        font-family:'JetBrains Mono',monospace;">XGBoost + Isolation Forest</td>
                </tr>
                <tr>
                    <td style="padding:10px 0; font-size:12px; color:{COLORS['text_muted']}; font-weight:600;">Search</td>
                    <td style="padding:10px 0; font-size:13px; color:{COLORS['text']}; text-align:right;
                        font-family:'JetBrains Mono',monospace;">Azure AI Search (RAG)</td>
                </tr>
            </table>
        </div>
        """, unsafe_allow_html=True)

        # Notification Preferences
        st.markdown(f"""
        <div style="background:{COLORS['card']}; border:1px solid {COLORS['border']};
             border-radius:14px; padding:22px; box-shadow:0 1px 4px {COLORS['shadow']};">
            <div style="display:flex; align-items:center; gap:10px; margin-bottom:16px;">
                <span style="font-size:20px;">🔔</span>
                <span style="font-size:16px; font-weight:700; color:{COLORS['text']};">Notification Preferences</span>
            </div>
        </div>
        """, unsafe_allow_html=True)

        st.toggle("Critical anomaly alerts", value=True, key="notif_critical")
        st.toggle("Restock reminders", value=True, key="notif_restock")
        st.toggle("Daily summary email", value=False, key="notif_summary")
        st.toggle("Agent escalation alerts", value=True, key="notif_escalation")

    # ── API & Warehouses ──────────────────────────
    with col2:
        # API Health
        health = check_backend_health()
        is_ok = health["ok"]
        status_color = COLORS["success"] if is_ok else COLORS["critical"]
        status_text = "Connected" if is_ok else "Disconnected"

        st.markdown(f"""
        <div style="background:{COLORS['card']}; border:1px solid {COLORS['border']};
             border-radius:14px; padding:22px; box-shadow:0 1px 4px {COLORS['shadow']}; margin-bottom:16px;">
            <div style="display:flex; align-items:center; gap:10px; margin-bottom:16px;">
                <span style="font-size:20px;">🔗</span>
                <span style="font-size:16px; font-weight:700; color:{COLORS['text']};">API Configuration</span>
            </div>
            <div style="background:{COLORS['bg']}; border-radius:10px; padding:14px; margin-bottom:12px;">
                <div style="font-size:10px; color:{COLORS['text_muted']}; text-transform:uppercase;
                     letter-spacing:1px; margin-bottom:4px;">Backend URL</div>
                <div style="font-size:12px; color:{COLORS['text']}; font-family:'JetBrains Mono',monospace;
                     word-break:break-all;">{BACKEND_URL}</div>
            </div>
            <div style="display:flex; align-items:center; gap:8px;">
                <div style="width:10px; height:10px; border-radius:50%; background:{status_color};"></div>
                <span style="font-size:13px; font-weight:600; color:{status_color};">{status_text}</span>
            </div>
        </div>
        """, unsafe_allow_html=True)

        # Warehouse Configuration
        st.markdown(f"""
        <div style="background:{COLORS['card']}; border:1px solid {COLORS['border']};
             border-radius:14px; padding:22px; box-shadow:0 1px 4px {COLORS['shadow']}; margin-bottom:16px;">
            <div style="display:flex; align-items:center; gap:10px; margin-bottom:16px;">
                <span style="font-size:20px;">🏭</span>
                <span style="font-size:16px; font-weight:700; color:{COLORS['text']};">Warehouse Configuration</span>
            </div>
        """, unsafe_allow_html=True)

        warehouses = [
            ("W1", "DarkStore Madhapur",     "Hyderabad", "West",    "6,000 units"),
            ("W2", "DarkStore Kondapur",     "Hyderabad", "West",    "4,500 units"),
            ("W3", "DarkStore Gachibowli",   "Hyderabad", "West",    "5,500 units"),
            ("W4", "DarkStore Kukatpally",   "Hyderabad", "North",   "7,000 units"),
            ("W5", "DarkStore Secunderabad", "Hyderabad", "Central", "8,000 units"),
        ]
        for code, name, city, zone, cap in warehouses:
            st.markdown(f"""
            <div style="display:flex; align-items:center; justify-content:space-between;
                 padding:8px 0; border-bottom:1px solid {COLORS['border']};">
                <div>
                    <div style="font-size:13px; font-weight:600; color:{COLORS['text']};">{name}</div>
                    <div style="font-size:10px; color:{COLORS['text_muted']};">{city} · {zone} Zone · {cap}</div>
                </div>
                <span style="background:{COLORS['success_bg']}; color:{COLORS['success']}; padding:2px 8px;
                      border-radius:8px; font-size:10px; font-weight:600;">Active</span>
            </div>
            """, unsafe_allow_html=True)

        st.markdown("</div>", unsafe_allow_html=True)

        # Data Management
        st.markdown(f"""
        <div style="background:{COLORS['card']}; border:1px solid {COLORS['border']};
             border-radius:14px; padding:22px; box-shadow:0 1px 4px {COLORS['shadow']};">
            <div style="display:flex; align-items:center; gap:10px; margin-bottom:16px;">
                <span style="font-size:20px;">💾</span>
                <span style="font-size:16px; font-weight:700; color:{COLORS['text']};">Data Management</span>
            </div>
        </div>
        """, unsafe_allow_html=True)

        if st.button("🔄 Clear Cache & Refresh", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

        st.caption(f"Product catalog: 20 products · 5 categories · 5 warehouses")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    _init_state()
    inject_global_css()
    render_sidebar()
    _render_top_bar()
    _render_page()


if __name__ == "__main__":
    main()
