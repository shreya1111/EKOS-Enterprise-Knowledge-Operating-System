"""Pydantic schemas for the Agent API (Phase 4).

Mirrors `rag/models.py` conventions exactly.
"""
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum

from graph.models import GraphNode, GraphRelationship


class AgentName(str, Enum):
    PLANNER = "planner"
    RESEARCH = "research"
    SEARCH = "search"
    KNOWLEDGE = "knowledge"
    COMPLIANCE = "compliance"
    SUMMARIZATION = "summarization"
    REVIEWER = "reviewer"
    COORDINATOR = "coordinator"


class TaskSpecResponse(BaseModel):
    id: str
    agent: str
    description: str
    status: str


class ToolCallResponse(BaseModel):
    tool_name: str
    agent: str
    arguments: Dict[str, Any] = Field(default_factory=dict)
    result_summary: str
    success: bool
    duration_ms: int


class ExecutionTraceEntry(BaseModel):
    node_name: str
    status: str
    input_summary: Optional[str] = None
    output_summary: Optional[str] = None
    error_message: Optional[str] = None
    duration_ms: int = 0


class AgentChatRequest(BaseModel):
    """Request payload for POST /agents/chat."""
    message: str = Field(..., min_length=1, max_length=4000)
    session_id: Optional[str] = None
    provider: Optional[str] = None
    model: Optional[str] = None


class AgentChatResponse(BaseModel):
    """Response payload for POST /agents/chat."""
    session_id: str
    message_id: str
    answer: str
    tasks: List[TaskSpecResponse] = Field(default_factory=list)
    agent_outputs: Dict[str, str] = Field(default_factory=dict)
    tool_calls: List[ToolCallResponse] = Field(default_factory=list)
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    compliance_flags: List[str] = Field(default_factory=list)
    execution_trace: List[ExecutionTraceEntry] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)
    latency_ms: int


class AgentPlanRequest(BaseModel):
    """Request payload for POST /agents/plan -- planning only, no execution."""
    message: str = Field(..., min_length=1, max_length=4000)
    session_id: Optional[str] = None


class AgentPlanResponse(BaseModel):
    tasks: List[TaskSpecResponse]


class AgentExecuteRequest(BaseModel):
    """Request payload for POST /agents/execute -- direct single-tool invocation."""
    tool_name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)


class AgentExecuteResponse(BaseModel):
    tool_name: str
    success: bool
    data: Any = None
    error: Optional[str] = None
    summary: str
    duration_ms: int


class AgentSessionResponse(BaseModel):
    id: str
    title: Optional[str] = None
    message_count: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class AgentMessageResponse(BaseModel):
    id: str
    session_id: str
    role: str
    content: str
    plan: Optional[List[TaskSpecResponse]] = None
    agent_outputs: Optional[Dict[str, str]] = None
    tool_calls: Optional[List[ToolCallResponse]] = None
    citations: Optional[List[Dict[str, Any]]] = None
    compliance_flags: Optional[List[str]] = None
    model_used: Optional[str] = None
    provider_used: Optional[str] = None
    latency_ms: Optional[int] = None
    created_at: datetime

    class Config:
        from_attributes = True
        protected_namespaces = ()


class AgentHistoryResponse(BaseModel):
    session: AgentSessionResponse
    messages: List[AgentMessageResponse]


class AgentSessionListResponse(BaseModel):
    sessions: List[AgentSessionResponse]
    total: int
    page: int
    page_size: int


class AgentStateResponse(BaseModel):
    """Snapshot of the last agent run's state for a session (GET /agents/state)."""
    session_id: str
    last_message_id: Optional[str] = None
    tasks: List[TaskSpecResponse] = Field(default_factory=list)
    agent_outputs: Dict[str, str] = Field(default_factory=dict)
    execution_trace: List[ExecutionTraceEntry] = Field(default_factory=list)
