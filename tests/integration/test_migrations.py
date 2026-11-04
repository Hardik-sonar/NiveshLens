"""Verifies the Alembic chain applies cleanly. Uses SQLite so no PostgreSQL server is needed;
run `alembic upgrade head` against PostgreSQL separately (see README)."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text

from app.core.config import get_settings

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "backend" / "alembic.ini"


MARKET_TABLES = {"instruments", "market_bars", "ingestion_runs", "quarantined_bars"}


def test_upgrade_head_then_downgrade_to_base(tmp_path, monkeypatch):
    db_file = tmp_path / "migrate.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    get_settings.cache_clear()
    config = Config(str(ALEMBIC_INI))
    head = ScriptDirectory.from_config(config).get_current_head()
    engine = create_engine(f"sqlite:///{db_file}")
    try:
        command.upgrade(config, "head")
        with engine.connect() as connection:
            version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
        assert version == head == "0003"
        assert MARKET_TABLES <= set(inspect(engine).get_table_names())

        command.downgrade(config, "base")
        assert not MARKET_TABLES & set(inspect(engine).get_table_names())
    finally:
        engine.dispose()
        get_settings.cache_clear()
