"""
BlackStores UI — Alert Badge Component
Uses native st.expander — severity shown via icon prefix.
"""

import streamlit as st
from assets.styles import COLORS

_SEV_CONFIG = {
    "critical": {"icon": "🔴", "label": "CRITICAL"},
    "high":     {"icon": "🟠", "label": "HIGH"},
    "warning":  {"icon": "🟡", "label": "WARNING"},
    "medium":   {"icon": "🟡", "label": "MEDIUM"},
    "info":     {"icon": "🔵", "label": "INFO"},
    "low":      {"icon": "⚪", "label": "LOW"},
}


def alert_badge(message: str, severity: str = "info", detail: str = None,
                product_name: str = "", timestamp: str = ""):
    """Render a severity-colored alert using native st.expander."""
    sev = severity.lower()
    conf = _SEV_CONFIG.get(sev, _SEV_CONFIG["info"])
    icon = conf["icon"]
    label = conf["label"]

    header = f"{product_name} · {timestamp}" if product_name else timestamp
    title = f"{icon} {label}  —  {header}" if header else f"{icon} {label}"

    with st.expander(title, expanded=True):
        st.markdown(message)
        if detail:
            st.caption(detail)
