"""Pydantic v2 contracts for external AI reasoning, RAG retrieval, and language services."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class StrictIntegrationModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ServiceHealthState(str, Enum):
    CONFIGURED_AND_HEALTHY = "CONFIGURED_AND_HEALTHY"
    CONFIGURED_BUT_UNAVAILABLE = "CONFIGURED_BUT_UNAVAILABLE"
    NOT_CONFIGURED = "NOT_CONFIGURED"


class IntegrationStatusResponse(StrictIntegrationModel):
    ai_reasoning: ServiceHealthState
    rag: ServiceHealthState
    language: ServiceHealthState


class RetrievedChunk(StrictIntegrationModel):
    text: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    document_title: str = Field(min_length=1)
    source_url: str = Field(min_length=1)
    page_number: int | None = None
    verification_status: str = Field(default="unverified", min_length=1)
    score: float | None = None


class RagQueryRequest(StrictIntegrationModel):
    query: str = Field(min_length=1, max_length=2000)
    scheme_id: str | None = None
    top_k: int = Field(default=5, ge=1, le=20)


class RagQueryResponse(StrictIntegrationModel):
    chunks: list[RetrievedChunk] = Field(default_factory=list)


class AiCitation(StrictIntegrationModel):
    source_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    url: str = Field(min_length=1)
    page_number: int | None = None
    verification_status: str = Field(default="unverified", min_length=1)


class AiExplainRequest(StrictIntegrationModel):
    question: str = Field(min_length=1, max_length=2000)
    scheme_id: str | None = None
    scheme_context: dict[str, Any] | None = None
    eligibility_result: dict[str, Any] | None = None
    retrieved_sources: list[RetrievedChunk] = Field(default_factory=list)


class AiExplainResponse(StrictIntegrationModel):
    answer: str = Field(min_length=1)
    citations: list[AiCitation] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    model_metadata: dict[str, Any] | None = None


class AssistantQueryRequest(StrictIntegrationModel):
    question: str = Field(min_length=1, max_length=2000)
    scheme_id: str | None = None
    top_k: int = Field(default=5, ge=1, le=20)


class AssistantQueryResponse(StrictIntegrationModel):
    question: str
    scheme_id: str | None = None
    answer: str | None = None
    explanation_available: bool
    rag_available: bool
    citations: list[AiCitation] = Field(default_factory=list)
    retrieved_sources: list[RetrievedChunk] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    authoritative_eligibility_decision: bool = False


class LanguageCapabilitiesResponse(StrictIntegrationModel):
    supported_languages: list[str] = Field(default_factory=list)
    stt_available: bool = False
    translation_available: bool = False
    tts_available: bool = False


class SttTranscribeRequest(StrictIntegrationModel):
    language: str = Field(pattern=r"^(en|hi|kn)$")
    audio_base64: str = Field(min_length=1, max_length=5_000_000)
    audio_format: str = Field(pattern=r"^(wav|mp3|ogg|webm)$")
    consent_granted: bool


class SttTranscribeResponse(StrictIntegrationModel):
    transcript: str
    language: str
    requires_confirmation: bool = True


class TranslateRequest(StrictIntegrationModel):
    text: str = Field(min_length=1, max_length=5000)
    source_language: str = Field(pattern=r"^(en|hi|kn)$")
    target_language: str = Field(pattern=r"^(en|hi|kn)$")


class TranslateResponse(StrictIntegrationModel):
    translated_text: str


class TtsSynthesizeRequest(StrictIntegrationModel):
    text: str = Field(min_length=1, max_length=5000)
    language: str = Field(pattern=r"^(en|hi|kn)$")


class TtsSynthesizeResponse(StrictIntegrationModel):
    audio_base64: str
    content_type: str
