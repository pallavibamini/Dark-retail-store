# BlackStores AI Platform — Architecture Document

BlackStores is an AI-powered dark store operations platform designed for 10-minute grocery delivery across Hyderabad. It combines demand forecasting, real-time anomaly detection, and multi-agent conversational AI to help both customers and warehouse managers make faster, data-driven decisions. The platform runs on Azure cloud services, uses a FastAPI backend, Prophet + IsolationForest ML models, LangChain-based agents backed by Azure OpenAI, and a Streamlit frontend.

---

## System Architecture

### Presentation Layer
The Streamlit frontend provides four distinct views: a customer-facing chat assistant, an admin dashboard with live metrics, an inventory overview with forecast charts, and an anomaly intelligence console. All pages share a unified dark design system with glassmorphism cards, severity-coded badges, and responsive layouts. The frontend communicates with the backend exclusively via REST API calls.

### Application Layer
FastAPI serves as the central API gateway, exposing four router groups: `/api/ingest` for data ingestion, `/api/predict` for ML inference, `/api/search` for RAG-powered knowledge retrieval, and `/api/agent` for multi-agent chat orchestration. The application layer handles request validation (Pydantic models), session management, CORS middleware, structured error responses, and request logging. SQLAlchemy provides connection-pooled database access.

### Intelligence Layer
Three specialised agents — CustomerAssistantAgent, InventoryAnalystAgent, and AnomalyReportAgent — are orchestrated by a central AgentOrchestrator that routes messages based on user type and intent keywords. The customer and inventory agents use LangChain's ReAct pattern with tool calling, while the anomaly agent is a direct LLM call for structured report generation. RAG retrieval is powered by Azure AI Search with hybrid (vector + keyword) search over a knowledge base of 15 curated documents. Prophet handles time-series demand forecasting, and IsolationForest detects inventory anomalies.

### Data & Cloud Layer
Raw transactional data flows through a Databricks Medallion architecture (Bronze → Silver → Gold) using PySpark and Delta Lake. Azure Blob Storage hosts raw CSVs, while Gold-layer Delta tables feed the ML training pipeline. Azure Key Vault manages secrets, Azure Container Registry stores Docker images, and Azure Container Apps hosts the production deployment. GitHub Actions provides CI/CD with automated testing and deployment.

---

## Component Inventory

| Component | Technology | Purpose |
|-----------|------------|---------|
| Backend API | FastAPI 0.104+ | REST API gateway with async support |
| Database ORM | SQLAlchemy | Connection pooling and query execution |
| Validation | Pydantic | Request/response model validation |
| Demand Forecasting | Prophet | Time-series prediction per product-warehouse |
| Anomaly Detection | scikit-learn (IsolationForest) | Inventory movement anomaly scoring |
| Agent Framework | LangChain | ReAct agent orchestration with tool calling |
| LLM | Azure OpenAI GPT-4o | Natural language understanding and generation |
| Embeddings | Azure OpenAI text-embedding-3-small | 1536-dim vector embeddings for RAG |
| Vector Search | Azure AI Search | Hybrid vector + keyword search index |
| Data Pipeline | PySpark + Delta Lake | Medallion architecture ETL on Databricks |
| Cloud Storage | Azure Blob Storage | Bronze/Silver/Gold data lake layers |
| Secrets | Azure Key Vault | Credential management with managed identity |
| Containerisation | Docker | Application packaging for deployment |
| CI/CD | GitHub Actions | Automated lint, test, build, and deploy |
| Hosting | Azure Container Apps | Serverless container hosting |
| Frontend | Streamlit | Interactive dashboard and chat UI |

---

## Data Flow: Customer Query

1. Customer types a message in the Streamlit chat interface.
2. Frontend sends `POST /api/agent/chat` with `user_type=customer`, message text, and session ID.
3. Agent router validates the request and forwards to `AgentOrchestrator.route()`.
4. Orchestrator identifies user type as "customer" and delegates to `CustomerAssistantAgent`.
5. The agent evaluates the message using LangChain's ReAct loop and selects appropriate tools.
6. If product information is needed, the `product_search` tool calls `POST /api/search/query`.
7. The search router embeds the query using Azure OpenAI text-embedding-3-small.
8. Azure AI Search runs hybrid retrieval (vector similarity + BM25 keyword) over the knowledge base.
9. Top-K results are returned as context to the agent's prompt.
10. The agent constructs a final prompt (system prompt + conversation history + RAG context) and calls Azure OpenAI GPT-4o.
11. The LLM response is returned through the orchestrator, which appends it to session history.
12. The API returns the response with `session_id`, `sources`, and `escalated` flag.
13. The frontend renders the response as an assistant chat bubble with optional source citations.

## Data Flow: Inventory Forecast

1. Raw order and inventory CSVs land in Azure Blob Storage (Bronze layer).
2. Databricks `bronze_to_silver.py` reads CSVs, cleans data (type casting, dedup, null handling), writes Silver Delta tables.
3. Databricks `silver_to_gold.py` computes daily sales aggregates and rolling metrics (7d/14d/30d), writes Gold Delta tables.
4. `train_forecast.py` reads Gold-layer sales data via `DatabaseClient.get_historical_sales()`.
5. For each product-warehouse pair with ≥14 days of data, Prophet trains a model with regressors (is_weekend, is_month_end, rolling averages).
6. Models are persisted as pickle files; metadata (MAE, MAPE, timestamps) is saved to `model_registry.json`.
7. `GET /api/predict/forecast` loads the trained model via `ForecastPredictor` (lazy, cached) and generates a 7-day prediction.
8. Predictions include `restock_flag = True` when `predicted_quantity > current_stock`.
9. The admin dashboard fetches forecasts and renders them as bar charts with peak-day stats.

---

## Security Architecture

| Concern | Implementation |
|---------|---------------|
| **Secrets Management** | Azure Key Vault with `DefaultAzureCredential`; falls back to `.env` for local dev |
| **API Keys** | Never hardcoded; loaded via Pydantic `BaseSettings` from environment |
| **CORS** | Middleware configured per environment; permissive in dev, restricted in production |
| **Environment Isolation** | Separate `.env` files for dev/staging/production; `ENV` variable controls behaviour |
| **Container Security** | Non-root user in Docker; health checks enabled; no secrets in image layers |
| **CI/CD Secrets** | GitHub Actions encrypted secrets for ACR credentials and Azure service principal |

---

## Agent Design

### CustomerAssistantAgent
Handles customer-facing queries about product availability, delivery tracking, returns, and orders. Uses four tools: `product_search` (RAG), `check_availability` (live inventory), `track_order` (order status), and `human_handoff` (escalation). The system prompt enforces brevity (≤3 sentences), prohibits fabricating prices/stock levels, and requires source citation.

### InventoryAnalystAgent
Serves warehouse managers with demand forecasts, restock alerts, and operational insights. Uses four tools: `get_restock_alerts`, `get_forecast`, `get_warehouse_summary`, and `search_admin_docs` (SOP retrieval). The system prompt mandates structured data presentation, CRITICAL-first alert ordering, and actionable next steps.

### AnomalyReportAgent
Does not use tools — takes raw anomaly detection output and generates structured natural-language reports. Produces executive summaries followed by severity-sorted alert breakdowns with root-cause hypotheses and recommended actions. Falls back to a template-based text report when the LLM is unavailable.

### AgentOrchestrator
Central coordinator that classifies admin intent via keyword scoring (inventory vs anomaly keyword sets), routes to the appropriate agent, and maintains per-session conversation history (capped at 10 messages). All agents are lazily initialised on first use.

---

## API Reference

| Endpoint | Method | Description | Response |
|----------|--------|-------------|----------|
| `/` | GET | Platform status | `{status, platform}` |
| `/health` | GET | DB + model health check | `{db_connected, models_loaded}` |
| `/api/ingest/orders` | POST | Ingest order records | `{ingested, total_submitted}` |
| `/api/ingest/inventory` | POST | Upsert inventory snapshots | `{updated, total_submitted}` |
| `/api/ingest/products` | POST | Upsert product master data | `{upserted, total_submitted}` |
| `/api/ingest/status` | GET | Ingestion pipeline status | `{last_ingest, counts}` |
| `/api/predict/forecast` | GET | 7-day demand forecast | `{forecast: [{date, predicted_quantity, ...}]}` |
| `/api/predict/restock-alerts` | GET | Products needing restock | `{alerts: [{product, urgency, ...}]}` |
| `/api/predict/anomalies` | GET | Anomaly scan results | `{anomalies: [{type, severity, ...}]}` |
| `/api/predict/summary` | GET | Warehouse health summary | `{total_products, restock_alerts, ...}` |
| `/api/search/query` | POST | RAG hybrid search | `{results: [{content, source, score}]}` |
| `/api/search/health` | GET | Search service status | `{status, index_name}` |
| `/api/agent/chat` | POST | Multi-agent chat | `{session_id, response, agent_used, sources}` |
| `/api/agent/session/{id}` | GET | Session metadata | `{user_type, message_count, duration}` |
| `/api/agent/session/{id}` | DELETE | Close session | `{closed: true}` |
| `/api/agent/escalate` | POST | Escalate to human | `{escalated: true}` |
