from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "backend" / "alembic.ini"


def migrate(url: str, monkeypatch, target: str = "head") -> None:
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    try:
        command.upgrade(Config(str(ALEMBIC_INI)), target)
    finally:
        get_settings.cache_clear()


@pytest.fixture
def migrate_to(monkeypatch):
    """Migrate a database URL to an Alembic revision: ``migrate_to(url, "0002")``."""
    return lambda url, target="head": migrate(url, monkeypatch, target)


@pytest.fixture
def db(tmp_path, monkeypatch):
    """Session factory for a fresh SQLite database migrated to head."""
    url = f"sqlite:///{tmp_path / 'ingest.db'}"
    migrate(url, monkeypatch)
    engine = create_engine(url)
    yield sessionmaker(bind=engine)
    engine.dispose()
