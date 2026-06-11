import logging

from fastapi import APIRouter, Response, status
from sqlalchemy import text

from app.core.config import settings
from app.db.session import engine
from app.services.object_storage import ObjectStorageService

router = APIRouter(tags=["health"])

logger = logging.getLogger(__name__)


@router.get("/health")
def health_check() -> dict:
    """Liveness probe: process is up. Safe to expose publicly."""
    return {
        "status": "ok",
        "service": "api",
        "environment": settings.app_env,
    }


@router.get("/health/ready")
def readiness_check(response: Response) -> dict:
    """Readiness probe: verifies the database and object storage are reachable."""
    checks: dict[str, str] = {}

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        logger.exception("Readiness check failed: database")
        checks["database"] = "error"

    try:
        ObjectStorageService().client.head_bucket(Bucket=settings.s3_bucket)
        checks["object_storage"] = "ok"
    except Exception:
        logger.exception("Readiness check failed: object storage")
        checks["object_storage"] = "error"

    healthy = all(value == "ok" for value in checks.values())
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return {"status": "ok" if healthy else "degraded", "checks": checks}
