# 🏪 BlackStores AI Platform

> AI-powered dark store operations platform with demand forecasting, anomaly detection, and multi-agent customer/admin support — built on Azure OpenAI, FastAPI, and Streamlit.

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    Streamlit Frontend                     │
│  Customer Chat │ Admin Dashboard │ Inventory │ Anomalies  │
└────────────────────────┬────────────────────────────────┘
                         │ HTTP
┌────────────────────────▼────────────────────────────────┐
│                     FastAPI Backend                       │
│  /api/ingest  │  /api/predict  │  /api/search  │ /api/agent│
├──────────┬────┴──────┬─────────┴───────┬────────────────┤
│  Prophet │ IsoForest │  Azure AI Search │ LangChain Agents│
│ Forecast │ Anomaly   │  RAG Pipeline    │ Orchestrator    │
├──────────┴───────────┴─────────────────┴────────────────┤
│                SQL Database (PostgreSQL)                  │
│              retail schema │ analytics schema             │
└─────────────────────────────────────────────────────────┘
```
---

## Quick Start

### 1. Clone & setup

```bash
git clone <repo-url>
cd blackstores-ai-platform
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env with your Azure OpenAI, Azure Search, and DB credentials
```

### 3. Run the backend

```bash
uvicorn backend.main:app --reload --port 8000
```

### 4. Run the frontend

```bash
streamlit run frontend/app.py
```

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/ingest/orders` | Ingest order records with validation |
| `GET` | `/api/predict/forecast` | 7-day demand forecast per product |
| `POST` | `/api/search/query` | RAG-powered hybrid search (vector + keyword) |
| `POST` | `/api/agent/chat` | Multi-agent chat (customer or admin) |

Full API docs available at `http://localhost:8000/docs` (Swagger UI).

---

## Running Tests

```bash
pytest backend/tests/ -v --tb=short
```

Lint check:

```bash
flake8 backend/ --max-line-length=100
```

---

## Deployment

### Docker

```bash
docker build -f deployment/Dockerfile -t blackstores-ai .
docker run -p 8000:8000 --env-file .env blackstores-ai
```

### CI/CD (GitHub Actions)

The pipeline in `deployment/ci_cd.yml` runs on every push to `main`:

1. **Test** — installs deps, runs flake8 + pytest
2. **Build** — builds Docker image, pushes to Azure Container Registry
3. **Deploy** — updates Azure Container App with the new image

Required GitHub Secrets:

| Secret | Description |
|--------|-------------|
| `ACR_LOGIN_SERVER` | Azure Container Registry URL |
| `ACR_USERNAME` / `ACR_PASSWORD` | ACR credentials |
| `AZURE_CREDENTIALS` | Service principal JSON for `az login` |
| `AZURE_RESOURCE_GROUP` | Target resource group |
| `AZURE_OPENAI_*` | OpenAI endpoint, key, deployment, version |
| `AZURE_SEARCH_*` | Azure AI Search endpoint, key, index name |
| `DATABASE_URL` | Production database connection string |

---

## Tech Stack

| Layer | Technology |
|-------|------------|
| Backend | FastAPI, SQLAlchemy, Pydantic |
| ML | Prophet, scikit-learn (IsolationForest) |
| AI Agents | LangChain, Azure OpenAI GPT-4o |
| Search/RAG | Azure AI Search, text-embedding-3-small |
| Frontend | Streamlit |
| Deployment | Docker, Azure Container Apps, GitHub Actions |

---

## License

Internal project — BlackStores © 2026
