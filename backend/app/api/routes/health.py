import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings, get_settings
from app.db.session import get_engine
from app.schemas.health import HealthResponse, ReadinessResponse

router = APIRouter(tags=["health"])
logger = logging.getLogger(__name__)


@router.get("/health", response_model=HealthResponse, summary="Service liveness")
def health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Liveness check. Does not touch the database."""
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        timestamp=datetime.now(UTC),
    )


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    summary="Service readiness (database reachable)",
    responses={503: {"description": "Database unavailable"}},
)
def ready(engine: Engine = Depends(get_engine)) -> ReadinessResponse:
    """Readiness check. Returns 503 with a safe message if PostgreSQL is unreachable."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.warning("Database readiness check failed", exc_info=True)
        raise HTTPException(status_code=503, detail="Database unavailable.") from None
    return ReadinessResponse(status="ready", database="ok", timestamp=datetime.now(UTC))
