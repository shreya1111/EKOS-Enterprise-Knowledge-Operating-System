"""Phase 4: Multi-Agent Intelligence package (LangGraph-based orchestration).

Sub-packages:
    state         -- typed shared state passed between all agent nodes
    tools         -- tool framework (graph search, document lookup, semantic
                      search, metadata search, citation retrieval, entity
                      lookup, relationship lookup, document preview)
    planner       -- Planner Agent: breaks a query into subtasks
    memory        -- session/conversation/agent/task/checkpoint memory
    orchestrator  -- LangGraph StateGraph wiring all agent nodes together
    nodes         -- individual agent node implementations (research, search,
                      knowledge, compliance, summarization, reviewer, coordinator)
    models        -- Pydantic schemas for the Agent API
"""
