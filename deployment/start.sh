#!/bin/bash
# BlackStores AI Platform — Combined startup
# Runs FastAPI backend (port 8000) + Streamlit frontend (port 8501)
# Azure Container Apps ingress targets port 8501 (frontend)

set -e

echo "=== BlackStores AI Platform — Starting ==="
echo "ENV: ${ENV:-production}"

# Start FastAPI backend in background
echo "[1/2] Starting FastAPI backend on port 8000..."
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --workers 2 &
BACKEND_PID=$!

# Wait for backend to be ready
echo "Waiting for backend..."
for i in $(seq 1 30); do
    if curl -sf http://localhost:8000/health > /dev/null 2>&1; then
        echo "Backend is ready!"
        break
    fi
    sleep 1
done

# Start Streamlit frontend in foreground
echo "[2/2] Starting Streamlit frontend on port 8501..."
export BACKEND_URL="http://localhost:8000"
streamlit run frontend/app.py \
    --server.port 8501 \
    --server.address 0.0.0.0 \
    --server.headless true \
    --server.enableCORS false \
    --server.enableXsrfProtection false \
    --browser.gatherUsageStats false &
FRONTEND_PID=$!

echo "=== Both services running ==="
echo "  Backend:  http://localhost:8000"
echo "  Frontend: http://localhost:8501"

# Wait for either process to exit
wait -n $BACKEND_PID $FRONTEND_PID
EXIT_CODE=$?

echo "A process exited with code $EXIT_CODE, shutting down..."
kill $BACKEND_PID $FRONTEND_PID 2>/dev/null || true
exit $EXIT_CODE
