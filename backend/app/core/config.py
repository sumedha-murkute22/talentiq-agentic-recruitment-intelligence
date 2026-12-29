"""TalentIQ application configuration."""
from __future__ import annotations

import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BASE_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), str(BASE_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "TalentIQ – Agentic AI Recruitment Intelligence Platform"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"
    APP_DEBUG: bool = False

    SECRET_KEY: str = os.environ.get("SECRET_KEY") or secrets.token_urlsafe(48)
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480

    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'talentiq.db').as_posix()}"
    REDIS_URL: str = "redis://localhost:6379/0"

    # LLM credentials (Emergent Universal Key or dedicated provider keys)
    EMERGENT_LLM_KEY: str = ""
    EMERGENT_API_BASE_URL: str = ""
    OPENAI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""

    DEFAULT_LLM_PROVIDER: str = "openai"
    MODEL_JOB_ANALYSIS: str = "gpt-4o-mini"
    MODEL_CANDIDATE_ANALYSIS: str = "gpt-4o-mini"
    MODEL_RAG_SYNTHESIS: str = "gpt-4o-mini"
    MODEL_ASSESSMENT: str = "claude-3-5-sonnet-20241022"
    MODEL_INTERVIEW_PREP: str = "gpt-4o-mini"
    MODEL_OUTREACH: str = "claude-3-5-sonnet-20241022"

    # Embedding provider (offline deterministic local embeddings by default)
    EMBEDDING_PROVIDER: str = "local_hashed_semantic"
    EMBEDDING_DIMENSION: int = 256

    UPLOAD_DIR: str = str(BASE_DIR / "data" / "uploads")
    MAX_UPLOAD_SIZE_MB: int = 15

    CORS_ORIGINS: str = (
        "http://localhost:5173,http://localhost:3000,"
        "http://127.0.0.1:5173,http://127.0.0.1:8000"
    )
    DATA_RETENTION_DAYS: int = 365

    MCP_SERVER_NAME: str = "talentiq-mcp-server"
    MCP_SERVER_TRANSPORT: str = "stdio"

    ATS_PROVIDER: str = "mock"
    MS_GRAPH_TENANT_ID: str = ""
    MS_GRAPH_CLIENT_ID: str = ""
    MS_GRAPH_CLIENT_SECRET: str = ""

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def upload_path(self) -> Path:
        p = Path(self.UPLOAD_DIR)
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def has_openai_key(self) -> bool:
        return bool(self.OPENAI_API_KEY or self.EMERGENT_LLM_KEY)

    @property
    def has_anthropic_key(self) -> bool:
        return bool(self.ANTHROPIC_API_KEY or self.EMERGENT_LLM_KEY)

    @property
    def llm_mode(self) -> str:
        if self.EMERGENT_LLM_KEY:
            return "emergent_universal"
        if self.OPENAI_API_KEY and self.ANTHROPIC_API_KEY:
            return "dedicated_dual"
        if self.OPENAI_API_KEY:
            return "dedicated_openai"
        if self.ANTHROPIC_API_KEY:
            return "dedicated_anthropic"
        return "unconfigured"


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
