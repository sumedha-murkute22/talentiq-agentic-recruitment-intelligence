# Database Migrations (SQLite → PostgreSQL + pgvector)

TalentIQ uses SQLAlchemy 2.x ORM models (`backend/app/db/models.py`) covering 24 tables with foreign keys, unique constraints, and composite indexes.

## Switching to PostgreSQL + pgvector
1. Install driver: `pip install psycopg[binary] pgvector alembic`.
2. Update `.env`:
   ```env
   DATABASE_URL=postgresql+psycopg://talentiq:YOUR_PASSWORD@localhost:5432/talentiq
   ```
3. Enable `pgvector` in PostgreSQL:
   ```sql
   CREATE EXTENSION IF NOT EXISTS vector;
   ```
4. Replace `Embedding.vector_json` (`JSON`) with `Vector(256)` (or `Vector(1536)` if switching `EMBEDDING_PROVIDER` to OpenAI embeddings) and run Alembic migrations:
   ```bash
   cd backend
   alembic revision --autogenerate -m "initial_postgres_pgvector"
   alembic upgrade head
   ```
*(Note: PostgreSQL + pgvector execution is UNTESTED in the local sandbox where SQLite is active.)*
