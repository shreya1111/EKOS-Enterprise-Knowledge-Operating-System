"""Pydantic schemas for the RAG & Search API (Phase 3)."""
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime
from enum import Enum


# =============================================================================
# Enums
# =============================================================================

class SearchMode(str, Enum):
    """Search mode."""
    SEMANTIC = "semantic"
    KEYWORD = "keyword"
    HYBRID = "hybrid"


class QueryIntent(str, Enum):
    """Detected query intent."""
    FACTUAL = "factual"
    SUMMARIZATION = "summarization"
    COMPARISON = "comparison"
    LOOKUP = "lookup"
    NAVIGATIONAL = "navigational"
    CONVERSATIONAL = "conversational"
    UNKNOWN = "unknown"


class LLMProviderName(str, Enum):
    """Supported LLM providers. SambaNova is currently the only active
    provider; this remains an enum (rather than a literal) so re-adding
    providers later is a config/enum change, not an API breaking change."""
    SAMBANOVA = "sambanova"


# =============================================================================
# Metadata Filters
# =============================================================================

class MetadataFilters(BaseModel):
    """Metadata filters applied to search/retrieval."""
    department: Optional[List[str]] = None
    tags: Optional[List[str]] = None
    author: Optional[List[str]] = None
    document_type: Optional[List[str]] = None
    security_classification: Optional[List[str]] = None
    language: Optional[str] = None
    document_id: Optional[str] = None
    document_ids: Optional[List[str]] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None

    def is_empty(self) -> bool:
        return not any(
            [
                self.department, self.tags, self.author, self.document_type,
                self.security_classification, self.language, self.document_id,
                self.document_ids, self.date_from, self.date_to,
            ]
        )


# =============================================================================
# Search
# =============================================================================

class SearchRequest(BaseModel):
    """Search request payload."""
    query: str = Field(..., min_length=1, max_length=2000)
    mode: SearchMode = SearchMode.HYBRID
    top_k: int = Field(10, ge=1, le=100)
    filters: Optional[MetadataFilters] = None
    rerank: bool = True
    vector_weight: Optional[float] = Field(None, ge=0.0, le=1.0)
    bm25_weight: Optional[float] = Field(None, ge=0.0, le=1.0)


class SearchResultItem(BaseModel):
    """A single search result (retrieved chunk)."""
    chunk_id: str
    document_id: str
    document_title: Optional[str] = None
    document_filename: Optional[str] = None
    document_type: Optional[str] = None
    chunk_text: str
    highlighted_text: Optional[str] = None
    page_number: Optional[int] = None
    section: Optional[str] = None
    heading: Optional[str] = None

    vector_score: Optional[float] = None
    bm25_score: Optional[float] = None
    hybrid_score: Optional[float] = None
    rerank_score: Optional[float] = None
    final_score: float = 0.0

    department: Optional[str] = None
    author: Optional[str] = None
    tags: Optional[List[str]] = None
    security_classification: Optional[str] = None
    document_link: Optional[str] = None


class SearchResponse(BaseModel):
    """Search response payload."""
    query: str
    mode: SearchMode
    results: List[SearchResultItem]
    total_results: int
    latency_ms: int
    intent: Optional[QueryIntent] = None
    applied_filters: Optional[MetadataFilters] = None


class DocumentSearchRequest(BaseModel):
    """Search restricted to document-level metadata (filename/title/author etc)."""
    query: str = Field(..., min_length=1, max_length=500)
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)
    filters: Optional[MetadataFilters] = None


class SimilarDocumentsRequest(BaseModel):
    """Find documents similar to a given document."""
    document_id: str
    top_k: int = Field(5, ge=1, le=50)


# =============================================================================
# Citations
# =============================================================================

class Citation(BaseModel):
    """A single citation attached to an assistant response."""
    citation_index: int
    document_id: str
    document_title: Optional[str] = None
    document_filename: Optional[str] = None
    chunk_id: str
    page_number: Optional[int] = None
    section: Optional[str] = None
    similarity_score: float
    excerpt: str
    document_link: Optional[str] = None


# =============================================================================
# Chat
# =============================================================================

class ChatMessageRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class ChatMessageRequest(BaseModel):
    """Non-streaming chat request."""
    message: str = Field(..., min_length=1, max_length=4000)
    session_id: Optional[str] = None
    filters: Optional[MetadataFilters] = None
    top_k: int = Field(10, ge=1, le=50)
    provider: Optional[LLMProviderName] = None
    model: Optional[str] = None
    regenerate_message_id: Optional[str] = None


class ChatStreamRequest(ChatMessageRequest):
    """Streaming chat request (same shape as non-streaming)."""
    pass


class ChatMessageResponse(BaseModel):
    """A single chat message in a conversation."""
    id: str
    session_id: str
    role: ChatMessageRole
    content: str
    citations: Optional[List[Citation]] = None
    model_used: Optional[str] = None
    provider_used: Optional[str] = None
    token_count: Optional[int] = None
    latency_ms: Optional[int] = None
    created_at: datetime

    class Config:
        from_attributes = True
        protected_namespaces = ()


class ChatResponse(BaseModel):
    """Full chat response (non-streaming)."""
    session_id: str
    message: ChatMessageResponse
    suggested_questions: Optional[List[str]] = None


class ChatSessionResponse(BaseModel):
    """Chat session summary."""
    id: str
    title: Optional[str] = None
    message_count: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ChatHistoryResponse(BaseModel):
    """Full chat history for a session."""
    session: ChatSessionResponse
    messages: List[ChatMessageResponse]


class ChatSessionListResponse(BaseModel):
    """Paginated list of chat sessions."""
    sessions: List[ChatSessionResponse]
    total: int
    page: int
    page_size: int


# =============================================================================
# Streaming event envelopes (SSE)
# =============================================================================

class StreamEventType(str, Enum):
    START = "start"
    TOKEN = "token"
    CITATIONS = "citations"
    SUGGESTED_QUESTIONS = "suggested_questions"
    ERROR = "error"
    DONE = "done"


class StreamEvent(BaseModel):
    """A single SSE stream event."""
    type: StreamEventType
    data: Dict[str, Any] = Field(default_factory=dict)
