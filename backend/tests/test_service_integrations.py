"""Tests for optional external service clients, AI orchestration, language gateway, and integration status."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.routes.integrations import get_ai_client, get_language_client, get_rag_client
from app.main import app
from app.schemas.integrations import (
    RagQueryRequest,
    ServiceHealthState,
    SttTranscribeRequest,
    TranslateRequest,
    TtsSynthesizeRequest,
)
from app.services.integration_clients import (
    AiReasoningClient,
    LanguageServiceClient,
    RagServiceClient,
    ServiceResponseValidationError,
    ServiceUnavailableError,
)


@pytest.mark.anyio
async def test_unconfigured_clients_report_not_configured_and_raise_unavailable() -> None:
    rag = RagServiceClient(None, timeout_seconds=2.0)
    ai = AiReasoningClient(None, timeout_seconds=2.0)
    lang = LanguageServiceClient(None, timeout_seconds=2.0)

    assert await rag.check_health() is ServiceHealthState.NOT_CONFIGURED
    assert await ai.check_health() is ServiceHealthState.NOT_CONFIGURED
    assert await lang.check_health() is ServiceHealthState.NOT_CONFIGURED

    with pytest.raises(ServiceUnavailableError):
        await rag.query(RagQueryRequest(query="PMAY"))


@pytest.mark.anyio
async def test_client_timeout_and_invalid_json_handling() -> None:
    def timeout_handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    rag_timeout = RagServiceClient("https://rag.invalid", timeout_seconds=1.0, transport=httpx.MockTransport(timeout_handler))
    assert await rag_timeout.check_health() is ServiceHealthState.CONFIGURED_BUT_UNAVAILABLE
    with pytest.raises(ServiceUnavailableError):
        await rag_timeout.query(RagQueryRequest(query="PMAY"))

    def bad_schema_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"unexpected": "shape"})

    rag_bad = RagServiceClient("https://rag.invalid", timeout_seconds=1.0, transport=httpx.MockTransport(bad_schema_handler))
    with pytest.raises(ServiceResponseValidationError):
        await rag_bad.query(RagQueryRequest(query="PMAY"))


def test_integration_status_endpoint_with_mixed_states() -> None:
    def healthy(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"status": "ok"})

    def failing(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"status": "down"})

    app.dependency_overrides[get_rag_client] = lambda: RagServiceClient("https://rag.invalid", timeout_seconds=1.0, transport=httpx.MockTransport(healthy))
    app.dependency_overrides[get_ai_client] = lambda: AiReasoningClient("https://ai.invalid", timeout_seconds=1.0, transport=httpx.MockTransport(failing))
    app.dependency_overrides[get_language_client] = lambda: LanguageServiceClient(None, timeout_seconds=1.0)

    try:
        client = TestClient(app)
        resp = client.get("/api/v1/integrations/status")
        assert resp.status_code == 200
        assert resp.json() == {
            "ai_reasoning": "CONFIGURED_BUT_UNAVAILABLE",
            "rag": "CONFIGURED_AND_HEALTHY",
            "language": "NOT_CONFIGURED",
        }
    finally:
        app.dependency_overrides.clear()


def test_assistant_query_grounds_citations_and_flags_unverified_sources() -> None:
    def rag_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "chunks": [
                    {
                        "text": "EWS income limit is up to Rs 3 lakh.",
                        "source_id": "SRC-PMAY-1",
                        "document_title": "PMAY-U 2.0 Guidelines",
                        "source_url": "https://pmay-urban.gov.in/guidelines.pdf",
                        "page_number": 4,
                        "verification_status": "unverified",
                        "score": 0.92,
                    }
                ]
            },
        )

    def ai_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "answer": "EWS households have income up to Rs 3 lakh.",
                "citations": [
                    {
                        "source_id": "SRC-PMAY-1",
                        "title": "PMAY-U 2.0 Guidelines",
                        "url": "https://pmay-urban.gov.in/guidelines.pdf",
                        "page_number": 4,
                        "verification_status": "unverified",
                    },
                    {
                        "source_id": "HALLUCINATED-SRC",
                        "title": "Fake Source",
                        "url": "https://fake.invalid",
                        "verification_status": "verified",
                    },
                ],
                "limitations": ["Preliminary explanation only."],
            },
        )

    app.dependency_overrides[get_rag_client] = lambda: RagServiceClient("https://rag.invalid", timeout_seconds=1.0, transport=httpx.MockTransport(rag_handler))
    app.dependency_overrides[get_ai_client] = lambda: AiReasoningClient("https://ai.invalid", timeout_seconds=1.0, transport=httpx.MockTransport(ai_handler))

    try:
        client = TestClient(app)
        resp = client.post("/api/v1/assistant/query", json={"question": "What is EWS limit?", "scheme_id": "SCH-IN-PMAYU2-0001"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["explanation_available"] is True
        assert body["rag_available"] is True
        assert body["authoritative_eligibility_decision"] is False
        assert [c["source_id"] for c in body["citations"]] == ["SRC-PMAY-1"]
        assert any("unverified" in item.lower() for item in body["limitations"])
    finally:
        app.dependency_overrides.clear()


def test_assistant_query_does_not_call_llm_when_rag_unavailable() -> None:
    app.dependency_overrides[get_rag_client] = lambda: RagServiceClient(None, timeout_seconds=1.0)
    app.dependency_overrides[get_ai_client] = lambda: AiReasoningClient("https://ai.invalid", timeout_seconds=1.0)

    try:
        client = TestClient(app)
        resp = client.post("/api/v1/assistant/query", json={"question": "Am I eligible?"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["rag_available"] is False
        assert body["explanation_available"] is False
        assert body["answer"] is None
        assert body["authoritative_eligibility_decision"] is False
    finally:
        app.dependency_overrides.clear()


def test_language_gateway_requires_consent_and_confirmation() -> None:
    def lang_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/stt/transcribe":
            return httpx.Response(200, json={"transcript": "ನಮಸ್ಕಾರ", "language": "kn", "requires_confirmation": False})
        if request.url.path == "/api/v1/translate":
            return httpx.Response(200, json={"translated_text": "Hello"})
        if request.url.path == "/api/v1/tts/synthesize":
            return httpx.Response(200, json={"audio_base64": "AAAA", "content_type": "audio/wav"})
        return httpx.Response(200, json={"supported_languages": ["en", "hi", "kn"], "stt_available": True, "translation_available": True, "tts_available": True})

    app.dependency_overrides[get_language_client] = lambda: LanguageServiceClient("https://lang.invalid", timeout_seconds=1.0, transport=httpx.MockTransport(lang_handler))

    try:
        client = TestClient(app)
        no_consent = client.post(
            "/api/v1/languages/stt/transcribe",
            json={"language": "kn", "audio_base64": "AAAA", "audio_format": "wav", "consent_granted": False},
        )
        assert no_consent.status_code == 400

        with_consent = client.post(
            "/api/v1/languages/stt/transcribe",
            json={"language": "kn", "audio_base64": "AAAA", "audio_format": "wav", "consent_granted": True},
        )
        assert with_consent.status_code == 200
        assert with_consent.json()["requires_confirmation"] is True

        tr = client.post("/api/v1/languages/translate", json={"text": "Hello", "source_language": "en", "target_language": "hi"})
        assert tr.status_code == 200
        assert tr.json()["translated_text"] == "Hello"
    finally:
        app.dependency_overrides.clear()
