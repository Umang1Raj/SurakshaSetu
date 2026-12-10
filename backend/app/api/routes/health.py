from fastapi import APIRouter, Request

from app.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Check API health")
def get_health(request: Request) -> HealthResponse:
    """Return process-level health without depending on external services."""
    settings = request.app.state.settings
    return HealthResponse(
        status="healthy",
        service=settings.service_name,
        version=settings.app_version,
    )
