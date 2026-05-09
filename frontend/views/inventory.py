"""
BlackStores UI — Inventory Page
Color-coded inventory table, Plotly charts, summary cards, AI chat.
Light theme with dark chart backgrounds.
"""

import os

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

from assets.styles import COLORS
from components.metric_card import metric_card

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
def _fetch_inventory(wid):
    """Try the new inventory-list endpoint; fall back to restock-alerts + seed data."""
    # Try primary endpoint
    try:
        r = requests.get(f"{BACKEND_URL}/api/ingest/inventory-list",
                         params={"warehouse_id": wid}, timeout=10)
        if r.status_code == 200:
            data = r.json().get("data", {})
            if isinstance(data, dict):
                items = data.get("items", [])
                if items:
                    return items
    except Exception:
        pass

    # Fallback: build from restock-alerts + seed product data
    try:
        r = requests.get(f"{BACKEND_URL}/api/predict/restock-alerts",
                         params={"warehouse_id": wid}, timeout=10)
        restock_items = []
        if r.status_code == 200:
            d = r.json().get("data", {})
            restock_items = d.get("alerts", d.get("restock_alerts", []))
    except Exception:
        restock_items = []

    # Seed product catalog (from schema.sql)
    _SEED_PRODUCTS = [
        {"product_id":1, "product_name":"Amul Toned Milk 500ml",     "category":"Dairy",               "unit_price":28.0,  "reorder_point":50},
        {"product_id":2, "product_name":"Amul Butter 100g",          "category":"Dairy",               "unit_price":56.0,  "reorder_point":30},
        {"product_id":3, "product_name":"Nandini Curd 400g",         "category":"Dairy",               "unit_price":35.0,  "reorder_point":40},
        {"product_id":4, "product_name":"Britannia Cheese Slices",   "category":"Dairy",               "unit_price":95.0,  "reorder_point":20},
        {"product_id":5, "product_name":"Lays Classic Salted 52g",   "category":"Snacks",              "unit_price":20.0,  "reorder_point":60},
        {"product_id":6, "product_name":"Haldirams Aloo Bhujia 200g","category":"Snacks",              "unit_price":55.0,  "reorder_point":40},
        {"product_id":7, "product_name":"Parle-G Biscuits 250g",     "category":"Snacks",              "unit_price":25.0,  "reorder_point":80},
        {"product_id":8, "product_name":"Cadbury Dairy Milk 50g",    "category":"Snacks",              "unit_price":45.0,  "reorder_point":35},
        {"product_id":9, "product_name":"Coca-Cola 750ml",           "category":"Beverages",           "unit_price":40.0,  "reorder_point":50},
        {"product_id":10,"product_name":"Tropicana Orange 1L",       "category":"Beverages",           "unit_price":99.0,  "reorder_point":25},
        {"product_id":11,"product_name":"Red Bull 250ml",            "category":"Beverages",           "unit_price":115.0, "reorder_point":15},
        {"product_id":12,"product_name":"Bisleri Water 1L",          "category":"Beverages",           "unit_price":20.0,  "reorder_point":100},
        {"product_id":13,"product_name":"Bananas 1kg",               "category":"Fruits & Vegetables", "unit_price":45.0,  "reorder_point":30},
        {"product_id":14,"product_name":"Tomatoes 1kg",              "category":"Fruits & Vegetables", "unit_price":35.0,  "reorder_point":25},
        {"product_id":15,"product_name":"Onions 1kg",                "category":"Fruits & Vegetables", "unit_price":30.0,  "reorder_point":40},
        {"product_id":16,"product_name":"Apples Shimla 1kg",         "category":"Fruits & Vegetables", "unit_price":180.0, "reorder_point":15},
        {"product_id":17,"product_name":"Dove Soap 100g",            "category":"Personal Care",       "unit_price":55.0,  "reorder_point":30},
        {"product_id":18,"product_name":"Colgate MaxFresh 150g",     "category":"Personal Care",       "unit_price":99.0,  "reorder_point":25},
        {"product_id":19,"product_name":"Head & Shoulders 180ml",    "category":"Personal Care",       "unit_price":199.0, "reorder_point":20},
        {"product_id":20,"product_name":"Nivea Body Lotion 200ml",   "category":"Personal Care",       "unit_price":225.0, "reorder_point":15},
    ]

    # Stock levels per warehouse from schema.sql seed data
    _SEED_STOCKS = {
        "1": [120,60,90,35,150,80,200,75,100,50,30,250,60,55,95,25,70,55,40,30],
        "2": [85,45,70,28,130,65,175,60,80,40,22,200,45,40,80,20,55,40,30,22],
        "3": [95,55,80,30,140,70,190,65,90,45,25,220,50,45,85,22,60,45,35,25],
        "4": [140,70,100,40,180,90,220,85,120,60,35,280,70,65,110,30,80,60,50,35],
        "5": [110,50,65,25,120,60,160,55,75,35,20,180,40,35,70,18,50,35,25,20],
    }

    # Merge restock data with seed products
    restock_ids = {a.get("product_id"): a for a in restock_items}
    stocks = _SEED_STOCKS.get(str(wid), _SEED_STOCKS["1"])

    items = []
    for i, prod in enumerate(_SEED_PRODUCTS):
        pid = prod["product_id"]
        stock = stocks[i] if i < len(stocks) else 0

        # Override stock from restock alerts if available
        if pid in restock_ids:
            stock = restock_ids[pid].get("current_stock", stock)

        items.append({
            "product_id": pid,
            "product_name": prod["product_name"],
            "category": prod["category"],
            "unit_price": prod["unit_price"],
            "reorder_point": prod["reorder_point"],
            "current_stock": stock,
        })

    return items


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
                          json={"message": msg, "user_type": "admin", "warehouse_id": wid},
                          timeout=30)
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
#  Charts                                                                 #
# ===================================================================== #

def _top_products_chart(df):
    """Top 10 products by stock level — horizontal bar on dark bg."""
    if "current_stock" not in df.columns or "product_name" not in df.columns:
        return None

    top = df.nlargest(10, "current_stock")[["product_name", "current_stock"]].iloc[::-1]

    colors = []
    for v in top["current_stock"]:
        if v == 0:
            colors.append(COLORS["critical"])
        elif v < 20:
            colors.append(COLORS["warning"])
        else:
            colors.append(COLORS["chart_bar"])

    fig = go.Figure(go.Bar(
        x=top["current_stock"],
        y=top["product_name"],
        orientation="h",
        marker=dict(color=colors, line=dict(width=0)),
        text=top["current_stock"],
        textposition="auto",
        textfont=dict(family="JetBrains Mono", size=11, color="#FFFFFF"),
    ))

    fig.update_layout(
        plot_bgcolor=COLORS["chart_bg"], paper_bgcolor=COLORS["chart_bg"],
        font=dict(family="Inter", color=COLORS["text_muted"], size=11),
        xaxis=dict(gridcolor=COLORS["chart_grid"], showgrid=True, zeroline=False, title="Stock"),
        yaxis=dict(showgrid=False),
        margin=dict(l=10, r=20, t=10, b=40),
        height=350,
    )
    return fig


# ===================================================================== #
#  Page Entry Point                                                       #
# ===================================================================== #

def render():
    wid = st.session_state.get("warehouse_id", "1")
    wh_name = WAREHOUSES.get(wid, "Unknown")

    # ── Header ────────────────────────────────────
    st.markdown(f"""
    <div style="margin-bottom:4px;">
        <div style="font-size:11px; font-weight:600; color:{COLORS['accent']}; letter-spacing:2px;
             text-transform:uppercase; font-family:'JetBrains Mono',monospace; margin-bottom:4px;">
            STOCK MANAGEMENT
        </div>
        <div style="font-size:28px; font-weight:800; letter-spacing:-0.5px;
             background: linear-gradient(135deg, {COLORS['accent']}, {COLORS['secondary']});
             -webkit-background-clip: text; -webkit-text-fill-color: transparent;
             background-clip: text; font-family:'Inter',sans-serif;">
            Inventory Control
        </div>
        <div style="font-size:13px; color:{COLORS['text_secondary']}; margin-top:2px;">
            {wh_name} · Live inventory levels
        </div>
    </div>
    """, unsafe_allow_html=True)

    # Fetch
    with st.spinner("Loading inventory..."):
        raw = _fetch_inventory(wid)

    if not raw:
        st.warning("📦 No inventory data available for this warehouse.")
        return

    df = pd.DataFrame(raw)

    # ── Summary KPIs ──────────────────────────────
    total = len(df)
    low_stock = 0
    out_of_stock = 0

    if "current_stock" in df.columns:
        out_of_stock = int((df["current_stock"] == 0).sum())
        low_stock = int((df["current_stock"] < 20).sum()) - out_of_stock

    k1, k2, k3 = st.columns(3)
    with k1:
        metric_card("Total SKUs", str(total), icon="📦", color=COLORS["accent"])
    with k2:
        metric_card("Low Stock", str(low_stock), icon="⚠️", color=COLORS["warning"])
    with k3:
        metric_card("Out of Stock", str(out_of_stock), icon="🔴", color=COLORS["critical"])

    st.markdown("<div style='margin:20px 0;'></div>", unsafe_allow_html=True)

    # ── Filters ───────────────────────────────────
    f1, f2, f3 = st.columns([2, 2, 1])
    with f1:
        search = st.text_input("🔍 Search", placeholder="Product name...",
                               key="inv_search", label_visibility="collapsed")
    with f2:
        if "category" in df.columns:
            cats = ["All Categories"] + sorted(df["category"].dropna().unique().tolist())
            cat_sel = st.selectbox("Category", cats, key="inv_cat", label_visibility="collapsed")
        else:
            cat_sel = "All Categories"
    with f3:
        if st.button("📥 Export CSV", use_container_width=True):
            csv = df.to_csv(index=False)
            st.download_button("Download", data=csv, file_name="inventory.csv", mime="text/csv")

    # Filter
    filtered = df.copy()
    if search:
        filtered = filtered[filtered.apply(lambda r: search.lower() in str(r.values).lower(), axis=1)]
    if cat_sel != "All Categories" and "category" in filtered.columns:
        filtered = filtered[filtered["category"] == cat_sel]

    st.caption(f"Showing {len(filtered)} of {total} products")

    # ── Two columns: Table + Chart ────────────────
    t1, t2 = st.columns([3, 2])

    with t1:
        st.markdown(f"""
        <div style="font-size:15px; font-weight:700; color:{COLORS['text']}; margin-bottom:8px;">
            📋 Inventory Table</div>
        """, unsafe_allow_html=True)

        if filtered.empty:
            st.info("No products match your filters.")
        else:
            col_map = {
                "product_name": "Product", "name": "Product", "category": "Category",
                "current_stock": "Stock", "unit_of_measure": "Unit",
                "reorder_point": "Reorder", "unit_price": "Price",
            }
            display_cols = [c for c in col_map if c in filtered.columns]
            display_df = filtered[display_cols].rename(columns=col_map)

            def _color_stock(val):
                try:
                    v = float(val)
                    if v == 0:
                        return "background-color: rgba(239,68,68,0.12); color: #DC2626; font-weight:700;"
                    elif v < 20:
                        return "background-color: rgba(245,158,11,0.10); color: #D97706; font-weight:600;"
                    elif v > 50:
                        return "background-color: rgba(16,185,129,0.08); color: #059669;"
                except (ValueError, TypeError):
                    pass
                return ""

            if "Stock" in display_df.columns:
                styled = display_df.style.map(_color_stock, subset=["Stock"])
                st.dataframe(styled, use_container_width=True, hide_index=True, height=380)
            else:
                st.dataframe(display_df, use_container_width=True, hide_index=True, height=380)

    with t2:
        st.markdown(f"""
        <div style="font-size:15px; font-weight:700; color:{COLORS['text']}; margin-bottom:8px;">
            📊 Top 10 by Stock Level</div>
        """, unsafe_allow_html=True)

        fig = _top_products_chart(filtered)
        if fig:
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
        else:
            st.info("Not enough data for chart.")

    st.divider()

    # ── AI Chat ───────────────────────────────────
    st.markdown(f"""
    <div style="font-size:15px; font-weight:700; color:{COLORS['text']}; margin-bottom:8px;">
        🤖 Ask AI about Inventory</div>
    """, unsafe_allow_html=True)

    if inv_q := st.chat_input("Ask about inventory levels, trends, restock needs..."):
        with st.spinner("Analyzing..."):
            reply = _ai_chat(inv_q, wid)
        with st.chat_message("assistant", avatar="🤖"):
            st.markdown(reply)
