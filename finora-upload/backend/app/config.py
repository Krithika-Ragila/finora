"""Application configuration loaded from environment variables (.env supported)."""
from __future__ import annotations

import logging
import secrets
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
log = logging.getLogger("finora.config")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    environment: str = "development"
    database_url: str = "postgresql+psycopg://finora:finora@localhost:5432/finora"

    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480

    # LLM configuration. Provider "none" (or a missing key) runs Finora in demo mode,
    # where agents use deterministic rule-based engines and every output is labelled as such.
    llm_provider: str = "none"  # openai | gemini | none
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    llm_timeout_seconds: float = 30.0

    upload_dir: Path = BACKEND_DIR / "storage" / "uploads"
    max_upload_mb: int = 10
    max_pdf_pages: int = 50

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    agent_max_retries: int = 2
    # "thread" runs workflows in a background thread; "inline" runs them inside the request (tests).
    workflow_execution: str = "thread"

    rate_limit_auth_per_minute: int = 10
    rate_limit_workflows_per_minute: int = 20

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def llm_enabled(self) -> bool:
        if self.llm_provider == "openai":
            return bool(self.openai_api_key)
        if self.llm_provider == "gemini":
            return bool(self.gemini_api_key)
        return False


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if not s.jwt_secret:
        if s.environment == "production":
            raise RuntimeError("JWT_SECRET must be set in production")
        s.jwt_secret = secrets.token_urlsafe(48)
        log.warning("JWT_SECRET not set; using an ephemeral secret. Sessions end on restart.")
    s.upload_dir = Path(s.upload_dir)
    s.upload_dir.mkdir(parents=True, exist_ok=True)
    return s
