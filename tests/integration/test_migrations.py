"""Verifies the Alembic chain applies cleanly. Uses SQLite so no PostgreSQL server is needed;
run `alembic upgrade head` against PostgreSQL separately (see README)."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app.core.config import get_settings

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "backend" / "alembic.ini"


def test_upgrade_head_applies_baseline(tmp_path, monkeypatch):
    db_file = tmp_path / "migrate.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    get_settings.cache_clear()
    try:
        command.upgrade(Config(str(ALEMBIC_INI)), "head")
        with create_engine(f"sqlite:///{db_file}").connect() as connection:
            version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
        assert version == "0001"
    finally:
        get_settings.cache_clear()
