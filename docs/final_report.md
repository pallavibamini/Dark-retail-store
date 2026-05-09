# BlackStores AI Platform — Final Project Report

---

## 1. Executive Summary

BlackStores is a production-grade AI-powered dark store operations platform built for 10-minute grocery delivery in Hyderabad. The platform spans **53 files** across 5 layers: a **FastAPI backend** (16 API endpoints), **Prophet + IsolationForest ML pipeline**, **LangChain multi-agent system** (3 agents + orchestrator), **RAG-powered knowledge search** via Azure AI Search, a **Streamlit frontend** (4 pages), and a **Databricks PySpark ETL pipeline** (Medallion architecture). All secrets are managed via Azure Key Vault, deployment uses Docker + GitHub Actions CI/CD to Azure Container Apps.

---

## 2. Project Structure

```
blackstores-ai-platform/
├── .env.example                         # Environment template
├── requirements.txt                     # 22 Python dependencies
├── README.md                            # Quick start + API table
│
├── backend/
│   ├── main.py                          # FastAPI app + lifespan
│   ├── config/settings.py               # Pydantic settings + Key Vault
│   ├── database/
│   │   ├── schema.sql                   # 9 tables (retail + analytics)
│   │   └── sql_client.py                # SQLAlchemy pooled client
│   ├── ml/
│   │   ├── train_forecast.py            # Prophet training
│   │   ├── predict_forecast.py          # Lazy inference
│   │   ├── anomaly_model.py             # IsolationForest
│   │   └── models/                      # Persisted .pkl files
│   ├── rag/
│   │   ├── embeddings.py                # Azure OpenAI embeddings
│   │   ├── search_client.py             # Azure AI Search HNSW
│   │   └── seed_knowledge_base.py       # 15 knowledge docs
│   ├── agents/
│   │   ├── customer_agent.py            # Customer ReAct agent
│   │   ├── inventory_agent.py           # Admin ReAct agent
│   │   ├── anomaly_agent.py             # LLM report agent
│   │   └── orchestrator.py              # Routing + session mgmt
│   ├── routers/
│   │   ├── ingest.py                    # Data ingestion endpoints
│   │   ├── predict.py                   # ML prediction endpoints
│   │   ├── search.py                    # RAG search endpoints
│   │   └── agent.py                     # Agent chat endpoints
│   └── tests/
│       ├── conftest.py                  # Shared fixtures
│       ├── test_ingest.py               # 8 tests
│       ├── test_predict.py              # 11 tests
│       ├── test_search.py               # 5 tests
│       └── test_agent.py                # 9 tests
│
├── frontend/
│   ├── app.py                           # Streamlit entry point
│   ├── assets/styles.py                 # Design system
│   ├── components/
│   │   ├── metric_card.py               # KPI card component
│   │   ├── alert_badge.py               # Alert row component
│   │   ├── chat_bubble.py               # Chat message component
│   │   └── sidebar.py                   # Navigation sidebar
│   └── pages/
│       ├── customer_chat.py             # Customer chat interface
│       ├── admin_dashboard.py           # Manager dashboard
│       ├── inventory.py                 # Inventory overview
│       └── anomaly_alerts.py            # Anomaly intelligence
│
├── data_engineering/
│   ├── databricks_notebooks/
│   │   ├── bronze_to_silver.py          # Raw CSV → cleaned Delta
│   │   └── silver_to_gold.py            # Aggregations + health
│   └── sql_scripts/create_schema.sql    # Gold layer DDL
│
├── deployment/
│   ├── Dockerfile                       # python:3.11-slim
│   ├── .dockerignore                    # Excludes caches/secrets
│   └── ci_cd.yml                        # GitHub Actions pipeline
│
└── docs/
    ├── architecture.md                  # System design + data flows
    └── reflection.md                    # Technical challenges + learnings
```

---

## 3. Backend Modules — Functions & Classes

### 3.1 Configuration — [backend/config/settings.py](file:///Users/baminipallavi/Desktop/projectt%20retail/blackstores-ai-platform/backend/config/settings.py)

| Class / Function | Purpose |
|-----------------|---------|
| `AzureOpenAISettings` | Azure OpenAI endpoint, key, version, deployment |
| `AzureSearchSettings` | Azure AI Search endpoint, key, index name |
| `DatabaseSettings` | SQLAlchemy connection URL, pool size |
| `AppSettings` | Composed settings (all groups + env name) |
| `get_settings()` | Singleton via `@lru_cache` |
| `KeyVaultManager` | Azure Key Vault client with `get_secret(name)` — falls back to env vars |
| `setup_logger(name)` | Rotating file handler → `logs/blackstores.log` |

### 3.2 Database — [backend/database/sql_client.py](file:///Users/baminipallavi/Desktop/projectt%20retail/blackstores-ai-platform/backend/database/sql_client.py)

| Method | Purpose |
|--------|---------|
| `DatabaseClient.__init__()` | Creates SQLAlchemy engine with `QueuePool` |
| `get_connection()` | Context manager returning a pooled connection |
| `execute_query(sql, params)` | Returns `list[dict]` |
| `execute_non_query(sql, params)` | INSERT/UPDATE/DELETE, returns affected count |
| `get_inventory_by_warehouse(wid)` | Current stock levels for a warehouse |
| `get_historical_sales(pid, wid, days)` | Daily sales for last N days |
| `get_low_stock_products(threshold)` | Products where `stock < reorder × threshold` |
| `log_anomaly(pid, wid, type, sev, desc)` | Writes to `analytics.anomaly_logs` |
| `save_forecast(...)` | Writes to `analytics.demand_forecasts` |
| `create_agent_session(user_type)` | Creates session, returns `session_id` |
| `close_session(session_id, summary)` | Archives session to DB |
| `health_check()` | Returns `True` if DB is reachable |

### 3.3 ML Pipeline

#### [backend/ml/train_forecast.py](file:///Users/baminipallavi/Desktop/projectt%20retail/blackstores-ai-platform/backend/ml/train_forecast.py)

| Function | Purpose |
|----------|---------|
| `train_all_models(db_client, days=90)` | Loops all product-warehouse pairs, trains Prophet with regressors (`is_weekend`, `is_month_end`, `rolling_7d_avg`, `rolling_14d_avg`), persists `.pkl` + `model_registry.json` |
| `_prepare_features(df)` | Adds engineered columns to the training dataframe |
| `_evaluate_model(model, test_df)` | Holdout eval: MAE and MAPE on last 7 days |
| `main()` | Entry point for `python -m backend.ml.train_forecast` |

#### [backend/ml/predict_forecast.py](file:///Users/baminipallavi/Desktop/projectt%20retail/blackstores-ai-platform/backend/ml/predict_forecast.py)

| Method | Purpose |
|--------|---------|
| `ForecastPredictor.__init__(registry_path)` | Loads `model_registry.json` |
| `predict(pid, wid, days=7)` | Returns `[{date, predicted_quantity, lower_bound, upper_bound, restock_flag}]` |
| `predict_batch(wid, days=7)` | All products in a warehouse |
| `get_restock_alerts(wid)` | Only products needing restock |

#### [backend/ml/anomaly_model.py](file:///Users/baminipallavi/Desktop/projectt%20retail/blackstores-ai-platform/backend/ml/anomaly_model.py)

| Method | Purpose |
|--------|---------|
| `AnomalyDetector.train(db_client)` | Trains IsolationForest on 60-day inventory movement features |
| `detect(pid, wid, current_data)` | Returns `{is_anomaly, score, anomaly_type, severity}` |
| `scan_warehouse(wid)` | Full scan, logs all anomalies to DB |
| `classify_severity(score)` | Static: `≤ -0.25 → CRITICAL`, `≤ -0.10 → MEDIUM`, else `LOW` |

### 3.4 RAG Pipeline

#### [backend/rag/embeddings.py](file:///Users/baminipallavi/Desktop/projectt%20retail/blackstores-ai-platform/backend/rag/embeddings.py)

| Method | Purpose |
|--------|---------|
| `EmbeddingClient.embed_text(text)` | Single embedding → 1536-dim vector |
| `embed_batch(texts)` | Batches of 16, 0.5s pause between |
| `chunk_document(text, 500, 50)` | Overlapping chunks with sentence-boundary awareness |
| `prepare_documents(raw_docs)` | Full pipeline: chunk → batch embed → index-ready dicts |

#### [backend/rag/search_client.py](file:///Users/baminipallavi/Desktop/projectt%20retail/blackstores-ai-platform/backend/rag/search_client.py)

| Method | Purpose |
|--------|---------|
| `AzureSearchClient.create_index_if_not_exists()` | HNSW vector index (1536 dims), 6 fields |
| `upsert_documents(docs)` | Batch upsert in groups of 100 |
| `search(query, top_k, category_filter)` | Hybrid vector + keyword search |
| `delete_document(doc_id)` | Remove by ID |

#### [backend/rag/seed_knowledge_base.py](file:///Users/baminipallavi/Desktop/projectt%20retail/blackstores-ai-platform/backend/rag/seed_knowledge_base.py)

15 documents: 3 return policy, 3 delivery zones/ETAs, 2 quality guarantees, 4 warehouse SOPs, 3 subscription/offers.

### 3.5 Agent Framework

#### [backend/agents/customer_agent.py](file:///Users/baminipallavi/Desktop/projectt%20retail/blackstores-ai-platform/backend/agents/customer_agent.py)

| Tool | API Call | Purpose |
|------|----------|---------|
| `product_search` | `POST /api/search/query` | RAG search for product/policy info |
| `check_availability` | DB query | Live stock check |
| `track_order` | DB query | Order status lookup |
| `human_handoff` | Sets `escalated=True` | Escalation trigger |

`respond(session_id, message, history)` → `{response, sources, escalated, tool_used}`

#### [backend/agents/inventory_agent.py](file:///Users/baminipallavi/Desktop/projectt%20retail/blackstores-ai-platform/backend/agents/inventory_agent.py)

| Tool | API Call | Purpose |
|------|----------|---------|
| `get_restock_alerts` | `GET /api/predict/restock-alerts` | Products needing restock |
| `get_forecast` | `GET /api/predict/forecast` | 7-day demand prediction |
| `get_warehouse_summary` | `GET /api/predict/summary` | Warehouse health overview |
| `search_admin_docs` | `POST /api/search/query` (admin) | SOP document retrieval |

`respond(session_id, message, warehouse_id, history)` → `{response, data, sources, tool_used}`

#### [backend/agents/anomaly_agent.py](file:///Users/baminipallavi/Desktop/projectt%20retail/blackstores-ai-platform/backend/agents/anomaly_agent.py)

No tools — direct LLM call. Takes raw anomaly data, generates structured report sorted CRITICAL → MEDIUM → LOW with root-cause analysis and action items.

| Method | Purpose |
|--------|---------|
| `generate_report(wid, raw_anomalies)` | LLM-generated severity-sorted report |
| `classify_severity(score)` | Score → CRITICAL/MEDIUM/LOW |

#### [backend/agents/orchestrator.py](file:///Users/baminipallavi/Desktop/projectt%20retail/blackstores-ai-platform/backend/agents/orchestrator.py)

| Method | Purpose |
|--------|---------|
| `route(session_id, user_type, message, wid, history)` | Main router — classifies intent, delegates to agent |
| `_classify_admin_intent(message)` | Keyword scoring: inventory vs anomaly tokens |
| `_route_customer(...)` | → `CustomerAssistantAgent.respond()` |
| `_route_inventory(...)` | → `InventoryAnalystAgent.respond()` |
| `_route_anomaly(...)` | Fetches live anomalies from DB → `AnomalyReportAgent.generate_report()` |

Session history: `dict[session_id] → list` (trimmed to last 10 messages).

---

## 4. API Endpoints — Complete Reference

### 4.1 Root & Health

| Endpoint | Method | Function | Response |
|----------|--------|----------|----------|
| `/` | GET | `root()` | `{status: "running", platform: "BlackStores"}` |
| `/health` | GET | `health_check()` | `{db_connected: bool, models_loaded: int}` |

### 4.2 Ingestion — `/api/ingest`

| Endpoint | Method | Function | Input | Response |
|----------|--------|----------|-------|----------|
| `/orders` | POST | `ingest_orders()` | List of order dicts | `{ingested, total_submitted}` |
| `/inventory` | POST | `ingest_inventory()` | List of inventory snapshots | `{updated, total_submitted}` |
| `/products` | POST | `ingest_products()` | List of product dicts | `{upserted, total_submitted}` |
| `/status` | GET | `ingest_status()` | — | `{last_ingest, counts}` |

### 4.3 Prediction — `/api/predict`

| Endpoint | Method | Function | Params | Response |
|----------|--------|----------|--------|----------|
| `/forecast` | GET | `get_forecast()` | `product_id, warehouse_id, days` | `{forecast: [{date, predicted_quantity, lower_bound, upper_bound, restock_flag}]}` |
| `/restock-alerts` | GET | `get_restock_alerts()` | `warehouse_id` | `{alerts: [{product_name, current_stock, reorder_point, predicted_demand_7d, urgency_level}]}` |
| `/anomalies` | GET | `get_anomalies()` | `warehouse_id` | `{anomalies: [{product_id, anomaly_type, severity, description}]}` |
| `/summary` | GET | `get_summary()` | `warehouse_id` | `{total_products, products_needing_restock, active_anomalies, avg_mape}` |

### 4.4 Search — `/api/search`

| Endpoint | Method | Function | Body / Params | Response |
|----------|--------|----------|---------------|----------|
| `/query` | POST | `search_query()` | `{query, search_type, top_k}` | `{results: [{content, source, category, score}]}` |
| `/health` | GET | `search_health()` | — | `{status, index_name}` |

### 4.5 Agent — `/api/agent`

| Endpoint | Method | Function | Body | Response |
|----------|--------|----------|------|----------|
| `/chat` | POST | `agent_chat()` | `{user_type, message, session_id?, warehouse_id?}` | `{session_id, response, agent_used, sources, escalated}` |
| `/session/{id}` | GET | `get_session()` | — | `{session_id, user_type, message_count, started_at, duration}` |
| `/session/{id}` | DELETE | `close_session()` | — | `{closed: true}` |
| `/escalate` | POST | `escalate_session()` | `{session_id, reason}` | `{escalated: true}` |

---

## 5. End-to-End Workflows

### Flow 1: Customer Asks "Do you have Amul Milk?"

```
Customer types message in Streamlit chat
        │
        ▼
[frontend/pages/customer_chat.py]
POST http://localhost:8000/api/agent/chat
  {user_type: "customer", message: "Do you have Amul Milk?"}
        │
        ▼
[backend/routers/agent.py] → agent_chat()
  • Creates session_id if new
  • Passes to AgentOrchestrator.route()
        │
        ▼
[backend/agents/orchestrator.py] → route()
  • user_type == "customer" → _route_customer()
  • Adds message to session history
        │
        ▼
[backend/agents/customer_agent.py] → respond()
  • LangChain ReAct loop starts
  • Agent decides to use "product_search" tool
        │
        ▼
[backend/routers/search.py] → search_query()
  • Embeds "Amul Milk" via EmbeddingClient.embed_text()
  • Azure AI Search runs hybrid search on knowledge index
  • Returns top 5 results with content + scores
        │
        ▼
[customer_agent.py] ReAct continues
  • Agent decides to also use "check_availability" tool
  • Queries DB: SELECT current_stock FROM inventory WHERE product matches
  • Receives: {product: "Amul Toned Milk 500ml", stock: 45, warehouse: "Madhapur"}
        │
        ▼
[customer_agent.py] Final LLM call
  • System prompt + history + RAG context + tool results → GPT-4o
  • Response: "Yes! Amul Toned Milk 500ml is available at ₹27.
              We have 45 units in stock. Delivery in 10-15 minutes."
        │
        ▼
[orchestrator.py] → Appends to session history, returns result
        │
        ▼
[routers/agent.py] → Returns JSON response
  {session_id: "abc-123", response: "Yes! Amul...",
   agent_used: "customer_agent", sources: ["BlackStores Product Catalog"]}
        │
        ▼
[frontend/pages/customer_chat.py]
  • Renders assistant chat_bubble with message
  • Shows collapsible "Sources used" section
```

### Flow 2: Admin Asks "What needs restocking at Madhapur?"

```
Admin types in dashboard chat or admin page
        │
        ▼
[frontend/pages/admin_dashboard.py]
POST http://localhost:8000/api/agent/chat
  {user_type: "admin", message: "What needs restocking?", warehouse_id: "1"}
        │
        ▼
[backend/agents/orchestrator.py] → route()
  • _classify_admin_intent("What needs restocking?")
  • "restocking" matches INVENTORY_KEYWORDS → intent = "inventory"
        │
        ▼
[backend/agents/inventory_agent.py] → respond()
  • ReAct loop → selects "get_restock_alerts" tool
        │
        ▼
[backend/routers/predict.py] → get_restock_alerts(warehouse_id=1)
  • ForecastPredictor.get_restock_alerts("1")
  • For each product: loads cached Prophet model → predict 7 days
  • Returns products where predicted_demand > current_stock
        │
        ▼
[inventory_agent.py] Final LLM call
  • Formats restock data into structured response
  • "3 products need restocking at Madhapur:
     🔴 HIGH: Amul Milk (stock: 8, needs: 45)
     🟡 MEDIUM: Bread (stock: 12, needs: 20)..."
        │
        ▼
[frontend/pages/admin_dashboard.py]
  • Renders in compact admin chat area
```

### Flow 3: Anomaly Detection → Report

```
Admin clicks "Run New Scan" on anomaly page
        │
        ▼
[frontend/pages/anomaly_alerts.py]
GET http://localhost:8000/api/predict/anomalies?warehouse_id=1
        │
        ▼
[backend/routers/predict.py] → get_anomalies()
  • AnomalyDetector.scan_warehouse("1")
  • Loads IsolationForest model trained on 60-day features
  • Features: daily_consumption, stock_change, days_since_restock
  • Scores each product → classify_severity()
  • Logs anomalies to analytics.anomaly_logs
  • Returns: [{product_id, anomaly_type, severity, description}]
        │
        ▼
[frontend/pages/anomaly_alerts.py]
  • Renders alert_badge for each anomaly (sorted CRITICAL first)
  • Shows summary strip: CRITICAL: 2 | MEDIUM: 3 | LOW: 1
        │
        ▼
Admin clicks "Generate AI Report"
        │
        ▼
POST http://localhost:8000/api/agent/chat
  {user_type: "admin", message: "Generate anomaly report for Madhapur"}
        │
        ▼
[orchestrator.py] → _classify_admin_intent → "anomaly"
  • _route_anomaly(): queries DB for unresolved anomalies
  • Passes raw data to AnomalyReportAgent.generate_report()
        │
        ▼
[backend/agents/anomaly_agent.py]
  • Formats anomaly data into structured prompt
  • GPT-4o generates: Executive Summary + per-alert analysis
    (what's happening, why, recommended action) + overall recs
        │
        ▼
[frontend/pages/anomaly_alerts.py]
  • Displays full report in dark bordered text block
  • "Copy Report" button at top-right
```

### Flow 4: Data Pipeline → ML Training → Prediction

```
Raw CSVs land in Azure Blob Storage (Bronze)
        │
        ▼
[data_engineering/databricks_notebooks/bronze_to_silver.py]
  • Mounts Blob via dbutils.secrets
  • Orders: parse dates, cast types, drop nulls
  • Inventory: dedup (latest per product-warehouse via Window)
  • Products: title-case categories, fill missing reorder_point
  • Adds audit columns → writes Silver Delta tables
        │
        ▼
[data_engineering/databricks_notebooks/silver_to_gold.py]
  • Computes daily_sales_aggregates (GROUP BY product, warehouse, date)
  • Rolling metrics: 7d/14d/30d avg via Window functions
  • Computes inventory_health: stock_coverage_days, days_to_expiry,
    health_status (HEALTHY/LOW/CRITICAL/EXPIRED)
  • Writes Gold Delta tables
        │
        ▼
[backend/ml/train_forecast.py] — python -m backend.ml.train_forecast
  • Reads Gold sales data via DatabaseClient
  • Per product-warehouse (min 14 days):
    Feature engineering → Prophet train → holdout eval (MAE/MAPE)
  • Saves: models/{pid}_{wid}.pkl + model_registry.json
        │
        ▼
[backend/ml/predict_forecast.py] — called by API
  • Lazy-loads model from registry on first request
  • Caches in memory for subsequent calls
  • predict(pid, wid, 7) → 7-day forecast with restock flags
        │
        ▼
[frontend/pages/inventory.py]
  • Fetches forecast via GET /api/predict/forecast
  • Renders bar chart (accent purple bars)
  • Shows total demand + peak day stats
```

---

## 6. Frontend Pages

| Page | File | Key Features |
|------|------|-------------|
| **Customer Chat** | [customer_chat.py](file:///Users/baminipallavi/Desktop/projectt%20retail/blackstores-ai-platform/frontend/pages/customer_chat.py) | Chat bubbles, typing indicator, escalation banner, Enter-to-send |
| **Admin Dashboard** | [admin_dashboard.py](file:///Users/baminipallavi/Desktop/projectt%20retail/blackstores-ai-platform/frontend/pages/admin_dashboard.py) | 4 metric cards, restock table, embedded admin chat, anomaly section |
| **Inventory** | [inventory.py](file:///Users/baminipallavi/Desktop/projectt%20retail/blackstores-ai-platform/frontend/pages/inventory.py) | Search + category filters, status pills, inline order form, forecast chart |
| **Anomaly Alerts** | [anomaly_alerts.py](file:///Users/baminipallavi/Desktop/projectt%20retail/blackstores-ai-platform/frontend/pages/anomaly_alerts.py) | Scan button, severity summary, resolve actions, AI report generation |

---

## 7. Testing — 33 Tests

| File | Tests | Coverage |
|------|-------|----------|
| [test_ingest.py](file:///Users/baminipallavi/Desktop/projectt%20retail/blackstores-ai-platform/backend/tests/test_ingest.py) | 8 | Valid/invalid orders, inventory snapshots, products, status |
| [test_predict.py](file:///Users/baminipallavi/Desktop/projectt%20retail/blackstores-ai-platform/backend/tests/test_predict.py) | 11 | Summary fields, restock, anomalies, ForecastPredictor.predict(), classify_severity() boundaries |
| [test_search.py](file:///Users/baminipallavi/Desktop/projectt%20retail/blackstores-ai-platform/backend/tests/test_search.py) | 5 | Valid/empty queries, admin type, health endpoint |
| [test_agent.py](file:///Users/baminipallavi/Desktop/projectt%20retail/blackstores-ai-platform/backend/tests/test_agent.py) | 9 | Customer/admin chat, session persistence, close, escalation |

All tests mock Azure OpenAI and Azure Search — no real API calls needed.

---

## 8. Deployment

| File | Purpose |
|------|---------|
| [Dockerfile](file:///Users/baminipallavi/Desktop/projectt%20retail/blackstores-ai-platform/deployment/Dockerfile) | `python:3.11-slim`, layer-cached pip install, health check, 2 uvicorn workers |
| [ci_cd.yml](file:///Users/baminipallavi/Desktop/projectt%20retail/blackstores-ai-platform/deployment/ci_cd.yml) | GitHub Actions: lint (flake8) → test (pytest) → Docker build → push to ACR → deploy to Azure Container Apps |

```bash
# Local
uvicorn backend.main:app --reload --port 8000
streamlit run frontend/app.py

# Docker
docker build -f deployment/Dockerfile -t blackstores-ai .
docker run -p 8000:8000 --env-file .env blackstores-ai

# Tests
pytest backend/tests/ -v --tb=short
```
