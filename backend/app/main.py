from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.eligibility import router as eligibility_router
from app.api.routes.health import router as health_router
from app.api.routes.policy_review import router as policy_review_router
from app.api.routes.retrieval import router as retrieval_router
from app.api.routes.schemes import router as schemes_router
from app.core.config import Settings, get_settings
from app.core.errors import install_exception_handlers
from app.core.oidc_auth import build_reviewer_identity_provider
from app.schemas.health import HealthResponse
from app.services.rag import RAGService


def create_app(settings: Settings | None = None) -> FastAPI:
    runtime_settings = settings or get_settings()
    application = FastAPI(
        title=runtime_settings.app_name,
        version=runtime_settings.app_version,
        description="Backend API for the SurakshaSetu benefits guidance platform.",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=runtime_settings.cors_allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Accept", "Content-Type"],
    )
    application.state.settings = runtime_settings
    application.state.reviewer_identity_provider = build_reviewer_identity_provider(runtime_settings)
    try:
        application.state.rag_service = RAGService(
            runtime_settings.rag_index_dir,
            model_name=runtime_settings.rag_embedding_model,
        )
    except (OSError, RuntimeError, ValueError):
        # A damaged or model-mismatched RAG index must not take down deterministic APIs.
        application.state.rag_service = None

    @application.middleware("http")
    async def attach_request_id(request: Request, call_next):
        request.state.request_id = str(uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    install_exception_handlers(application)

    @application.get("/health", response_model=HealthResponse, tags=["health"])
    def root_health() -> HealthResponse:
        return HealthResponse(
            status="healthy",
            service=runtime_settings.service_name,
            version=runtime_settings.app_version,
        )

    application.include_router(health_router, prefix=runtime_settings.api_v1_prefix)
    application.include_router(eligibility_router, prefix=runtime_settings.api_v1_prefix)
    application.include_router(policy_review_router, prefix=runtime_settings.api_v1_prefix)
    application.include_router(schemes_router, prefix=runtime_settings.api_v1_prefix)
    application.include_router(retrieval_router, prefix=runtime_settings.api_v1_prefix)
    return application


app = create_app()
