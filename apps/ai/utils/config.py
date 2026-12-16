"""Configuration management."""
from pydantic_settings import BaseSettings
from typing import List
import os


class Settings(BaseSettings):
    """Application settings."""
    
    # Server
    app_name: str = "EKOS Document Intelligence"
    app_version: str = "1.0.0"
    environment: str = "development"
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = False
    
    # Database
    database_url: str = "postgresql://localhost:5432/ekos"
    database_pool_size: int = 10
    database_max_overflow: int = 20
    
    # Redis
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"
    
    # Storage
    storage_type: str = "local"  # local, s3, minio
    storage_path: str = "./storage/documents"
    s3_endpoint: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_bucket: str = "ekos-documents"
    s3_region: str = "us-east-1"
    
    # ChromaDB
    chroma_auth_token: str = ""
    chroma_host: str = "localhost"
    chroma_port: int = 8001
    chroma_persist_directory: str = "./storage/chromadb"
    
    # Embeddings
    embedding_model: str = "BAAI/bge-large-en-v1.5"
    embedding_dimension: int = 1024
    embedding_batch_size: int = 32
    embedding_device: str = "cpu"
    
    # Document Processing
    max_upload_size: int = 104857600  # 100MB
    allowed_extensions: str = "pdf,docx,doc,txt,md,csv,xlsx,xls,pptx,ppt,png,jpg,jpeg,gif,tiff"
    max_concurrent_uploads: int = 5
    chunk_size: int = 512
    chunk_overlap: int = 50
    
    # OCR
    ocr_enabled: bool = True
    ocr_language: str = "en"
    ocr_dpi: int = 300
    ocr_use_gpu: bool = False
    
    # Security
    secret_key: str = ""
    cors_origins: str = "http://localhost:3000,http://localhost:8000"
    
    # Logging
    log_level: str = "INFO"
    logfire_token: str = ""
    
    # ==========================================================================
    # Phase 3: RAG & Enterprise Search Configuration
    # ==========================================================================

    # LLM Provider selection. SambaNova is the only active provider; the
    # provider abstraction (BaseLLMProvider + LLMProviderFactory) supports
    # adding others back purely via configuration if needed later.
    llm_provider: str = "sambanova"
    llm_temperature: float = 0.3
    llm_max_tokens: int = 1024
    llm_timeout_seconds: int = 60  # Legacy single timeout value (deprecated)
    llm_max_retries: int = 2
    
    # LLM Timeout Configuration (httpx.Timeout compatible)
    llm_connect_timeout: float = 10.0      # Connection establishment timeout
    llm_read_timeout: float = 300.0        # Read timeout (especially for streaming)
    llm_write_timeout: float = 30.0        # Write timeout
    llm_pool_timeout: float = 30.0         # Connection pool timeout

    # SambaNova (primary/only LLM provider)
    sambanova_api_key: str = ""
    sambanova_base_url: str = "https://api.sambanova.ai/v1"
    sambanova_model: str = "DeepSeek-V3.2"

    # Hybrid search
    hybrid_vector_weight: float = 0.6
    hybrid_bm25_weight: float = 0.4
    search_top_k: int = 40
    search_final_k: int = 8
    bm25_index_cache_dir: str = "./storage/bm25_cache"
    bm25_max_corpus_size: int = 50000

    # Reranker
    reranker_enabled: bool = True
    reranker_model: str = "BAAI/bge-reranker-large"
    reranker_top_k: int = 8
    reranker_device: str = "cpu"
    reranker_batch_size: int = 16

    # Context / prompt
    max_context_tokens: int = 3000
    max_prompt_tokens: int = 6000
    context_compression_enabled: bool = True

    # Chat / memory
    chat_history_max_turns: int = 20
    chat_session_ttl_seconds: int = 86400 * 7  # 7 days
    chat_stream_chunk_delay_ms: int = 0

    # RAG caching (Redis)
    rag_cache_enabled: bool = True
    rag_query_cache_ttl_seconds: int = 300
    rag_response_cache_ttl_seconds: int = 600

    # Search rate limiting
    search_rate_limit_per_minute: int = 60
    chat_rate_limit_per_minute: int = 30

    # ==========================================================================
    # Phase 4: Knowledge Graph & Multi-Agent Intelligence Configuration
    # ==========================================================================

    # Neo4j connection (Community Edition -- org isolation enforced at the
    # application layer via an `organization_id` property on every node/rel,
    # since multi-database tenancy is an Enterprise-only feature).
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = ""
    neo4j_database: str = "neo4j"
    neo4j_max_connection_pool_size: int = 50
    neo4j_connection_timeout_seconds: float = 15.0
    neo4j_max_transaction_retry_seconds: float = 15.0

    # Graph construction
    graph_entity_similarity_threshold: float = 0.88  # difflib ratio for dedupe/merge
    graph_max_extraction_chars: int = 8000  # cap text sent to LLM per extraction call
    graph_build_rate_limit_per_minute: int = 10

    # Graph search
    graph_search_default_limit: int = 25
    graph_search_max_limit: int = 200
    graph_max_hops: int = 4
    graph_search_rate_limit_per_minute: int = 60

    # Multi-agent orchestration
    agent_llm_provider: str = "sambanova"  # provider-independent abstraction; sambanova is the only active provider
    agent_planner_max_tasks: int = 8
    agent_node_max_retries: int = 2
    agent_reviewer_max_retries: int = 2
    agent_execution_timeout_seconds: float = 120.0
    agent_max_graph_context_items: int = 15
    agent_max_search_context_items: int = 15
    agents_rate_limit_per_minute: int = 20

    @property
    def allowed_extensions_list(self) -> List[str]:
        """Get allowed extensions as list."""
        return [ext.strip() for ext in self.allowed_extensions.split(",")]
    
    @property
    def cors_origins_list(self) -> List[str]:
        """Get CORS origins as list."""
        return [origin.strip() for origin in self.cors_origins.split(",")]
    
    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "ignore"


# Global settings instance
settings = Settings()
if settings.environment.lower() == "production":
    if len(settings.secret_key) < 32 or settings.secret_key.lower().startswith(("replace-", "your-", "change_me")):
        raise ValueError("Configure SECRET_KEY using the Node access signing key")
    if settings.debug or any(not origin.startswith("https://") or "*" in origin for origin in settings.cors_origins_list):
        raise ValueError("Production requires debug off and explicit HTTPS origins")
