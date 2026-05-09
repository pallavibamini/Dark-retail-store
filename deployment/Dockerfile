# --- Base Image ---
FROM --platform=linux/amd64 python:3.11-slim

# --- Metadata ---
LABEL maintainer="BlackStores Engineering Team"
LABEL description="BlackStores AI Platform — FastAPI + Streamlit"

# --- Environment ---
ENV ENV=production \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# --- Install system dependencies + ODBC driver for Azure SQL ---
RUN apt-get update && apt-get install -y \
    curl \
    gnupg2 \
    apt-transport-https \
    ca-certificates \
    unixodbc-dev \
    && curl -fsSL https://packages.microsoft.com/keys/microsoft.asc \
       | gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg \
    && echo "deb [arch=amd64 signed-by=/usr/share/keyrings/microsoft-prod.gpg] https://packages.microsoft.com/debian/12/prod bookworm main" \
       > /etc/apt/sources.list.d/mssql-release.list \
    && apt-get update \
    && ACCEPT_EULA=Y apt-get install -y msodbcsql18 \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# --- Working directory ---
WORKDIR /app

# --- Dependencies (cached layer) ---
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# --- Application code ---
COPY backend/ /app/backend
COPY frontend/ /app/frontend

# --- Copy trained ML models ---
COPY backend/ml/models/ /app/backend/ml/models/

# --- Startup script ---
COPY deployment/start.sh /app/start.sh
RUN chmod +x /app/start.sh

# --- Create required dirs ---
RUN mkdir -p /app/logs

# --- Expose ports (backend + frontend) ---
EXPOSE 8000 8501

# --- Health check (frontend) ---
HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
    CMD curl -sf http://localhost:8501/_stcore/health || exit 1

# --- Entrypoint ---
CMD ["/app/start.sh"]