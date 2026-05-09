"""
BlackStores AI Platform — FastAPI Application Entry Point

Initialises middleware, routers, startup/shutdown hooks, health
checks, and a global exception handler.
"""

from __future__ import annotations

import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.config.settings import setup_logger
from backend.database.sql_client import DatabaseClient
from backend.ml.predict_forecast import ForecastPredictor

logger = setup_logger("blackstores.main")

# ---------------------------------------------------------------------------
# Shared application state (populated on startup)
# ---------------------------------------------------------------------------
app_state: Dict[str, Any] = {
    "db": None,
    "predictor": None,
    "started_at": None,
}


# ---------------------------------------------------------------------------
# Lifespan (startup / shutdown)
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(application: FastAPI):
    # ---- Startup ----
    logger.info("BlackStores platform starting up...")

    try:
        db = DatabaseClient()
        db.health_check()
        app_state["db"] = db
        logger.info("Database client initialised.")
    except Exception as exc:
        logger.error("Database init failed: %s", exc)

    try:
        predictor = ForecastPredictor(db_client=app_state["db"])
        app_state["predictor"] = predictor
        logger.info("Model registry loaded.")
    except Exception as exc:
        logger.warning("Model registry load failed: %s", exc)

    app_state["started_at"] = datetime.now(timezone.utc).isoformat()
    logger.info("BlackStores platform started.")

    yield

    # ---- Shutdown ----
    logger.info("BlackStores platform shutting down...")
    app_state["db"] = None
    app_state["predictor"] = None
    logger.info("BlackStores platform stopped.")


# ---------------------------------------------------------------------------
# FastAPI App
# ---------------------------------------------------------------------------
app = FastAPI(
    title="BlackStores AI Platform",
    description=(
        "Dark-store retail AI platform for demand forecasting, "
        "anomaly detection, and intelligent customer support."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# CORS — allow all origins for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Request Logging Middleware
# ---------------------------------------------------------------------------
@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
    logger.info(
        "%s %s — %d (%.2f ms)",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
    )
    return response


# ---------------------------------------------------------------------------
# Global Exception Handler
# ---------------------------------------------------------------------------
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled error on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=500,
        content={
            "error": type(exc).__name__,
            "detail": "An internal server error occurred. Please try again later.",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )


# ---------------------------------------------------------------------------
# Core Endpoints
# ---------------------------------------------------------------------------
@app.get("/")
def root():
    """Platform status check."""
    return {"status": "running", "platform": "BlackStores"}


@app.get("/health")
def health_check():
    """Detailed health check with DB and model status."""
    db: DatabaseClient | None = app_state.get("db")
    predictor: ForecastPredictor | None = app_state.get("predictor")

    db_ok = False
    if db:
        try:
            db_ok = db.health_check()
        except Exception:
            db_ok = False

    model_count = len(predictor._registry) if predictor else 0

    return {
        "status": "healthy" if db_ok else "degraded",
        "database_connected": db_ok,
        "models_loaded": model_count,
        "started_at": app_state.get("started_at"),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


# ---------------------------------------------------------------------------
# Router Registration
# ---------------------------------------------------------------------------
from backend.routers import ingest, predict, search, agent  # noqa: E402

app.include_router(ingest.router, prefix="/api/ingest", tags=["Ingestion"])
app.include_router(predict.router, prefix="/api/predict", tags=["Prediction"])
app.include_router(search.router, prefix="/api/search", tags=["Search"])
app.include_router(agent.router, prefix="/api/agent", tags=["Agent"])
