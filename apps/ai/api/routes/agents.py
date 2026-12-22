"""Multi-agent system API routes (Phase 4).

Follows the exact conventions of `api/routes/chat.py`: dependency injection
of `db`/`current_user`/`organization_id`, inline rate limiting, ValueError ->
404 mapping.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from api.dependencies import get_db, get_current_user, require_organization
from services.agent_service import agent_service
from agents.tools import tool_registry
from agents.models import (
    AgentChatRequest, AgentChatResponse, AgentPlanRequest, AgentPlanResponse,
    AgentExecuteRequest, AgentExecuteResponse, AgentHistoryResponse, AgentSessionListResponse,
    AgentStateResponse,
)
from rag.cache import rate_limiter
from rag.llm.base_provider import ProviderConfigurationError
from utils import logger, settings

router = APIRouter(prefix="/agents", tags=["multi-agent"])


def _require_generation():
    key = (settings.sambanova_api_key or "").strip()
    if not key or key.startswith("CHANGE_ME"):
        raise HTTPException(status_code=424, detail=str(ProviderConfigurationError("sambanova")))



@router.post("/chat", response_model=AgentChatResponse)
async def agent_chat(
    request: AgentChatRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """Run the full multi-agent workflow (Coordinator -> Planner -> parallel
    agents -> Summarization -> Reviewer) for a user query."""
    allowed = await rate_limiter.is_allowed(
        bucket="agents_chat", identifier=f"{organization_id}:{current_user['user_id']}",
        limit_per_minute=settings.agents_rate_limit_per_minute,
    )
    if not allowed:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Agent chat rate limit exceeded")

    _require_generation()
    try:
        return await agent_service.chat(
            db=db, organization_id=organization_id, user_id=current_user["user_id"],
            message=request.message, session_id=request.session_id,
            provider_name=request.provider, model=request.model,
        )
    except Exception as e:
        logger.error("Agent chat failed", organization_id=organization_id, error=str(e))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Agent chat failed")


@router.post("/plan", response_model=AgentPlanResponse)
async def agent_plan(
    request: AgentPlanRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """Planning-only endpoint: breaks a query into subtasks without executing them."""
    _require_generation()
    try:
        return await agent_service.plan(message=request.message)
    except Exception as e:
        logger.error("Agent planning failed", organization_id=organization_id, error=str(e))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Agent planning failed")


@router.post("/execute", response_model=AgentExecuteResponse)
async def agent_execute(
    request: AgentExecuteRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """Direct single-tool invocation, for debugging/tooling UIs (Tool Call Viewer 'try it')."""
    if not tool_registry.has(request.tool_name):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown tool: {request.tool_name}")

    tool = tool_registry.get(request.tool_name)
    arguments = dict(request.arguments)
    arguments.setdefault("db", db)

    result = await tool.run(organization_id=organization_id, **arguments)

    return AgentExecuteResponse(
        tool_name=request.tool_name, success=result.success, data=result.data,
        error=result.error, summary=result.summary, duration_ms=result.duration_ms,
    )


@router.get("/tools")
async def list_tools(
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """List all registered agent tools (for the Tool Call Viewer)."""
    return {"tools": tool_registry.list_tools()}


@router.get("/history", response_model=AgentHistoryResponse)
async def get_agent_history(
    session_id: str = Query(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """Get the full message + execution history for an agent session."""
    try:
        return agent_service.get_history(db, session_id, organization_id, current_user["user_id"])
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get("/sessions", response_model=AgentSessionListResponse)
async def list_agent_sessions(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """List the current user's multi-agent chat sessions."""
    return agent_service.list_sessions(db, organization_id, current_user["user_id"], page=page, page_size=page_size)


@router.delete("/history")
async def delete_agent_history(
    session_id: str = Query(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """Delete an agent session and its history."""
    deleted = agent_service.delete_history(db, session_id, organization_id, current_user["user_id"])
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return {"success": True, "message": "Agent session history deleted"}


@router.get("/state", response_model=AgentStateResponse)
async def get_agent_state(
    session_id: str = Query(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """Get the last agent run's state snapshot for a session (tasks, agent outputs)."""
    try:
        return agent_service.get_state(db, session_id, organization_id, current_user["user_id"])
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
