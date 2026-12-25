"""Append-only security and operational audit logging service."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import request_id_ctx, sanitize_log_payload
from app.models.audit import AuditLog


async def record_audit_event(
    db: AsyncSession,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    organization_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    actor_user_id: uuid.UUID | None = None,
    status: str = "success",
    ip_address: str | None = None,
    user_agent: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Persist an append-only audit entry with sensitive keys stripped automatically."""
    safe_details = sanitize_log_payload(details or {})
    entry = AuditLog(
        organization_id=organization_id,
        branch_id=branch_id,
        actor_user_id=actor_user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        status=status,
        ip_address=ip_address,
        user_agent=user_agent[:512] if user_agent else None,
        request_id=request_id_ctx.get(),
        details=safe_details if isinstance(safe_details, dict) else {},
    )
    db.add(entry)
    await db.flush()
    return entry
