"""Application settings, loaded from environment variables and an optional ``.env`` file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> repository root is three levels above this package.
REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Runtime configuration. Secrets come from the environment, never from source control."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "NiveshLens API"
    app_version: str = "0.1.0"
    environment: Literal["local", "test", "production"] = "local"
    log_level: str = "INFO"

    # Placeholder credentials for local development only; override via .env.
    database_url: str = "postgresql+psycopg://niveshlens:change_me@localhost:5432/niveshlens"

    # JSON list in the environment, e.g. CORS_ORIGINS=["http://localhost:5173"]
    cors_origins: list[str] = ["http://localhost:5173"]

    # Local datasets and raw provider snapshots (git-ignored).
    data_dir: Path = REPO_ROOT / "data"


@lru_cache
def get_settings() -> Settings:
    return Settings()
