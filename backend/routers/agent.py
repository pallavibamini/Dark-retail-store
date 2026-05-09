"""
BlackStores AI Platform — Agent Router

Endpoints for multi-agent chat, session management, and escalation.
Routes messages through the orchestrator with in-memory session
history (last 10 messages) and 30-second timeout handling.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, HTTPException, Path as PathParam
from pydantic import BaseModel, Field

from backend.config.settings import setup_logger

logger = setup_logger("blackstores.routers.agent")
router = APIRouter()

AGENT_TIMEOUT_SECONDS = 30
MAX_HISTORY_MESSAGES = 10


# ---------------------------------------------------------------------------
# Pydantic Models
# ---------------------------------------------------------------------------

class APIResponse(BaseModel):
    success: bool
    data: Any = None
    message: str = ""


class ChatRequest(BaseModel):
    session_id: Optional[str] = None
    user_type: Literal["customer", "admin"] = "customer"
    message: str = Field(..., min_length=1, max_length=5000)
    warehouse_id: Optional[str] = None


class ChatResponse(BaseModel):
    session_id: str
    response: str
    agent_used: str
    sources: List[str] = []
    escalated: bool = False
    timestamp: str


class EscalateRequest(BaseModel):
    session_id: str
    reason: str = Field(..., min_length=1, max_length=1000)


# ---------------------------------------------------------------------------
# In-Memory Session Store
# ---------------------------------------------------------------------------

_sessions: Dict[str, Dict[str, Any]] = {}
"""
Structure per session_id:
{
    "user_type": "customer" | "admin",
    "warehouse_id": str | None,
    "started_at": str (ISO),
    "messages": [{"role": "user"|"assistant", "content": str, "ts": str}],
    "escalated": False,
    "agent_used": str,
}
"""


def _get_or_create_session(
    session_id: Optional[str],
    user_type: str,
    warehouse_id: Optional[str],
) -> str:
    """Return an existing session or create a new one."""
    if session_id and session_id in _sessions:
        return session_id

    new_id = session_id or str(uuid.uuid4())
    _sessions[new_id] = {
        "user_type": user_type,
        "warehouse_id": warehouse_id,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "messages": [],
        "escalated": False,
        "agent_used": "",
    }
    logger.info("New session created — id=%s user_type=%s", new_id, user_type)
    return new_id


def _add_message(session_id: str, role: str, content: str) -> None:
    """Append a message and trim to the last MAX_HISTORY_MESSAGES."""
    session = _sessions.get(session_id)
    if session is None:
        return
    session["messages"].append({
        "role": role,
        "content": content,
        "ts": datetime.now(timezone.utc).isoformat(),
    })
    # Trim to last N messages to control token usage
    if len(session["messages"]) > MAX_HISTORY_MESSAGES:
        session["messages"] = session["messages"][-MAX_HISTORY_MESSAGES:]


def _get_history(session_id: str) -> List[Dict[str, str]]:
    """Return conversation history for the session."""
    session = _sessions.get(session_id, {})
    return [
        {"role": m["role"], "content": m["content"]}
        for m in session.get("messages", [])
    ]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_db():
    from backend.main import app_state
    from backend.database.sql_client import DatabaseClient
    return app_state.get("db") or DatabaseClient()


def _route_to_agent(
    user_type: str,
    message: str,
    history: List[Dict[str, str]],
    warehouse_id: Optional[str],
    session_id: str = "default",
) -> Dict[str, Any]:
    """
    Route the message to the appropriate agent via the orchestrator.

    Returns:
        {"response": str, "agent_used": str, "sources": list}
    """
    try:
        from backend.agents.orchestrator import AgentOrchestrator

        orchestrator = AgentOrchestrator()
        result = orchestrator.route(
            session_id=session_id,
            user_type=user_type,
            message=message,
            warehouse_id=warehouse_id,
            history=history,
        )

        return {
            "response": result.get("response", ""),
            "agent_used": result.get("agent_used", "unknown"),
            "sources": result.get("sources", []),
        }

    except Exception as exc:
        logger.error("Agent routing failed: %s", exc)
        # Return a graceful fallback instead of crashing
        if user_type == "admin":
            agent_used = _classify_admin_agent(message)
        else:
            agent_used = "customer_agent"
        return {
            "response": (
                "I'm currently unable to connect to the AI service. "
                "Please check that Azure OpenAI credentials are configured."
            ),
            "agent_used": agent_used,
            "sources": [],
        }


def _classify_admin_agent(message: str) -> str:
    """Simple keyword-based agent classification for admin queries."""
    lower = message.lower()
    if any(kw in lower for kw in ["anomaly", "alert", "unusual", "spike", "theft"]):
        return "anomaly_agent"
    if any(kw in lower for kw in ["stock", "inventory", "reorder", "restock", "supply"]):
        return "inventory_agent"
    return "customer_agent"


# ===================================================================== #
#  POST /chat                                                            #
# ===================================================================== #

@router.post("/chat", response_model=APIResponse)
async def agent_chat(request: ChatRequest):
    """Send a message to the AI agent and get a response."""
    start = time.perf_counter()

    try:
        # Get or create session
        session_id = _get_or_create_session(
            request.session_id, request.user_type, request.warehouse_id
        )

        # Add user message to history
        _add_message(session_id, "user", request.message)
        history = _get_history(session_id)

        # Route to agent with timeout
        try:
            loop = asyncio.get_event_loop()
            result = await asyncio.wait_for(
                loop.run_in_executor(
                    None,
                    _route_to_agent,
                    request.user_type,
                    request.message,
                    history,
                    request.warehouse_id,
                    session_id,
                ),
                timeout=AGENT_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            logger.warning(
                "Agent timed out after %ds — session=%s",
                AGENT_TIMEOUT_SECONDS, session_id,
            )
            result = {
                "response": (
                    "I'm sorry, the request took too long to process. "
                    "Please try again or simplify your question."
                ),
                "agent_used": "timeout",
                "sources": [],
            }

        # Add assistant response to history
        _add_message(session_id, "assistant", result["response"])
        _sessions[session_id]["agent_used"] = result["agent_used"]

        elapsed = round((time.perf_counter() - start) * 1000, 2)
        logger.info(
            "Chat — session=%s agent=%s latency=%.2f ms msg_len=%d",
            session_id, result["agent_used"], elapsed, len(request.message),
        )

        chat_response = ChatResponse(
            session_id=session_id,
            response=result["response"],
            agent_used=result["agent_used"],
            sources=result.get("sources", []),
            escalated=_sessions[session_id]["escalated"],
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

        return APIResponse(
            success=True,
            data=chat_response.dict(),
            message="Response generated.",
        )

    except Exception as exc:
        logger.error("Chat endpoint failed: %s", exc)
        return APIResponse(
            success=False,
            message="Chat processing failed. Please try again.",
        )


# ===================================================================== #
#  GET /session/{session_id}                                             #
# ===================================================================== #

@router.get("/session/{session_id}", response_model=APIResponse)
def get_session(session_id: str = PathParam(..., description="Session ID")):
    """Return session metadata and message count."""
    session = _sessions.get(session_id)
    if session is None:
        return APIResponse(
            success=False,
            message=f"Session '{session_id}' not found.",
        )

    started = datetime.fromisoformat(session["started_at"])
    duration_sec = (datetime.now(timezone.utc) - started).total_seconds()

    return APIResponse(
        success=True,
        data={
            "session_id": session_id,
            "user_type": session["user_type"],
            "message_count": len(session["messages"]),
            "started_at": session["started_at"],
            "duration_seconds": round(duration_sec, 1),
            "escalated": session["escalated"],
            "agent_used": session["agent_used"],
        },
        message="Session info retrieved.",
    )


# ===================================================================== #
#  DELETE /session/{session_id}                                          #
# ===================================================================== #

@router.delete("/session/{session_id}", response_model=APIResponse)
def close_session(session_id: str = PathParam(..., description="Session ID")):
    """Close a session and archive to the database."""
    session = _sessions.get(session_id)
    if session is None:
        return APIResponse(
            success=False,
            message=f"Session '{session_id}' not found.",
        )

    try:
        db = _get_db()
        msg_count = len(session["messages"])
        escalated = session["escalated"]

        # Create DB record
        db_session_id = db.create_agent_session(session["user_type"])
        if db_session_id:
            db.close_session(db_session_id, msg_count, escalated)

        # Remove from memory
        del _sessions[session_id]

        logger.info(
            "Session closed — id=%s messages=%d escalated=%s db_id=%d",
            session_id, msg_count, escalated, db_session_id,
        )

        return APIResponse(
            success=True,
            data={
                "session_id": session_id,
                "archived_db_id": db_session_id,
                "total_messages": msg_count,
            },
            message="Session closed and archived.",
        )

    except Exception as exc:
        logger.error("Failed to close session %s: %s", session_id, exc)
        return APIResponse(
            success=False,
            message="Session closure failed.",
        )


# ===================================================================== #
#  POST /escalate                                                        #
# ===================================================================== #

@router.post("/escalate", response_model=APIResponse)
def escalate_session(request: EscalateRequest):
    """Mark a session as escalated (requires human handoff)."""
    session = _sessions.get(request.session_id)
    if session is None:
        return APIResponse(
            success=False,
            message=f"Session '{request.session_id}' not found.",
        )

    try:
        session["escalated"] = True

        # Add system message to history
        _add_message(
            request.session_id,
            "assistant",
            f"[ESCALATED] This conversation has been escalated to a human agent. "
            f"Reason: {request.reason}",
        )

        logger.info(
            "Session escalated — id=%s reason='%s'",
            request.session_id, request.reason[:100],
        )

        return APIResponse(
            success=True,
            data={
                "session_id": request.session_id,
                "escalated": True,
                "reason": request.reason,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
            message="Session escalated to human agent.",
        )

    except Exception as exc:
        logger.error("Escalation failed for session %s: %s", request.session_id, exc)
        return APIResponse(
            success=False,
            message="Escalation failed.",
        )
