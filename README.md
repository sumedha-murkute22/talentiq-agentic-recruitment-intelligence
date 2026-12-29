# TalentIQ — Agentic AI Recruitment Intelligence Platform

**TalentIQ** is an enterprise decision-support recruitment intelligence platform built with **FastAPI**, **SQLAlchemy**, **React + TypeScript**, **LangGraph** (7-agent orchestration), **Hybrid RAG** (offline deterministic embeddings + BM25 keyword search with page-level citations), and the **official Python MCP SDK** (10 tenant-isolated recruitment tools).

> **Responsible AI Principle:** TalentIQ is strictly a recruitment *decision-support* system. It never autonomously rejects candidates or infers protected characteristics. Sensitive actions (outreach, ATS exports) are held in the **Human Approval Centre** and enforced server-side.

---

## Key Capabilities

- **Multi-Tenant Auth & RBAC**: Bcrypt password hashing, JWT sessions, organisation creation/switching, and 4 roles (`org_admin`, `recruitment_manager`, `recruiter`, `reviewer`) enforced in FastAPI dependencies.
- **Resume Processing Pipeline**: Supports PDF, DOCX, TXT, and MD with validation, SHA-256 duplicate detection, resume versioning, page-level text extraction, prompt-injection sanitization, structured Pydantic extraction, and uncertainty flagging.
- **LLM Engine Abstraction**: Supports **Emergent Universal Key**, **OpenAI**, and **Anthropic** with task-based routing, retries, timeouts, Pydantic schema validation, token/cost tracking, and prompt versioning. When API keys are unset, the platform transparently logs `fallback_no_key` and executes a deterministic evidence-based processor.
- **RAG Knowledge Engine**: Offline deterministic 256-dim semantic embeddings (replaceable provider interface), BM25 keyword retrieval, hybrid scoring + reranking, metadata/tenant filtering, document versioning, and citation verification.
- **LangGraph 7-Agent Workflow**:
  1. Job Analysis Agent
  2. Candidate Analysis Agent
  3. Knowledge Retrieval Agent
  4. Assessment Agent (criterion-by-criterion evidence matrix)
  5. Interview Preparation Agent
  6. Communication Agent (draft only — never auto-sent)
  7. Workflow Coordinator (`StateGraph` with conditional routing, checkpointing, human approval pause, and resumption)
- **Official Python MCP Server & Client**: Implements all **10 required tools** (`search_candidates`, `get_candidate_profile`, `search_jobs`, `get_job_requirements`, `search_knowledge_base`, `retrieve_candidate_evidence`, `generate_assessment_report`, `generate_interview_questions`, `create_outreach_draft`, `get_recruitment_project_status`) with real discovery, invocation, auth/tenant checks, and execution logs.
- **Human Approval Centre**: Approve, reject, edit, request revision, and resume paused LangGraph workflows with full revision history.
- **Evaluation Framework**: Reproducible synthetic benchmarks calculating retrieval precision/recall, answer relevance, faithfulness, citation correctness, skill extraction F1, consistency, latency, and cost.
- **Monitoring & Audit Logs**: LLM request logs, MCP execution logs, token/cost telemetry, and immutable secret-redacted audit records.
- **External ATS Adapter**: Working `MockATSAdapter` plus an extension-ready `MicrosoftGraphAdapter`.

---

## Quick Start (Local)

### 1. Backend
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```
API docs: http://127.0.0.1:8000/docs

### 2. Frontend
```bash
cd frontend
npm install
npm run dev
```
App UI: http://localhost:5173

*(When `frontend/dist` is built via `npm run build`, FastAPI automatically serves the production SPA directly on port 8000.)*

### 3. Standalone MCP Server (stdio)
```bash
cd backend
python -m app.services.mcp_server
```

---

## Demo Accounts (Synthetic Data)

| Role | Email | Password |
|------|-------|----------|
| Organisation Administrator | `admin@talentiq.demo` | `TalentIQ!2026` |
| Recruitment Manager | `manager@talentiq.demo` | `TalentIQ!2026` |
| Recruiter | `recruiter@talentiq.demo` | `TalentIQ!2026` |
| Read-only Reviewer | `reviewer@talentiq.demo` | `TalentIQ!2026` |

---

## Configuration (`.env`)

Copy `.env.example` to `.env` to enable live OpenAI/Anthropic calls via `EMERGENT_LLM_KEY`, `OPENAI_API_KEY`, or `ANTHROPIC_API_KEY`. Never commit `.env`.

## Automated Tests

```bash
cd backend
pytest -v
```

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Security](docs/SECURITY.md)
- [Deployment & Untested Components](docs/DEPLOYMENT.md)
- [Database Migrations (PostgreSQL + pgvector)](docs/DATABASE_MIGRATIONS.md)
