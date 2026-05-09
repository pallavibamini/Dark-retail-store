# Project Reflection — BlackStores AI Platform

## Technical Challenges

### 1. Multi-Agent Context Management

The trickiest challenge was designing the orchestrator to maintain coherent conversation context across three agents with fundamentally different roles. When an admin asks "what needs restocking?" and then follows up with "show me anomalies for the same warehouse," the system needs to carry forward the warehouse context without the user repeating it. My initial approach passed the full message history to every agent, but this led to token bloat and confused responses when switching between inventory and anomaly contexts.

The solution was a two-part design: the orchestrator maintains a trimmed session history (last 10 messages) and injects warehouse context as a system-level prefix before passing messages to the relevant agent. This keeps each agent focused while preserving conversational continuity. The keyword-based intent classifier isn't sophisticated — a production system would benefit from a lightweight intent model — but it handles the common cases reliably and degrades gracefully to the inventory agent as a safe default.

### 2. Prophet Training with Sparse Data

Demand forecasting for dark stores faces a unique data challenge: many product-warehouse combinations have intermittent or very short sales histories. Prophet requires at least two non-null data points, but I set a minimum threshold of 14 days to avoid wildly inaccurate models. The real difficulty was feature engineering — adding rolling 7-day and 14-day averages as regressors improved accuracy significantly, but these features themselves require historical depth, creating a chicken-and-egg problem for newer products.

I addressed this by implementing a fallback: products with fewer than 14 days of sales data are excluded from model training and their forecasts are flagged as unavailable in the API. The model registry tracks per-model MAE and MAPE, allowing the admin dashboard to surface forecast confidence alongside predictions. This transparency is critical — warehouse managers need to know when to trust the numbers.

### 3. Streamlit Layout for Complex Admin UI

Building a production-feeling dashboard in Streamlit required working around its linear rendering model. The admin dashboard demanded a layout with four metric cards, a split pane (restock table + embedded chat), and an anomaly section — all fed by live API data with loading states. Streamlit's `st.columns()` handles basic grids, but complex nested layouts with inline forms, hover effects, and animated loading skeletons required injecting raw HTML/CSS via `st.markdown(unsafe_allow_html=True)`.

The design system approach saved significant time: defining all colours, typography, and spacing as Python dicts in a single `styles.py` meant every component could reference tokens consistently. The challenge was ensuring visual interactions (hover states, expand/collapse) worked within Streamlit's re-render cycle.

---

## Key Learnings

- **RAG quality depends more on chunking strategy than embedding model.** Overlapping 500-character chunks with sentence-boundary awareness produced noticeably better retrieval than naive fixed-length splits.
- **Lazy agent initialisation matters.** Loading three LangChain agents at startup added 4-5 seconds to cold starts. Lazy loading per agent type cut startup to under a second.
- **Delta Lake's time-travel and ACID guarantees simplify debugging data pipelines.** Being able to query previous versions of Silver/Gold tables during development was invaluable for validating transformations.

---

## What I Would Optimize with More Time

1. **Fine-tune embeddings** on BlackStores' actual product catalog and support documentation. The generic text-embedding-3-small model works, but domain-specific fine-tuning would improve retrieval precision for product queries with regional terminology.
2. **Add real-time order streaming** with Azure Event Hub and Spark Structured Streaming, replacing the current batch CSV ingestion. This would enable near-real-time inventory updates and sub-minute anomaly detection.
3. **Implement MCP-based agent protocol** for interoperability, allowing agents to communicate via a standardised message format rather than custom dicts. This would make it easier to add new agents or swap LLM providers without refactoring the orchestrator.
4. **A/B test agent response quality** using a feedback loop: collect thumbs-up/down from users, compute response quality scores per agent configuration, and automatically promote the better-performing prompt/model combination.

---

## Real-World Relevance

This project closely mirrors the operational architecture of dark store platforms like Zepto and Blinkit, where the core challenge is coordinating demand prediction, warehouse inventory management, and customer support at speed. The 10-minute delivery promise depends on accurate demand forecasting (to pre-position stock), real-time anomaly detection (to catch shrinkage or demand spikes before they cause stockouts), and intelligent customer support (to reduce the load on human agents during peak hours). BlackStores simulates this end-to-end pipeline — from Databricks ETL through ML inference to multi-agent chat — in a way that demonstrates how each component contributes to the overall operational velocity that defines quick commerce.
