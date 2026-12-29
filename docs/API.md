# TalentIQ REST API Reference

Interactive OpenAPI / Swagger UI is served live at `http://127.0.0.1:8000/docs` when the backend runs.

## Authentication & Organisations
- `POST /api/auth/register` — Register user & isolated organisation (`org_admin`).
- `POST /api/auth/login` — Email/password login returning JWT access token.
- `POST /api/auth/logout` — Record logout audit event.
- `GET /api/auth/me` — Current user, active org, permissions, memberships.
- `POST /api/auth/organisations` — Create a new organisation.
- `POST /api/auth/switch-org` — Switch active tenant JWT.
- `GET /api/auth/members` / `POST /api/auth/members` — List or invite org members with RBAC roles.

## Recruitment Management
- `GET /api/projects`, `POST /api/projects`, `PUT /api/projects/{id}`
- `GET /api/jobs`, `POST /api/jobs`, `PUT /api/jobs/{id}`, `POST /api/jobs/{id}/analyze`
- `GET /api/candidates`, `GET /api/candidates/{id}`, `PUT /api/candidates/{id}`, `DELETE /api/candidates/{id}`
- `POST /api/resumes/upload` — Multipart PDF/DOCX/TXT/MD upload with validation, duplicate detection, versioning, prompt-injection sanitization, extraction, and RAG indexing.

## AI Intelligence, RAG & Agents
- `GET /api/knowledge/documents`, `POST /api/knowledge/documents`, `GET /api/knowledge/sources`
- `POST /api/search/semantic` — Hybrid / semantic / keyword search.
- `POST /api/rag/query` — Cited RAG answer with verified citations and uncertainty indicators.
- `GET /api/assessments`, `GET /api/assessments/{id}`
- `POST /api/workflows/run`, `GET /api/workflows`, `GET /api/workflows/{id}` — LangGraph 7-agent pipeline.

## Governance, MCP, Evaluation & Monitoring
- `GET /api/dashboard/summary` — Live KPIs, pipeline, workflows, AI usage, eval summary, recent activity.
- `GET /api/approvals`, `POST /api/approvals/{id}/decide` — Human approval enforcement & workflow resumption.
- `GET /api/mcp/tools`, `POST /api/mcp/invoke`, `GET /api/mcp/logs` — Official Python MCP SDK discovery & invocation (10 tools).
- `GET /api/integrations`, `POST /api/integrations/sync` — External ATS/CRM adapters.
- `GET /api/evaluations`, `POST /api/evaluations/run` — Reproducible synthetic evaluation benchmarks.
- `GET /api/monitoring/usage` — LLM request logs, tokens, costs, latency.
- `GET /api/audit-logs` — Tenant-isolated secret-redacted audit logs.
- `GET /api/settings`, `PUT /api/settings` — Tenant retention, LLM mode, embedding & MCP config.
