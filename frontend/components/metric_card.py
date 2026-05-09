"""
BlackStores UI — Metric Card Component
Uses native st.metric — all styling comes from global CSS.
"""

import streamlit as st
from assets.styles import COLORS


def metric_card(title: str, value: str, delta: str = None, color: str = None,
                icon: str = ""):
    """Render a metric card using native st.metric."""
    label = f"{icon}  {title}" if icon else title
    st.metric(label=label, value=value, delta=delta)
