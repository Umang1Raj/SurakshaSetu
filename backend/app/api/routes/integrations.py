"""Main-application integration status, AI assistant orchestration, and language gateway routes."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.config import Settings, get_settings
from app.schemas.integrations import (
    AiExplainRequest,
    AssistantQueryRequest,
    AssistantQueryResponse,
    IntegrationStatusResponse,
    LanguageCapabilitiesResponse,
    RagQueryRequest,
    SttTranscribeRequest,
    SttTranscribeResponse,
    TranslateRequest,
    TranslateResponse,
    TtsSynthesizeRequest,
    TtsSynthesizeResponse,
)
from app.services.integration_clients import (
    AiReasoningClient,
    LanguageServiceClient,
    RagServiceClient,
    ServiceResponseValidationError,
    ServiceUnavailableError,
)

router = APIRouter(tags=["integrations"])


def get_rag_client(settings: Settings = Depends(get_settings)) -> RagServiceClient:
    return RagServiceClient(settings.rag_service_url, timeout_seconds=settings.rag_timeout_seconds)


def get_ai_client(settings: Settings = Depends(get_settings)) -> AiReasoningClient:
    return AiReasoningClient(settings.ai_reasoning_service_url, timeout_seconds=settings.ai_reasoning_timeout_seconds)


def get_language_client(settings: Settings = Depends(get_settings)) -> LanguageServiceClient:
    return LanguageServiceClient(
        settings.language_service_url,
        timeout_seconds=settings.language_service_timeout_seconds,
    )


@router.get("/integrations/status", response_model=IntegrationStatusResponse)
async def integration_status(
    rag_client: RagServiceClient = Depends(get_rag_client),
    ai_client: AiReasoningClient = Depends(get_ai_client),
    language_client: LanguageServiceClient = Depends(get_language_client),
) -> IntegrationStatusResponse:
    ai_state, rag_state, lang_state = await asyncio.gather(
        ai_client.check_health(),
        rag_client.check_health(),
        language_client.check_health(),
    )
    return IntegrationStatusResponse(
        ai_reasoning=ai_state,
        rag=rag_state,
        language=lang_state,
    )


@router.post("/assistant/query", response_model=AssistantQueryResponse)
async def assistant_query(
    payload: AssistantQueryRequest,
    rag_client: RagServiceClient = Depends(get_rag_client),
    ai_client: AiReasoningClient = Depends(get_ai_client),
) -> AssistantQueryResponse:
    try:
        rag_resp = await rag_client.query(
            RagQueryRequest(query=payload.question, scheme_id=payload.scheme_id, top_k=payload.top_k)
        )
    except (ServiceUnavailableError, ServiceResponseValidationError):
        return AssistantQueryResponse(
            question=payload.question,
            scheme_id=payload.scheme_id,
            answer=None,
            explanation_available=False,
            rag_available=False,
            citations=[],
            retrieved_sources=[],
            limitations=["RAG retrieval service is unavailable; cannot ground policy answer in official sources."],
            authoritative_eligibility_decision=False,
        )

    retrieved = rag_resp.chunks
    allowed_source_ids = {c.source_id for c in retrieved}
    limitations: list[str] = []
    if any(c.verification_status.lower() != "verified" for c in retrieved):
        limitations.append("Some retrieved sources are unverified and must not be treated as official policy.")

    try:
        ai_resp = await ai_client.explain(
            AiExplainRequest(
                question=payload.question,
                scheme_id=payload.scheme_id,
                retrieved_sources=retrieved,
            )
        )
    except (ServiceUnavailableError, ServiceResponseValidationError):
        return AssistantQueryResponse(
            question=payload.question,
            scheme_id=payload.scheme_id,
            answer=None,
            explanation_available=False,
            rag_available=True,
            citations=[],
            retrieved_sources=retrieved,
            limitations=[*limitations, "AI reasoning service is unavailable; returning retrieved sources only."],
            authoritative_eligibility_decision=False,
        )

    grounded_citations = [c for c in ai_resp.citations if c.source_id in allowed_source_ids]
    return AssistantQueryResponse(
        question=payload.question,
        scheme_id=payload.scheme_id,
        answer=ai_resp.answer,
        explanation_available=True,
        rag_available=True,
        citations=grounded_citations,
        retrieved_sources=retrieved,
        limitations=[*limitations, *ai_resp.limitations],
        authoritative_eligibility_decision=False,
    )


@router.get("/languages/capabilities", response_model=LanguageCapabilitiesResponse)
async def language_capabilities(
    language_client: LanguageServiceClient = Depends(get_language_client),
) -> LanguageCapabilitiesResponse:
    try:
        return await language_client.capabilities()
    except (ServiceUnavailableError, ServiceResponseValidationError) as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.post("/languages/stt/transcribe", response_model=SttTranscribeResponse)
async def language_stt_transcribe(
    payload: SttTranscribeRequest,
    language_client: LanguageServiceClient = Depends(get_language_client),
) -> SttTranscribeResponse:
    if not payload.consent_granted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit user consent is required before audio transcription.",
        )
    try:
        resp = await language_client.transcribe(payload)
        return resp.model_copy(update={"requires_confirmation": True})
    except (ServiceUnavailableError, ServiceResponseValidationError) as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.post("/languages/translate", response_model=TranslateResponse)
async def language_translate(
    payload: TranslateRequest,
    language_client: LanguageServiceClient = Depends(get_language_client),
) -> TranslateResponse:
    try:
        return await language_client.translate(payload)
    except (ServiceUnavailableError, ServiceResponseValidationError) as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.post("/languages/tts/synthesize", response_model=TtsSynthesizeResponse)
async def language_tts_synthesize(
    payload: TtsSynthesizeRequest,
    language_client: LanguageServiceClient = Depends(get_language_client),
) -> TtsSynthesizeResponse:
    try:
        return await language_client.synthesize(payload)
    except (ServiceUnavailableError, ServiceResponseValidationError) as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
