"""
BlackStores UI — Chat Bubble Component
Uses native st.chat_message — all styling via global CSS.
"""

import streamlit as st
from assets.styles import COLORS


def chat_bubble(message: str, role: str = "assistant", timestamp: str = "",
                sources: list = None):
    """Render a styled chat bubble using native st.chat_message."""
    avatar = "👤" if role == "user" else "🏪"
    with st.chat_message(role, avatar=avatar):
        st.markdown(message)
        if sources:
            st.caption("**Sources:** " + ", ".join(f"📎 {s}" for s in sources))
        if timestamp:
            st.caption(timestamp)
