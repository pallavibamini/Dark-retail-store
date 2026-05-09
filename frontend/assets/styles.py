"""
BlackStores AI Platform — Design System & Global CSS
Premium mint/sage green theme · cream background · teal sidebar.
Inspired by modern SaaS operations dashboards.
"""

import streamlit as st

# ===================================================================== #
#  COLOR PALETTE                                                         #
# ===================================================================== #

COLORS = {
    # ── Backgrounds ──
    "bg":             "#F5F3EE",
    "bg_secondary":   "#FAFAF5",
    "card":           "#FFFFFF",
    "card_hover":     "#F9FAF7",

    # ── Sidebar (dark teal) ──
    "sidebar_bg":     "#1A3A34",
    "sidebar_bg_end": "#14302A",
    "sidebar_text":   "#D1E8E0",
    "sidebar_muted":  "#7AA99A",
    "sidebar_active": "rgba(62, 207, 165, 0.18)",
    "sidebar_accent": "#3ECFA5",

    # ── Accent Colors ──
    "accent":         "#2D9F7F",
    "accent_light":   "#E6F5F0",
    "accent_glow":    "rgba(45, 159, 127, 0.15)",
    "secondary":      "#3ECFA5",
    "secondary_light": "#ECFDF5",
    "secondary_glow": "rgba(62, 207, 165, 0.15)",

    # ── Semantic ──
    "success":        "#10B981",
    "success_bg":     "#ECFDF5",
    "warning":        "#F59E0B",
    "warning_bg":     "#FFFBEB",
    "critical":       "#EF4444",
    "critical_bg":    "#FEF2F2",
    "info":           "#3B82F6",
    "info_bg":        "#EFF6FF",
    "high":           "#F97316",

    # ── Text ──
    "text":           "#1A2E35",
    "text_secondary": "#5F7A72",
    "text_muted":     "#9CB3AB",

    # ── Borders / Surfaces ──
    "border":         "rgba(45,159,127,0.12)",
    "border_strong":  "rgba(45,159,127,0.20)",
    "shadow":         "rgba(0,0,0,0.04)",

    # ── Chart palette ──
    "chart_bg":       "#FFFFFF",
    "chart_grid":     "rgba(45,159,127,0.08)",
    "chart_line":     "#3ECFA5",
    "chart_line2":    "#2D9F7F",
    "chart_bar":      "#B8A9E8",
    "chart_area":     "rgba(62, 207, 165, 0.10)",
}

# ===================================================================== #
#  GLOBAL CSS                                                             #
# ===================================================================== #

GLOBAL_CSS = f"""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&family=JetBrains+Mono:wght@400;500;600;700&display=swap');

    /* ── Base Reset ──────────────────────────────────── */
    html, body, [data-testid="stAppViewContainer"] {{
        background-color: {COLORS["bg"]} !important;
        color: {COLORS["text"]};
        font-family: 'Inter', -apple-system, sans-serif;
    }}

    [data-testid="stHeader"] {{
        background: transparent !important;
    }}

    .block-container {{
        padding: 1rem 2rem 2rem 2rem;
        max-width: 100%;
    }}

    /* ── Sidebar ─────────────────────────────────────── */
    [data-testid="stSidebar"] {{
        background: linear-gradient(180deg, {COLORS["sidebar_bg"]} 0%, {COLORS["sidebar_bg_end"]} 100%) !important;
        border-right: 1px solid rgba(62,207,165,0.1) !important;
    }}

    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {{
        color: {COLORS["sidebar_muted"]};
        font-size: 13px;
    }}

    /* Sidebar selectbox label */
    [data-testid="stSidebar"] .stSelectbox label {{
        color: {COLORS["sidebar_muted"]} !important;
        font-size: 10px !important;
        letter-spacing: 2px;
        text-transform: uppercase;
        font-family: 'JetBrains Mono', monospace;
    }}

    /* Sidebar selectbox dropdown */
    [data-testid="stSidebar"] .stSelectbox > div > div {{
        background-color: rgba(255,255,255,0.06) !important;
        color: {COLORS["sidebar_text"]} !important;
        border: 1px solid rgba(255,255,255,0.1) !important;
        border-radius: 8px !important;
    }}

    /* Sidebar nav buttons */
    [data-testid="stSidebar"] .stButton > button {{
        background: transparent !important;
        color: {COLORS["sidebar_text"]} !important;
        border: none !important;
        border-radius: 10px;
        padding: 0.55rem 1rem;
        font-weight: 500;
        font-size: 13px;
        box-shadow: none !important;
        transition: all 0.2s ease;
        text-align: left !important;
        justify-content: flex-start !important;
    }}

    [data-testid="stSidebar"] .stButton > button:hover {{
        background: rgba(62,207,165,0.1) !important;
        color: #fff !important;
        box-shadow: none !important;
        transform: none;
    }}

    [data-testid="stSidebar"] .stButton > button[kind="primary"] {{
        background: {COLORS["sidebar_active"]} !important;
        color: {COLORS["sidebar_accent"]} !important;
        font-weight: 600;
    }}

    /* ── Headings ─────────────────────────────────────── */
    h1 {{
        font-family: 'Inter', sans-serif !important;
        font-weight: 800 !important;
        color: {COLORS["text"]} !important;
        letter-spacing: -0.5px;
    }}

    h2 {{
        font-family: 'Inter', sans-serif !important;
        font-weight: 700 !important;
    }}

    /* ── Metric Cards ─────────────────────────────────── */
    [data-testid="stMetric"] {{
        background: {COLORS["card"]};
        border: 1px solid {COLORS["border"]};
        border-radius: 14px;
        padding: 1.2rem 1.4rem;
        box-shadow: 0 1px 3px {COLORS["shadow"]};
        transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
    }}

    [data-testid="stMetric"]:hover {{
        border-color: {COLORS["accent"]};
        box-shadow: 0 4px 20px {COLORS["accent_glow"]};
        transform: translateY(-2px);
    }}

    [data-testid="stMetric"] label {{
        color: {COLORS["text_secondary"]} !important;
        font-weight: 600;
        font-size: 11px !important;
        text-transform: uppercase;
        letter-spacing: 1.2px;
    }}

    [data-testid="stMetric"] [data-testid="stMetricValue"] {{
        color: {COLORS["text"]} !important;
        font-family: 'JetBrains Mono', monospace !important;
        font-weight: 700;
        font-size: 2rem !important;
    }}

    [data-testid="stMetric"] [data-testid="stMetricDelta"] {{
        font-family: 'JetBrains Mono', monospace !important;
        font-weight: 600;
    }}

    /* ── Main area buttons ───────────────────────────── */
    .block-container .stButton > button {{
        background: {COLORS["accent"]} !important;
        color: #FFFFFF !important;
        border: none !important;
        border-radius: 10px;
        padding: 0.55rem 1.3rem;
        font-weight: 600;
        font-family: 'Inter', sans-serif;
        font-size: 13px;
        transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
        box-shadow: 0 2px 8px {COLORS["accent_glow"]};
    }}

    .block-container .stButton > button:hover {{
        box-shadow: 0 6px 20px rgba(45,159,127,0.35) !important;
        transform: translateY(-1px);
    }}

    /* ── Inputs ───────────────────────────────────────── */
    .block-container .stTextInput input,
    .block-container .stSelectbox > div > div,
    .block-container .stTextArea textarea,
    .block-container .stNumberInput input {{
        background-color: {COLORS["card"]} !important;
        color: {COLORS["text"]} !important;
        border: 1px solid {COLORS["border"]} !important;
        border-radius: 10px !important;
        font-family: 'Inter', sans-serif;
        transition: border-color 0.2s ease;
    }}

    .block-container .stTextInput input:focus,
    .block-container .stTextArea textarea:focus {{
        border-color: {COLORS["accent"]} !important;
        box-shadow: 0 0 0 3px {COLORS["accent_glow"]} !important;
    }}

    .block-container .stSelectbox label,
    .block-container .stTextInput label,
    .block-container .stRadio label,
    .block-container .stMultiSelect label {{
        color: {COLORS["text_secondary"]} !important;
        font-weight: 500;
        font-size: 12px !important;
        text-transform: uppercase;
        letter-spacing: 0.8px;
    }}

    /* ── Chat Messages ───────────────────────────────── */
    [data-testid="stChatMessage"] {{
        background-color: {COLORS["card"]} !important;
        border: 1px solid {COLORS["border"]};
        border-radius: 14px;
        padding: 1rem;
        margin-bottom: 0.5rem;
        box-shadow: 0 1px 3px {COLORS["shadow"]};
    }}

    /* ── Chat Input ──────────────────────────────────── */
    [data-testid="stChatInput"] {{
        background-color: {COLORS["card"]} !important;
        border: 1px solid {COLORS["border"]} !important;
        border-radius: 14px !important;
        box-shadow: 0 2px 8px {COLORS["shadow"]};
    }}

    [data-testid="stChatInput"] textarea {{
        color: {COLORS["text"]} !important;
        font-family: 'Inter', sans-serif !important;
    }}

    /* ── Expander ─────────────────────────────────────── */
    details {{
        border: 1px solid {COLORS["border"]} !important;
        border-radius: 12px !important;
        background: {COLORS["card"]} !important;
        box-shadow: 0 1px 3px {COLORS["shadow"]};
    }}

    details summary {{
        color: {COLORS["text"]} !important;
        font-weight: 500;
    }}

    /* ── Tabs ─────────────────────────────────────────── */
    .stTabs [data-baseweb="tab-list"] {{
        gap: 4px;
        background: transparent;
    }}

    .stTabs [data-baseweb="tab"] {{
        color: {COLORS["text_secondary"]};
        font-weight: 500;
        border-radius: 8px 8px 0 0;
    }}

    .stTabs [data-baseweb="tab"][aria-selected="true"] {{
        color: {COLORS["accent"]} !important;
        border-bottom: 2px solid {COLORS["accent"]};
    }}

    /* ── Dataframe ────────────────────────────────────── */
    .stDataFrame {{
        border: 1px solid {COLORS["border"]} !important;
        border-radius: 12px;
        overflow: hidden;
        box-shadow: 0 1px 3px {COLORS["shadow"]};
    }}

    /* ── Radio as pills ──────────────────────────────── */
    .stRadio > div {{
        flex-direction: row;
        gap: 6px;
    }}

    .stRadio > div label {{
        background: {COLORS["card"]} !important;
        border: 1px solid {COLORS["border"]};
        border-radius: 20px;
        padding: 4px 16px;
        font-size: 12px;
        cursor: pointer;
        transition: all 0.2s ease;
        color: {COLORS["text_secondary"]};
    }}

    .stRadio > div label:hover {{
        border-color: {COLORS["accent"]};
        box-shadow: 0 0 10px {COLORS["accent_glow"]};
    }}

    /* ── Divider ──────────────────────────────────────── */
    hr {{
        border-color: {COLORS["border"]} !important;
        opacity: 0.6;
    }}

    /* ── Scrollbar ────────────────────────────────────── */
    ::-webkit-scrollbar {{
        width: 6px;
        height: 6px;
    }}

    ::-webkit-scrollbar-track {{
        background: {COLORS["bg"]};
    }}

    ::-webkit-scrollbar-thumb {{
        background: rgba(45,159,127,0.15);
        border-radius: 3px;
    }}

    ::-webkit-scrollbar-thumb:hover {{
        background: rgba(45,159,127,0.3);
    }}

    /* ── Animations ──────────────────────────────────── */
    @keyframes pulse-green {{
        0% {{ box-shadow: 0 0 0 0 rgba(16, 185, 129, 0.7); }}
        70% {{ box-shadow: 0 0 0 8px rgba(16, 185, 129, 0); }}
        100% {{ box-shadow: 0 0 0 0 rgba(16, 185, 129, 0); }}
    }}

    @keyframes pulse-red {{
        0% {{ box-shadow: 0 0 0 0 rgba(239, 68, 68, 0.7); }}
        70% {{ box-shadow: 0 0 0 8px rgba(239, 68, 68, 0); }}
        100% {{ box-shadow: 0 0 0 0 rgba(239, 68, 68, 0); }}
    }}

    /* ── Column gap ──────────────────────────────────── */
    [data-testid="stHorizontalBlock"] {{
        gap: 1rem;
    }}

    /* ── Status bar ──────────────────────────────────── */
    .status-bar {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 10px 20px;
        background: {COLORS["card"]};
        border: 1px solid {COLORS["border"]};
        border-radius: 12px;
        margin-bottom: 16px;
        font-size: 12px;
        font-family: 'JetBrains Mono', monospace;
        box-shadow: 0 1px 3px {COLORS["shadow"]};
    }}

    /* ── Spinner override ────────────────────────────── */
    .stSpinner > div {{
        border-top-color: {COLORS["accent"]} !important;
    }}

    /* ── Container borders ───────────────────────────── */
    [data-testid="stVerticalBlockBorderWrapper"] {{
        border-color: {COLORS["border"]} !important;
        border-radius: 12px;
    }}
</style>
"""


def inject_global_css():
    """Inject the full mint/sage theme CSS. Call once at app startup."""
    st.markdown(GLOBAL_CSS, unsafe_allow_html=True)
