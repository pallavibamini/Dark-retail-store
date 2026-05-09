"""
BlackStores AI Platform — Anomaly Report Agent

LLM-powered agent that takes raw anomaly data and generates
prioritised, actionable reports for operations managers.
This agent does NOT use tools — it's a direct LLM call.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from langchain_openai import AzureChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage

from backend.config.settings import get_settings, setup_logger

logger = setup_logger("blackstores.agents.anomaly_agent")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = (
    "You are the BlackStores Anomaly Intelligence system. You analyze inventory "
    "anomaly data and generate clear, prioritized alert reports for operations "
    "managers. For each anomaly, explain what is happening, why it is likely "
    "occurring, and what action should be taken immediately. "
    "Always sort by severity: CRITICAL first, then MEDIUM, then LOW."
)

REPORT_PROMPT_TEMPLATE = (
    "Generate a structured anomaly report for Warehouse {warehouse_name} "
    "(ID: {warehouse_id}).\n\n"
    "Raw anomaly data:\n{anomaly_data}\n\n"
    "Format the report with:\n"
    "1. Executive Summary (1-2 sentences)\n"
    "2. CRITICAL alerts (if any)\n"
    "3. MEDIUM alerts (if any)\n"
    "4. LOW alerts (if any)\n"
    "For each alert include: What is happening, Why it is likely occurring, "
    "and Recommended immediate action.\n"
    "5. Overall Recommendations\n"
)

WAREHOUSE_NAMES = {
    "1": "Madhapur", "2": "Kondapur", "3": "Gachibowli",
    "4": "Kukatpally", "5": "Secunderabad",
}

# Severity thresholds (matching anomaly_model.py)
_CRITICAL_THRESHOLD = -0.25
_MEDIUM_THRESHOLD = -0.10


class AnomalyReportAgent:
    """
    Generates structured anomaly reports using Azure OpenAI.

    Takes raw anomaly detection results and produces human-readable,
    severity-sorted reports with root-cause analysis and action items.
    """

    def __init__(self, settings=None) -> None:
        self._settings = settings or get_settings()
        self._llm: Optional[AzureChatOpenAI] = None
        self._initialise()

    def _initialise(self) -> None:
        """Create the Azure OpenAI LLM client."""
        try:
            self._llm = AzureChatOpenAI(
                azure_endpoint=self._settings.azure_openai.endpoint,
                api_key=self._settings.azure_openai.api_key,
                api_version=self._settings.azure_openai.api_version,
                azure_deployment=self._settings.azure_openai.deployment,
                temperature=0.3,
                max_tokens=1500,
            )
            logger.info("AnomalyReportAgent initialised successfully.")
        except Exception as exc:
            logger.error("AnomalyReportAgent init failed: %s", exc)
            self._llm = None

    # ------------------------------------------------------------------ #
    #  Severity Classification                                             #
    # ------------------------------------------------------------------ #

    @staticmethod
    def classify_severity(anomaly_score: float) -> str:
        """
        Map an IsolationForest decision score to a severity label.

        Args:
            anomaly_score: Raw score from IsolationForest.decision_function().
                           More negative = more anomalous.

        Returns:
            'CRITICAL', 'MEDIUM', or 'LOW'.
        """
        if anomaly_score <= _CRITICAL_THRESHOLD:
            return "CRITICAL"
        if anomaly_score <= _MEDIUM_THRESHOLD:
            return "MEDIUM"
        return "LOW"

    # ------------------------------------------------------------------ #
    #  Report Generation                                                   #
    # ------------------------------------------------------------------ #

    def generate_report(
        self,
        warehouse_id: str,
        raw_anomalies: List[Dict[str, Any]],
    ) -> str:
        """
        Generate a structured anomaly report for a warehouse.

        Args:
            warehouse_id:  Target warehouse identifier.
            raw_anomalies: List of anomaly dicts from AnomalyDetector.

        Returns:
            Formatted report string.
        """
        start = time.perf_counter()
        wh_name = WAREHOUSE_NAMES.get(str(warehouse_id), f"Warehouse {warehouse_id}")

        if not raw_anomalies:
            logger.info("No anomalies to report for warehouse %s.", warehouse_id)
            return (
                f"✅ Anomaly Report — {wh_name}\n\n"
                "No anomalies detected. All inventory metrics are within "
                "normal operating ranges."
            )

        # Sort by severity: CRITICAL → MEDIUM → LOW
        severity_order = {"CRITICAL": 0, "MEDIUM": 1, "LOW": 2}
        sorted_anomalies = sorted(
            raw_anomalies,
            key=lambda a: severity_order.get(a.get("severity", "LOW"), 3),
        )

        # Format anomaly data for the LLM
        anomaly_lines = []
        for i, a in enumerate(sorted_anomalies, 1):
            anomaly_lines.append(
                f"Anomaly {i}:\n"
                f"  Product ID: {a.get('product_id', 'N/A')}\n"
                f"  Product Name: {a.get('product_name', 'Unknown')}\n"
                f"  Type: {a.get('anomaly_type', 'UNKNOWN')}\n"
                f"  Severity: {a.get('severity', 'LOW')}\n"
                f"  Score: {a.get('score', 0.0)}\n"
                f"  Description: {a.get('description', '')}"
            )

        anomaly_data = "\n\n".join(anomaly_lines)

        # Fallback if LLM unavailable
        if self._llm is None:
            logger.warning("LLM not available — returning raw data report.")
            return self._fallback_report(wh_name, sorted_anomalies)

        try:
            user_prompt = REPORT_PROMPT_TEMPLATE.format(
                warehouse_name=wh_name,
                warehouse_id=warehouse_id,
                anomaly_data=anomaly_data,
            )

            messages = [
                SystemMessage(content=SYSTEM_PROMPT),
                HumanMessage(content=user_prompt),
            ]

            response = self._llm.invoke(messages)
            report = response.content

            elapsed = round((time.perf_counter() - start) * 1000, 2)
            logger.info(
                "Anomaly report generated — warehouse=%s anomalies=%d (%.2f ms)",
                warehouse_id, len(raw_anomalies), elapsed,
            )

            return report

        except Exception as exc:
            logger.error("Report generation failed: %s", exc)
            return self._fallback_report(wh_name, sorted_anomalies)

    @staticmethod
    def _fallback_report(
        warehouse_name: str, anomalies: List[Dict[str, Any]]
    ) -> str:
        """Generate a basic text report when the LLM is unavailable."""
        lines = [
            f"⚠️ Anomaly Report — {warehouse_name}",
            f"Total Anomalies Detected: {len(anomalies)}\n",
        ]

        for a in anomalies:
            severity = a.get("severity", "LOW")
            icon = {"CRITICAL": "🔴", "MEDIUM": "🟡", "LOW": "🔵"}.get(severity, "⚪")
            lines.append(
                f"{icon} [{severity}] {a.get('anomaly_type', 'UNKNOWN')} — "
                f"Product: {a.get('product_name', a.get('product_id', '?'))}\n"
                f"   {a.get('description', 'No description available.')}\n"
            )

        lines.append(
            "\nRecommendation: Review CRITICAL items immediately and "
            "investigate root causes."
        )

        return "\n".join(lines)
