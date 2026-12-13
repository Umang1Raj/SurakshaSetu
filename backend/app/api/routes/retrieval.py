"""RAG evidence retrieval API; this route never evaluates eligibility."""
from fastapi import APIRouter, HTTPException, Request
from app.schemas.retrieval import RetrievalQueryRequest, RetrievalQueryResponse

router = APIRouter(prefix="/retrieval", tags=["retrieval"])

@router.post("/query", response_model=RetrievalQueryResponse, summary="Retrieve source-backed scheme evidence")
def query_retrieval(payload: RetrievalQueryRequest, request: Request) -> RetrievalQueryResponse:
    service = getattr(request.app.state, "rag_service", None)
    if service is None:
        raise HTTPException(status_code=503, detail="Retrieval service is not ready.")
    try:
        result = service.query(payload.query, top_k=payload.top_k,
            include_unverified=payload.include_unverified, scheme_id=payload.scheme_id)
    except (ValueError, RuntimeError) as error:
        raise HTTPException(status_code=503, detail="Retrieval service is not ready.") from error
    return RetrievalQueryResponse.model_validate(result)
