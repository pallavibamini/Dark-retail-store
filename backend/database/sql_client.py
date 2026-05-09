"""
BlackStores AI Platform — SQL Database Client

Provides a DatabaseClient class backed by SQLAlchemy with connection
pooling, structured query helpers for inventory/sales/anomaly/forecast
operations, and full logging via the centralized logger.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.pool import QueuePool

from backend.config.settings import get_settings, setup_logger

logger = setup_logger("blackstores.database")


class DatabaseClient:
    """
    Central database client for the BlackStores platform.

    Uses SQLAlchemy core with connection pooling. All secrets are
    loaded from settings (never hardcoded).
    """

    def __init__(self, connection_string: Optional[str] = None) -> None:
        self._connection_string = (
            connection_string or get_settings().database.sql_connection_string
        )
        self._engine: Optional[Engine] = None

    # ------------------------------------------------------------------ #
    #  Engine & Connection Management                                      #
    # ------------------------------------------------------------------ #

    def _get_engine(self) -> Engine:
        """Lazily create and return the SQLAlchemy engine."""
        if self._engine is None:
            try:
                conn_str = self._connection_string
                if conn_str.startswith("sqlite"):
                    from sqlalchemy.pool import StaticPool
                    self._engine = create_engine(
                        conn_str,
                        poolclass=StaticPool,
                        connect_args={"check_same_thread": False},
                    )
                else:
                    self._engine = create_engine(
                        conn_str,
                        poolclass=QueuePool,
                        pool_size=10,
                        max_overflow=20,
                        pool_timeout=30,
                        pool_recycle=1800,
                        pool_pre_ping=True,
                    )
                logger.info("SQLAlchemy engine created successfully.")
            except Exception as exc:
                logger.error("Failed to create SQLAlchemy engine: %s", exc)
                raise
        return self._engine

    @contextmanager
    def get_connection(self):
        """
        Context manager that yields a raw DBAPI connection.

        Usage::

            with db.get_connection() as conn:
                result = conn.execute(text("SELECT 1"))
        """
        engine = self._get_engine()
        conn = None
        try:
            conn = engine.connect()
            logger.debug("Database connection acquired.")
            yield conn
            conn.commit()
        except Exception as exc:
            if conn is not None:
                conn.rollback()
            logger.error("Database connection error: %s", exc)
            raise
        finally:
            if conn is not None:
                conn.close()
                logger.debug("Database connection released.")

    def health_check(self) -> bool:
        """Return True if the database is reachable."""
        try:
            with self.get_connection() as conn:
                conn.execute(text("SELECT 1"))
            logger.info("Database health check passed.")
            return True
        except Exception as exc:
            logger.error("Database health check failed: %s", exc)
            return False

    # ------------------------------------------------------------------ #
    #  Generic Query Helpers                                               #
    # ------------------------------------------------------------------ #

    def execute_query(
        self, sql: str, params: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Execute a SELECT query and return results as a list of dicts.

        Args:
            sql:    SQL string (use :param for bound parameters).
            params: Dict of parameter values.

        Returns:
            List of row dicts.
        """
        try:
            with self.get_connection() as conn:
                result = conn.execute(text(sql), params or {})
                rows = [dict(row._mapping) for row in result]
                logger.info(
                    "Query executed successfully — %d row(s) returned.", len(rows)
                )
                return rows
        except Exception as exc:
            logger.error("execute_query failed: %s | SQL: %s", exc, sql)
            return []

    def execute_non_query(
        self, sql: str, params: Optional[Dict[str, Any]] = None
    ) -> int:
        """
        Execute an INSERT / UPDATE / DELETE statement.

        Returns:
            Number of rows affected.
        """
        try:
            with self.get_connection() as conn:
                result = conn.execute(text(sql), params or {})
                rowcount = result.rowcount
                logger.info(
                    "Non-query executed successfully — %d row(s) affected.", rowcount
                )
                return rowcount
        except Exception as exc:
            logger.error("execute_non_query failed: %s | SQL: %s", exc, sql)
            return 0

    # ------------------------------------------------------------------ #
    #  Inventory Queries                                                   #
    # ------------------------------------------------------------------ #

    def get_inventory_by_warehouse(self, warehouse_id: int) -> List[Dict[str, Any]]:
        """Return current stock levels for all products in a warehouse."""
        sql = """
            SELECT i.inventory_id, i.product_id, p.name AS product_name,
                   p.category, i.current_stock, i.expiry_date, i.batch_number,
                   p.reorder_point, i.last_updated
            FROM retail.inventory i
            JOIN retail.products p ON i.product_id = p.product_id
            WHERE i.warehouse_id = :warehouse_id
            ORDER BY p.category, p.name
        """
        try:
            rows = self.execute_query(sql, {"warehouse_id": warehouse_id})
            logger.info(
                "Fetched inventory for warehouse %d — %d item(s).",
                warehouse_id,
                len(rows),
            )
            return rows
        except Exception as exc:
            logger.error(
                "get_inventory_by_warehouse failed (warehouse=%d): %s",
                warehouse_id,
                exc,
            )
            return []

    def get_historical_sales(
        self, product_id: int, warehouse_id: int, days: int = 30
    ) -> List[Dict[str, Any]]:
        """Return daily aggregated sales for a product at a warehouse."""
        start_date = (datetime.utcnow() - timedelta(days=days)).strftime("%Y-%m-%d")
        sql = """
            SELECT CAST(o.order_date AS DATE) AS sale_date,
                   SUM(oi.quantity) AS total_quantity,
                   SUM(oi.subtotal) AS total_revenue
            FROM retail.order_items oi
            JOIN retail.orders o ON oi.order_id = o.order_id
            WHERE oi.product_id = :product_id
              AND o.warehouse_id = :warehouse_id
              AND o.order_date >= :start_date
            GROUP BY CAST(o.order_date AS DATE)
            ORDER BY sale_date
        """
        try:
            rows = self.execute_query(
                sql,
                {
                    "product_id": product_id,
                    "warehouse_id": warehouse_id,
                    "start_date": start_date,
                },
            )
            logger.info(
                "Fetched %d day(s) of sales for product %d @ warehouse %d.",
                len(rows),
                product_id,
                warehouse_id,
            )
            return rows
        except Exception as exc:
            logger.error(
                "get_historical_sales failed (product=%d, warehouse=%d): %s",
                product_id,
                warehouse_id,
                exc,
            )
            return []

    def get_low_stock_products(
        self, threshold_multiplier: float = 1.5
    ) -> List[Dict[str, Any]]:
        """
        Return products whose current stock is below
        reorder_point × threshold_multiplier.
        """
        sql = """
            SELECT i.inventory_id, i.product_id, p.name AS product_name,
                   p.category, w.name AS warehouse_name,
                   i.current_stock, p.reorder_point,
                   (p.reorder_point * :multiplier) AS threshold
            FROM retail.inventory i
            JOIN retail.products p ON i.product_id = p.product_id
            JOIN retail.warehouses w ON i.warehouse_id = w.warehouse_id
            WHERE i.current_stock < (p.reorder_point * :multiplier)
            ORDER BY i.current_stock ASC
        """
        try:
            rows = self.execute_query(sql, {"multiplier": threshold_multiplier})
            logger.info("Found %d low-stock product(s) (×%.1f).", len(rows), threshold_multiplier)
            return rows
        except Exception as exc:
            logger.error("get_low_stock_products failed: %s", exc)
            return []

    # ------------------------------------------------------------------ #
    #  Analytics Write Operations                                          #
    # ------------------------------------------------------------------ #

    def log_anomaly(
        self,
        product_id: int,
        warehouse_id: int,
        anomaly_type: str,
        severity: str,
        description: str,
    ) -> int:
        """Insert a new anomaly log and return the anomaly_id."""
        sql = """
            INSERT INTO analytics.anomaly_logs
                (product_id, warehouse_id, anomaly_type, severity, description)
            OUTPUT INSERTED.anomaly_id
            VALUES (:product_id, :warehouse_id, :anomaly_type, :severity, :description)
        """
        try:
            with self.get_connection() as conn:
                result = conn.execute(
                    text(sql),
                    {
                        "product_id": product_id,
                        "warehouse_id": warehouse_id,
                        "anomaly_type": anomaly_type,
                        "severity": severity,
                        "description": description,
                    },
                )
                row = result.fetchone()
                anomaly_id = row[0] if row else 0
                logger.info(
                    "Anomaly logged — id=%d type=%s severity=%s",
                    anomaly_id,
                    anomaly_type,
                    severity,
                )
                return anomaly_id
        except Exception as exc:
            logger.error("log_anomaly failed: %s", exc)
            return 0

    def save_forecast(
        self,
        product_id: int,
        warehouse_id: int,
        forecast_date: str,
        predicted_qty: int,
        lower_bound: int,
        upper_bound: int,
        model_version: str = "v1.0",
    ) -> int:
        """Insert a demand forecast record and return forecast_id."""
        sql = """
            INSERT INTO analytics.demand_forecasts
                (product_id, warehouse_id, forecast_date,
                 predicted_quantity, lower_bound, upper_bound, model_version)
            OUTPUT INSERTED.forecast_id
            VALUES (:product_id, :warehouse_id, :forecast_date,
                    :predicted_qty, :lower_bound, :upper_bound, :model_version)
        """
        try:
            with self.get_connection() as conn:
                result = conn.execute(
                    text(sql),
                    {
                        "product_id": product_id,
                        "warehouse_id": warehouse_id,
                        "forecast_date": forecast_date,
                        "predicted_qty": predicted_qty,
                        "lower_bound": lower_bound,
                        "upper_bound": upper_bound,
                        "model_version": model_version,
                    },
                )
                row = result.fetchone()
                forecast_id = row[0] if row else 0
                logger.info(
                    "Forecast saved — id=%d product=%d warehouse=%d date=%s",
                    forecast_id,
                    product_id,
                    warehouse_id,
                    forecast_date,
                )
                return forecast_id
        except Exception as exc:
            logger.error("save_forecast failed: %s", exc)
            return 0

    # ------------------------------------------------------------------ #
    #  Agent Session Management                                            #
    # ------------------------------------------------------------------ #

    def create_agent_session(self, user_type: str) -> int:
        """Create a new agent session and return the session_id."""
        sql = """
            INSERT INTO analytics.agent_sessions (user_type)
            OUTPUT INSERTED.session_id
            VALUES (:user_type)
        """
        try:
            with self.get_connection() as conn:
                result = conn.execute(text(sql), {"user_type": user_type})
                row = result.fetchone()
                session_id = row[0] if row else 0
                logger.info(
                    "Agent session created — id=%d user_type=%s",
                    session_id,
                    user_type,
                )
                return session_id
        except Exception as exc:
            logger.error("create_agent_session failed: %s", exc)
            return 0

    def close_session(
        self, session_id: int, total_messages: int, escalated: bool
    ) -> bool:
        """Close an agent session with summary stats."""
        sql = """
            UPDATE analytics.agent_sessions
            SET ended_at = GETDATE(),
                total_messages = :total_messages,
                escalated = :escalated
            WHERE session_id = :session_id
        """
        try:
            affected = self.execute_non_query(
                sql,
                {
                    "session_id": session_id,
                    "total_messages": total_messages,
                    "escalated": 1 if escalated else 0,
                },
            )
            if affected:
                logger.info(
                    "Session %d closed — messages=%d escalated=%s",
                    session_id,
                    total_messages,
                    escalated,
                )
                return True
            logger.warning("Session %d not found for closing.", session_id)
            return False
        except Exception as exc:
            logger.error("close_session failed (session=%d): %s", session_id, exc)
            return False
