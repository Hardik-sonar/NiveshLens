"""Baseline: empty schema.

Domain tables (instruments, market_bars, ...) are added in Phase 2 and later.
This revision exists so the migration chain and database connectivity can be verified.

Revision ID: 0001
Revises:
Create Date: 2026-10-21
"""
from collections.abc import Sequence

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
