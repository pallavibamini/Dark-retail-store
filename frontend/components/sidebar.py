"""
BlackStores UI — Sidebar
Dark teal sidebar with mint-green active states, expanded navigation,
workspace selectors, and system status.
"""

import streamlit as st
from assets.styles import COLORS

NAV_ITEMS = [
    ("📊", "Dashboard",   "dashboard"),
    ("💬", "Customer AI",  "customer_chat"),
    ("⚙️", "Admin",        "admin"),
    ("📦", "Inventory",    "inventory"),
    ("⚠️", "Anomalies",    "anomaly_alerts"),
    ("🤖", "AI Agents",    "ai_agents"),
    ("📈", "Analytics",    "analytics"),
]

WAREHOUSES = {
    "1": "W1 · Madhapur",
    "2": "W2 · Kondapur",
    "3": "W3 · Gachibowli",
    "4": "W4 · Kukatpally",
    "5": "W5 · Secunderabad",
}


def render_sidebar():
    with st.sidebar:
        # ── Logo ──────────────────────────────────
        st.markdown(f"""
        <div style="padding:18px 12px 6px 12px;">
            <div style="display:flex; align-items:center; gap:10px;">
                <div style="width:36px; height:36px; border-radius:10px;
                     background:linear-gradient(135deg,{COLORS['accent']},{COLORS['secondary']});
                     display:flex; align-items:center; justify-content:center; font-size:18px;">
                    ⚡
                </div>
                <div>
                    <div style="font-size:18px; font-weight:800; color:#FFFFFF;
                         letter-spacing:-0.5px; font-family:'Inter',sans-serif;">
                        BlackStores
                    </div>
                    <div style="font-size:9px; color:{COLORS['sidebar_muted']};
                         letter-spacing:3px; text-transform:uppercase;
                         font-family:'JetBrains Mono',monospace;">
                        AI OPERATIONS
                    </div>
                </div>
            </div>
        </div>
        """, unsafe_allow_html=True)

        st.markdown(f"<hr style='border-color:rgba(62,207,165,0.1); margin:10px 0;'>",
                    unsafe_allow_html=True)

        # ── Workspace label ──────────────────────
        st.markdown(f"""
        <div style="font-size:10px; color:{COLORS['sidebar_muted']}; letter-spacing:2px;
             text-transform:uppercase; margin-bottom:6px; padding:0 12px;
             font-family:'JetBrains Mono',monospace;">
            WORKSPACE
        </div>
        """, unsafe_allow_html=True)

        # ── Navigation ────────────────────────────
        for icon, label, key in NAV_ITEMS:
            is_active = st.session_state.get("current_page") == key
            btn_type = "primary" if is_active else "secondary"
            if st.button(f"{icon}  {label}", key=f"nav_{key}",
                         use_container_width=True, type=btn_type):
                st.session_state.current_page = key
                st.rerun()

        st.markdown(f"<hr style='border-color:rgba(62,207,165,0.1); margin:14px 0;'>",
                    unsafe_allow_html=True)

        # ── Warehouse Selector ────────────────────
        wh_keys = list(WAREHOUSES.keys())
        wh_labels = list(WAREHOUSES.values())
        wh_idx = st.selectbox(
            "ACTIVE WAREHOUSE",
            range(len(wh_labels)),
            format_func=lambda i: wh_labels[i],
            index=int(st.session_state.get("warehouse_id", "1")) - 1,
            key="wh_selector",
        )
        st.session_state.warehouse_id = wh_keys[wh_idx]

        # ── Settings button ───────────────────────
        st.markdown("<div style='margin-top:24px;'></div>", unsafe_allow_html=True)
        if st.button("⚙️  Settings", key="nav_settings", use_container_width=True):
            st.session_state.current_page = "settings"
            st.rerun()

        # ── Footer ────────────────────────────────
        st.markdown(f"""
        <div style="margin-top:30px; padding:0 12px;">
            <hr style='border-color:rgba(62,207,165,0.08); margin-bottom:12px;'>
            <div style="font-size:10px; color:{COLORS['sidebar_muted']}; text-align:center;
                 font-family:'JetBrains Mono',monospace; letter-spacing:1px;">
                v2.0.0 · AZURE CLOUD<br/>
                <span style="color:{COLORS['sidebar_accent']};">POWERED BY GPT-4o</span>
            </div>
        </div>
        """, unsafe_allow_html=True)
