"""Provider-independent, deny-by-default authenticated reviewer identity interface."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from fastapi import HTTPException, Request, status

from app.core.config import get_settings


class ReviewerRole(StrEnum):
    POLICY_AUTHOR = "policy_author"
    POLICY_REVIEWER = "policy_reviewer"
    POLICY_APPROVER = "policy_approver"
    POLICY_ADMIN = "policy_admin"
    READ_ONLY_AUDITOR = "read_only_auditor"


@dataclass(frozen=True, slots=True)
class ReviewerPrincipal:
    subject_id: str
    issuer: str
    roles: frozenset[ReviewerRole]
    allowed_scopes: frozenset[str]
    authenticated_at: datetime
    request_id: str | None = None
    is_test_identity: bool = False

    def has_any_role(self, *roles: ReviewerRole) -> bool:
        return bool(self.roles & set(roles))

    def can_access_scope(self, scope: str) -> bool:
        return "*" in self.allowed_scopes or scope in self.allowed_scopes


class ReviewerIdentityProvider(Protocol):
    """Interface for extracting a verified server-side reviewer principal."""

    def resolve_principal(self, request: Request) -> ReviewerPrincipal | None:
        ...


class DenyByDefaultIdentityProvider:
    """Default provider when no trusted IdP/SSO integration is configured."""

    def resolve_principal(self, request: Request) -> ReviewerPrincipal | None:
        return None


def require_reviewer_principal(request: Request) -> ReviewerPrincipal:
    """FastAPI dependency enforcing authenticated reviewer identity."""
    provider: ReviewerIdentityProvider = getattr(
        request.app.state,
        "reviewer_identity_provider",
        DenyByDefaultIdentityProvider(),
    )
    principal = provider.resolve_principal(request)
    if principal is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated reviewer identity is required; no trusted identity provider is configured.",
        )
    settings = getattr(request.app.state, "settings", None) or get_settings()
    if principal.is_test_identity and settings.environment != "test":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Test reviewer identities are forbidden outside the test environment.",
        )
    req_id = getattr(request.state, "request_id", None)
    if req_id and principal.request_id != req_id:
        return ReviewerPrincipal(
            subject_id=principal.subject_id,
            issuer=principal.issuer,
            roles=principal.roles,
            allowed_scopes=principal.allowed_scopes,
            authenticated_at=principal.authenticated_at,
            request_id=req_id,
            is_test_identity=principal.is_test_identity,
        )
    return principal


def authorize_reviewer(
    principal: ReviewerPrincipal,
    *,
    required_roles: tuple[ReviewerRole, ...],
    scope: str | None = None,
) -> None:
    if not principal.has_any_role(*required_roles):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Reviewer lacks required role for this operation.",
        )
    if scope is not None and not principal.can_access_scope(scope):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Reviewer is not authorized for policy scope {scope!r}.",
        )
