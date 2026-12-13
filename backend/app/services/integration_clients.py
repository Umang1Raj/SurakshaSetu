"""Reusable async HTTP clients for optional external AI, RAG, and language services."""

from __future__ import annotations

from typing import Any

import httpx
from pydantic import ValidationError

from app.schemas.integrations import (
    AiExplainRequest,
    AiExplainResponse,
    LanguageCapabilitiesResponse,
    RagQueryRequest,
    RagQueryResponse,
    ServiceHealthState,
    SttTranscribeRequest,
    SttTranscribeResponse,
    TranslateRequest,
    TranslateResponse,
    TtsSynthesizeRequest,
    TtsSynthesizeResponse,
)


class ServiceUnavailableError(RuntimeError):
    """Raised when an external service is unconfigured, unreachable, or times out."""


class ServiceResponseValidationError(RuntimeError):
    """Raised when an external service returns an invalid or unexpected payload."""


class _BaseServiceClient:
    def __init__(
        self,
        base_url: str | None,
        *,
        timeout_seconds: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/") if base_url else None
        self.timeout_seconds = timeout_seconds
        self._transport = transport

    @property
    def is_configured(self) -> bool:
        return bool(self.base_url)

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self.base_url or "",
            timeout=self.timeout_seconds,
            transport=self._transport,
        )

    async def check_health(self) -> ServiceHealthState:
        if not self.is_configured:
            return ServiceHealthState.NOT_CONFIGURED
        try:
            async with self._client() as client:
                resp = await client.get("/health")
            if resp.status_code == 200:
                return ServiceHealthState.CONFIGURED_AND_HEALTHY
            return ServiceHealthState.CONFIGURED_BUT_UNAVAILABLE
        except (httpx.HTTPError, ValueError):
            return ServiceHealthState.CONFIGURED_BUT_UNAVAILABLE

    async def _post_json(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.is_configured:
            raise ServiceUnavailableError("Service is not configured")
        try:
            async with self._client() as client:
                resp = await client.post(path, json=payload)
        except httpx.HTTPError as exc:
            raise ServiceUnavailableError(f"Service request failed: {exc.__class__.__name__}") from exc
        if resp.status_code >= 400:
            raise ServiceUnavailableError(f"Service returned HTTP {resp.status_code}")
        try:
            data = resp.json()
        except ValueError as exc:
            raise ServiceResponseValidationError("Service returned invalid JSON") from exc
        if not isinstance(data, dict):
            raise ServiceResponseValidationError("Service returned non-object JSON")
        return data

    async def _get_json(self, path: str) -> dict[str, Any]:
        if not self.is_configured:
            raise ServiceUnavailableError("Service is not configured")
        try:
            async with self._client() as client:
                resp = await client.get(path)
        except httpx.HTTPError as exc:
            raise ServiceUnavailableError(f"Service request failed: {exc.__class__.__name__}") from exc
        if resp.status_code >= 400:
            raise ServiceUnavailableError(f"Service returned HTTP {resp.status_code}")
        try:
            data = resp.json()
        except ValueError as exc:
            raise ServiceResponseValidationError("Service returned invalid JSON") from exc
        if not isinstance(data, dict):
            raise ServiceResponseValidationError("Service returned non-object JSON")
        return data


class RagServiceClient(_BaseServiceClient):
    async def query(self, request: RagQueryRequest) -> RagQueryResponse:
        data = await self._post_json("/api/v1/retrieval/query", request.model_dump(mode="json"))
        try:
            return RagQueryResponse.model_validate(data)
        except ValidationError as exc:
            raise ServiceResponseValidationError("Invalid RAG response schema") from exc


class AiReasoningClient(_BaseServiceClient):
    async def explain(self, request: AiExplainRequest) -> AiExplainResponse:
        data = await self._post_json("/api/v1/explain", request.model_dump(mode="json"))
        try:
            return AiExplainResponse.model_validate(data)
        except ValidationError as exc:
            raise ServiceResponseValidationError("Invalid AI reasoning response schema") from exc


class LanguageServiceClient(_BaseServiceClient):
    async def capabilities(self) -> LanguageCapabilitiesResponse:
        data = await self._get_json("/api/v1/languages/capabilities")
        try:
            return LanguageCapabilitiesResponse.model_validate(data)
        except ValidationError as exc:
            raise ServiceResponseValidationError("Invalid language capabilities response schema") from exc

    async def transcribe(self, request: SttTranscribeRequest) -> SttTranscribeResponse:
        data = await self._post_json("/api/v1/stt/transcribe", request.model_dump(mode="json"))
        try:
            return SttTranscribeResponse.model_validate(data)
        except ValidationError as exc:
            raise ServiceResponseValidationError("Invalid STT response schema") from exc

    async def translate(self, request: TranslateRequest) -> TranslateResponse:
        data = await self._post_json("/api/v1/translate", request.model_dump(mode="json"))
        try:
            return TranslateResponse.model_validate(data)
        except ValidationError as exc:
            raise ServiceResponseValidationError("Invalid translation response schema") from exc

    async def synthesize(self, request: TtsSynthesizeRequest) -> TtsSynthesizeResponse:
        data = await self._post_json("/api/v1/tts/synthesize", request.model_dump(mode="json"))
        try:
            return TtsSynthesizeResponse.model_validate(data)
        except ValidationError as exc:
            raise ServiceResponseValidationError("Invalid TTS response schema") from exc
