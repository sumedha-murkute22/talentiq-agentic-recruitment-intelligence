# Deployment & Migration Guide

## Local Verified Stack
- Python 3.14 + FastAPI + Uvicorn + SQLAlchemy (SQLite WAL mode)
- LangGraph 1.3.x + official Python MCP SDK 2.4.x
- React 18 + TypeScript + Vite + Recharts

## Production Deployment Assets (**UNTESTED** in Local Sandbox)
Because Docker, PostgreSQL/pgvector, and Redis are unavailable in the local Windows sandbox, the following assets are provided as migration-ready configurations and are **explicitly marked UNTESTED**:
- `docker/Dockerfile.backend`
- `docker/Dockerfile.frontend`
- `docker/docker-compose.yml` (includes `pgvector/pgvector:pg16`, `redis:7-alpine`, `backend`, `frontend`)
- `.github/workflows/ci.yml`

### Production Deployment Steps
1. Copy `.env.example` to `.env` and set strong `SECRET_KEY`, `POSTGRES_PASSWORD`, and `EMERGENT_LLM_KEY` (or dedicated `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`).
2. Launch stack:
   ```bash
   docker compose -f docker/docker-compose.yml up --build -d
   ```
3. Run health check: `GET http://localhost:8000/api/health`.
4. (Optional) Configure Microsoft Graph credentials (`MS_GRAPH_TENANT_ID`, `MS_GRAPH_CLIENT_ID`, `MS_GRAPH_CLIENT_SECRET`) for live mail/calendar integration.
