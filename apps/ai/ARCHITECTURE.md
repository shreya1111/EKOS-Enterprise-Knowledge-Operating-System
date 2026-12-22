# EKOS Document Intelligence - Architecture Overview

## System Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                         EKOS Platform                               │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  ┌─────────────┐         ┌──────────────┐       ┌──────────────┐ │
│  │   Frontend  │────────>│   API        │──────>│   Database   │ │
│  │  (React)    │<────────│   Gateway    │<──────│  PostgreSQL  │ │
│  └─────────────┘         └──────┬───────┘       └──────────────┘ │
│                                 │                                  │
│                    ┌────────────┴────────────┐                    │
│                    │                         │                    │
│                    ▼                         ▼                    │
│          ┌─────────────────┐      ┌──────────────────┐           │
│          │   Node.js API   │      │   Python AI API  │           │
│          │    (Phase 1)    │      │    (Phase 2)     │           │
│          │                 │      │                  │           │
│          │ - Auth          │      │ - Doc Upload    │           │
│          │ - Users         │      │ - Processing    │           │
│          │ - Organizations │      │ - Embeddings    │           │
│          │ - Teams         │      │ - Search        │           │
│          │ - RBAC          │      │                 │           │
│          └─────────────────┘      └────────┬─────────┘           │
│                                            │                      │
│                                            │                      │
│                            ┌───────────────┴────────┐            │
│                            │                        │            │
│                            ▼                        ▼            │
│                  ┌───────────────┐       ┌──────────────────┐   │
│                  │ Celery Workers│       │    ChromaDB      │   │
│                  │               │       │  (Vector Store)  │   │
│                  │ - OCR Worker  │       │                  │   │
│                  │ - Parser      │       │ - Embeddings     │   │
│                  │ - Embedder    │       │ - Metadata       │   │
│                  └───────┬───────┘       └──────────────────┘   │
│                          │                                       │
│                          ▼                                       │
│                  ┌───────────────┐                              │
│                  │     Redis     │                              │
│                  │ - Celery Queue│                              │
│                  │ - Cache       │                              │
│                  └───────────────┘                              │
│                                                                  │
└──────────────────────────────────────────────────────────────────┘
```

## Document Processing Pipeline

```
┌────────────┐
│  Web UI    │ User uploads document
└─────┬──────┘
      │
      │ HTTP POST
      ▼
┌────────────────────┐
│   FastAPI Server   │ Validate & store file
└─────┬──────────────┘
      │
      │ Create job
      ▼
┌────────────────────┐
│   Celery Queue     │ Queue processing task
└─────┬──────────────┘
      │
      │ Distribute
      ▼
┌────────────────────────────────────────────────────┐
│              Celery Workers                        │
│                                                    │
│  ┌──────────┐  ┌──────────┐  ┌──────────────┐   │
│  │   OCR    │→ │  Parser  │→ │   Chunker    │   │
│  │ Worker   │  │  Worker  │  │   Worker     │   │
│  └──────────┘  └──────────┘  └──────┬───────┘   │
│                                      │            │
│                                      ▼            │
│                              ┌───────────────┐   │
│                              │  Embedding    │   │
│                              │  Worker       │   │
│                              └───────┬───────┘   │
└──────────────────────────────────────┼───────────┘
                                       │
                                       ▼
                          ┌────────────────────────┐
                          │     ChromaDB          │
                          │  (Vector Storage)     │
                          │                       │
                          │ - Store embeddings    │
                          │ - Store metadata      │
                          │ - Enable search       │
                          └────────────────────────┘
                                       │
                                       ▼
                          ┌────────────────────────┐
                          │   PostgreSQL          │
                          │ (Structured Data)     │
                          │                       │
                          │ - Document metadata   │
                          │ - Chunk references    │
                          │ - Processing status   │
                          └────────────────────────┘
```

## Data Model Relationships

```
┌─────────────────┐
│  organizations  │ (Phase 1)
│  (Node.js)      │
└────────┬────────┘
         │ 1
         │
         │ N
         ▼
┌─────────────────────┐       ┌──────────────────────┐
│  ai_documents       │ 1───N │ ai_document_chunks   │
│                     │       │                      │
│ - organization_id   │       │ - document_id        │
│ - uploaded_by       │       │ - chunk_text         │
│ - filename          │       │ - chunk_index        │
│ - processing_status │       │ - page_number        │
│ - embedding_model   │       │ - embedding_id       │
└────────┬────────────┘       └──────────┬───────────┘
         │ 1                             │ 1
         │                               │
         │ N                             │ 1
         ▼                               ▼
┌───────────────────┐         ┌──────────────────┐
│ ai_processing_jobs│         │  ai_embeddings   │
│                   │         │                  │
│ - document_id     │         │ - chunk_id       │
│ - job_type        │         │ - document_id    │
│ - status          │         │ - vector_id      │
│ - progress_%      │         │ - model          │
└───────────────────┘         └──────────────────┘
         │ 1
         │
         │ N
         ▼
┌────────────────────┐
│ ai_document_metadata│
│                    │
│ - document_id      │
│ - key / value      │
│ - source           │
│ - confidence       │
└────────────────────┘
```

## Storage Architecture

```
┌───────────────────────────────────────────────┐
│           Storage Layer (Abstraction)         │
│                                               │
│  ┌─────────────────┐   ┌─────────────────┐  │
│  │ LocalStorage    │   │  S3Storage      │  │
│  │                 │   │                 │  │
│  │ - Development   │   │ - Production    │  │
│  │ - ./storage/... │   │ - AWS S3        │  │
│  └─────────────────┘   │ - MinIO         │  │
│                        │ - Cloudflare R2 │  │
│                        └─────────────────┘  │
└───────────────────────────────────────────────┘
                    │
                    │ Organized by:
                    │ {org_id}/{YYYY}/{MM}/{DD}/{uuid}.ext
                    │
                    ▼
         ┌─────────────────────────┐
         │  File System / Object   │
         │       Storage           │
         │                         │
         │ org_123/                │
         │   2024/                 │
         │     07/                 │
         │       07/               │
         │         abc123.pdf      │
         │         def456.docx     │
         └─────────────────────────┘
```

## Embedding Pipeline

```
┌──────────────┐
│  Document    │
│   Chunk      │
└──────┬───────┘
       │
       │ Text
       ▼
┌──────────────────────┐
│  Sentence            │
│  Transformers        │
│  (BAAI/bge-large)    │
└──────┬───────────────┘
       │
       │ 1024-dim vector
       ▼
┌──────────────────────┐
│   ChromaDB           │
│                      │
│ Store with metadata: │
│ - document_id        │
│ - organization_id    │
│ - page_number        │
│ - section            │
│ - language           │
└──────────────────────┘
```

## Security Layers

```
┌────────────────────────────────────────┐
│         Request Flow                   │
└────────────────────────────────────────┘
              │
              ▼
┌────────────────────────────────────────┐
│  1. API Gateway                        │
│     - Rate Limiting                    │
│     - DDoS Protection                  │
└────────┬───────────────────────────────┘
         │
         ▼
┌────────────────────────────────────────┐
│  2. Authentication (JWT)               │
│     - Validate Token                   │
│     - Extract User ID & Org ID         │
└────────┬───────────────────────────────┘
         │
         ▼
┌────────────────────────────────────────┐
│  3. Authorization (RBAC)               │
│     - Check Permissions                │
│     - Organization Scope               │
└────────┬───────────────────────────────┘
         │
         ▼
┌────────────────────────────────────────┐
│  4. Input Validation                   │
│     - File Type Check                  │
│     - Size Limits                      │
│     - MIME Validation                  │
└────────┬───────────────────────────────┘
         │
         ▼
┌────────────────────────────────────────┐
│  5. Business Logic                     │
│     - Process Request                  │
│     - Organization Isolation           │
└────────┬───────────────────────────────┘
         │
         ▼
┌────────────────────────────────────────┐
│  6. Data Access                        │
│     - Filtered by Organization         │
│     - Audit Logged                     │
└────────────────────────────────────────┘
```

## Deployment Architecture (Production)

```
┌────────────────────────────────────────────────────────┐
│                    Load Balancer                       │
│                 (Nginx / AWS ALB)                      │
└──────────┬─────────────────────────────────────────────┘
           │
           ├───────────────────┬──────────────────────────┐
           │                   │                          │
           ▼                   ▼                          ▼
    ┌──────────┐        ┌──────────┐             ┌──────────┐
    │  Web UI  │        │ Node.js  │             │ Python   │
    │ (Static) │        │   API    │             │ AI API   │
    │          │        │ (Phase 1)│             │(Phase 2) │
    └──────────┘        └────┬─────┘             └────┬─────┘
                             │                        │
                             │   ┌────────────────────┤
                             │   │                    │
                             ▼   ▼                    ▼
                        ┌────────────┐     ┌──────────────────┐
                        │ PostgreSQL │     │  Celery Workers  │
                        │  (RDS)     │     │  (Auto-scaling)  │
                        └────────────┘     └─────────┬────────┘
                                                     │
                             ┌───────────────────────┤
                             │                       │
                             ▼                       ▼
                        ┌──────────┐         ┌────────────┐
                        │  Redis   │         │ ChromaDB   │
                        │(ElastiCache)       │ (Cluster)  │
                        └──────────┘         └────────────┘
                                                     │
                                                     ▼
                                             ┌───────────────┐
                                             │  S3 Storage   │
                                             │  (Documents)  │
                                             └───────────────┘
```

## Monitoring & Observability

```
┌────────────────────────────────────────────────┐
│             Application Metrics                │
│                                                │
│  ┌──────────────┐  ┌──────────────┐          │
│  │  FastAPI     │  │  Celery      │          │
│  │  Metrics     │  │  Metrics     │          │
│  └──────┬───────┘  └──────┬───────┘          │
│         │                 │                   │
│         └─────────┬───────┘                   │
│                   │                           │
│                   ▼                           │
│          ┌─────────────────┐                  │
│          │  Prometheus     │                  │
│          └────────┬────────┘                  │
│                   │                           │
│                   ▼                           │
│          ┌─────────────────┐                  │
│          │   Grafana       │                  │
│          │  (Dashboards)   │                  │
│          └─────────────────┘                  │
│                                                │
│  Metrics tracked:                             │
│  - Documents processed / minute               │
│  - Processing time by type                    │
│  - Queue depths                               │
│  - Error rates                                │
│  - Storage usage                              │
└────────────────────────────────────────────────┘
```
