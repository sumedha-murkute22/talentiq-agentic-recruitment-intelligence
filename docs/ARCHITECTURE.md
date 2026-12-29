# TalentIQ Architecture

## System Architecture

```mermaid
flowchart LR
    UI["React + TypeScript SPA\n(18 Enterprise Views)"] -->|REST + JWT| API["FastAPI Gateway\n(RBAC & Tenant Isolation)"]
    API --> AUTH["Auth & Multi-Tenant Service\n(Bcrypt / JWT / 4 Roles)"]
    API --> DOC["Document Pipeline\n(PDF / DOCX / TXT / Injection Guard)"]
    API --> RAG["Hybrid RAG Engine\n(BM25 + Local 256d Embeddings)"]
    API --> LG["LangGraph 7-Agent Coordinator\n(Checkpoints & Approval Gate)"]
    API --> MCP["Official Python MCP SDK\n(10 Tenant-Isolated Tools)"]
    API --> EVAL["Evaluation & Monitoring\n(Precision / Recall / F1 / Audit)"]
    LG --> LLM["LLM Abstraction Layer\n(Emergent / OpenAI / Anthropic)"]
    LG --> RAG
    LG --> APPR["Human Approval Centre"]
    AUTH --> DB["SQLAlchemy Data Layer\n(SQLite Local / PostgreSQL+pgvector Prod)"]
    DOC --> DB
    RAG --> DB
    LG --> DB
    MCP --> DB
    EVAL --> DB
```

## LangGraph 7-Agent Workflow

```mermaid
flowchart TD
    S["Start"] --> J["1. Job Analysis Agent"]
    J --> C["2. Candidate Analysis Agent"]
    C --> K["3. Knowledge Retrieval Agent (RAG)"]
    K --> A["4. Assessment Agent"]
    A --> I["5. Interview Prep Agent"]
    I -->|include_outreach=true| M["6. Communication Agent (Draft Only)"]
    I -->|include_outreach=false| F["7. Coordinator: Persist Report"]
    M --> F
    F -->|require_approval=true| H["PAUSE: Human Approval Centre"]
    H -->|Approve| R["Resume & Complete Workflow"]
    H -->|Reject| X["Halt Safely"]
```

## Key Design Decisions

1. **Tenant Isolation in Data Access Layer**: Every domain table carries `org_id`. FastAPI dependencies verify active JWT membership before every query.
2. **Replaceable Embedding Provider**: `BaseEmbeddingProvider` isolates vector generation from SQLAlchemy storage so swapping to `pgvector` + OpenAI/Voyage embeddings requires no pipeline rewrite.
3. **No Silent LLM Fabrication**: When API keys are absent, `llm_service.py` explicitly records `status="fallback_no_key"` and runs a deterministic evidence processor.
