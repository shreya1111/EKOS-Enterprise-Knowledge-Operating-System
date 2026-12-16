"""Phase 4: Knowledge Graph & Multi-Agent Intelligence package.

Sub-packages:
    connection    -- Neo4j async driver lifecycle management
    schema        -- node labels, relationship types, constraints/indexes
    entities      -- LLM-driven entity extraction from document text
    relationships -- LLM-driven relationship extraction between entities
    graph_builder -- incremental graph construction (extract -> resolve -> merge -> write)
    graph_search  -- node/relationship/path/neighborhood/subgraph search
    models        -- Pydantic schemas for the Graph API
"""
