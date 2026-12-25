"""Authentication, CSRF, RBAC, branch-scope, and step-up authorization dependencies."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ForbiddenError, TenantContextMissingError, UnauthorizedError
from app.database.session import apply_rls_context, db_session
from app.models.identity import Session, User
from app.models.tenant import OrganizationMembership, Role, RolePermission
from app.security.rate_limit import RateLimiter
from app.security.tokens import constant_time_equals, hash_token
from app.services.audit_service import record_audit_event

STATE_CHANGING_METHODS: frozenset[str] = frozenset({"POST", "PUT", "PATCH", "DELETE"})

_rate_limiter: RateLimiter | None = None


def get_rate_limiter() -> RateLimiter:
    """Return process-wide sliding-window rate limiter."""
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = RateLimiter(get_settings())
    return _rate_limiter


def reset_rate_limiter() -> None:
    """Clear in-memory rate limit buckets (used in test suites)."""
    if _rate_limiter is not None:
        _rate_limiter.reset_memory()


@dataclass(frozen=True)
class AuthPrincipal:
    """Verified security identity resolved on the backend for every authenticated request."""

    user_id: uuid.UUID
    session_id: uuid.UUID
    email: str
    full_name: str
    email_verified: bool
    mfa_enabled: bool
    step_up_active: bool
    organization_id: uuid.UUID | None
    membership_id: uuid.UUID | None
    role_slug: str | None
    all_branches: bool
    allowed_branch_ids: frozenset[uuid.UUID]
    permissions: frozenset[str]
    ip_address: str | None
    user_agent: str | None


def extract_client_meta(request: Request) -> tuple[str | None, str | None]:
    """Extract client IP and User-Agent safely."""
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    return ip, ua[:512] if ua else None


def _extract_raw_session_token(request: Request, settings: Settings) -> tuple[str | None, bool]:
    """Return (raw_token, used_cookie). Supports HttpOnly cookie and Bearer token."""
    cookie_token = request.cookies.get(settings.session_cookie_name)
    if cookie_token:
        return cookie_token, True
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token, False
    return None, False


async def get_current_principal(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> AuthPrincipal:
    """Resolve and strictly verify the authenticated session, CSRF token, and active org RBAC."""
    raw_token, used_cookie = _extract_raw_session_token(request, settings)
    if not raw_token:
        raise UnauthorizedError("Authentication session is missing.")

    token_digest = hash_token(raw_token)
    now = datetime.now(UTC)
    ip_address, user_agent = extract_client_meta(request)

    async with db_session() as db:
        stmt = (
            select(Session)
            .options(selectinload(Session.user))
            .where(Session.token_hash == token_digest)
        )
        session_row = (await db.execute(stmt)).scalar_one_or_none()

        if (
            session_row is None
            or session_row.revoked_at is not None
            or session_row.expires_at <= now
        ):
            raise UnauthorizedError("Authentication session is invalid or expired.")

        user: User | None = session_row.user
        if user is None or not user.is_active:
            raise UnauthorizedError("User account is inactive.")

        # Enforce double-submit CSRF token on state-changing cookie-authenticated requests
        if used_cookie and request.method.upper() in STATE_CHANGING_METHODS:
            csrf_header = request.headers.get("x-csrf-token", "").strip()
            if not csrf_header or not constant_time_equals(
                hash_token(csrf_header), session_row.csrf_token_hash
            ):
                raise ForbiddenError("Missing or invalid CSRF token.")

        step_up_cutoff = now - timedelta(minutes=settings.step_up_ttl_minutes)
        step_up_active = (
            session_row.step_up_verified_at is not None
            and session_row.step_up_verified_at >= step_up_cutoff
        )

        org_id = session_row.active_organization_id
        membership_id: uuid.UUID | None = None
        role_slug: str | None = None
        all_branches = False
        allowed_branch_ids: frozenset[uuid.UUID] = frozenset()
        permissions: frozenset[str] = frozenset()

        if org_id is not None:
            await apply_rls_context(db, user_id=user.id, organization_id=org_id)
            m_stmt = (
                select(OrganizationMembership)
                .options(
                    selectinload(OrganizationMembership.role)
                    .selectinload(Role.role_permissions)
                    .selectinload(RolePermission.permission),
                    selectinload(OrganizationMembership.branch_scopes),
                )
                .where(
                    OrganizationMembership.organization_id == org_id,
                    OrganizationMembership.user_id == user.id,
                    OrganizationMembership.status == "active",
                )
            )
            membership = (await db.execute(m_stmt)).scalar_one_or_none()
            if membership is None:
                # Membership was revoked or suspended: clear active org on session immediately
                session_row.active_organization_id = None
                org_id = None
            else:
                membership_id = membership.id
                role_slug = membership.role.slug
                all_branches = membership.all_branches
                allowed_branch_ids = frozenset(bs.branch_id for bs in membership.branch_scopes)
                permissions = frozenset(
                    rp.permission.code for rp in membership.role.role_permissions
                )

        return AuthPrincipal(
            user_id=user.id,
            session_id=session_row.id,
            email=user.email,
            full_name=user.full_name,
            email_verified=user.email_verified_at is not None,
            mfa_enabled=user.mfa_enabled,
            step_up_active=step_up_active,
            organization_id=org_id,
            membership_id=membership_id,
            role_slug=role_slug,
            all_branches=all_branches,
            allowed_branch_ids=allowed_branch_ids,
            permissions=permissions,
            ip_address=ip_address,
            user_agent=user_agent,
        )


def require_org_principal(
    principal: AuthPrincipal = Depends(get_current_principal),
) -> AuthPrincipal:
    """Require an active organization context bound to the authenticated session."""
    if principal.organization_id is None or principal.membership_id is None:
        raise TenantContextMissingError()
    return principal


def require_permission(
    permission_code: str,
) -> Callable[..., Coroutine[Any, Any, AuthPrincipal]]:
    """Return a dependency enforcing a specific granular permission on the backend."""

    async def _guard(
        principal: AuthPrincipal = Depends(require_org_principal),
    ) -> AuthPrincipal:
        if permission_code not in principal.permissions:
            async with db_session(
                user_id=principal.user_id, organization_id=principal.organization_id
            ) as db:
                await record_audit_event(
                    db,
                    action="rbac.permission_denied",
                    resource_type="permission",
                    resource_id=permission_code,
                    organization_id=principal.organization_id,
                    actor_user_id=principal.user_id,
                    status="denied",
                    ip_address=principal.ip_address,
                    user_agent=principal.user_agent,
                    details={"required_permission": permission_code, "role": principal.role_slug},
                )
            raise ForbiddenError(f"Missing required permission: {permission_code}")
        return principal

    return _guard


def require_step_up(
    principal: AuthPrincipal = Depends(get_current_principal),
) -> AuthPrincipal:
    """Require recent re-authentication for sensitive operations (e.g., MFA disable, removal)."""
    if not principal.step_up_active:
        raise AppError(
            code="step_up_required",
            title="Re-Authentication Required",
            detail="Please confirm your password or MFA code before performing this action.",
            status_code=403,
        )
    return principal
