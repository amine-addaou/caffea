"""Async SQLAlchemy engine and transaction-scoped PostgreSQL RLS session helpers."""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import pool, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings, get_settings
from app.core.errors import TenantContextMissingError

current_org_id_ctx: ContextVar[uuid.UUID | None] = ContextVar("current_org_id_ctx", default=None)
current_user_id_ctx: ContextVar[uuid.UUID | None] = ContextVar("current_user_id_ctx", default=None)

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def normalize_asyncpg_url(raw_url: str) -> tuple[str, dict[str, Any]]:
    """Normalize PostgreSQL URLs (including Neon TLS URLs) for asyncpg compatibility."""
    url = raw_url.strip()
    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://") :]

    parts = urlsplit(url)
    query_pairs = parse_qsl(parts.query, keep_blank_values=True)
    connect_args: dict[str, Any] = {}
    filtered_query: list[tuple[str, str]] = []
    for key, val in query_pairs:
        lower = key.lower()
        if lower == "sslmode":
            if val.lower() in {"require", "verify-ca", "verify-full", "prefer"}:
                connect_args["ssl"] = "require"
            continue
        if lower == "channel_binding":
            continue
        filtered_query.append((key, val))

    if "-pooler." in parts.netloc or os.environ.get("VERCEL") == "1":
        connect_args["statement_cache_size"] = 0

    normalized = urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(filtered_query), parts.fragment)
    )
    return normalized, connect_args


def build_async_engine(settings: Settings) -> AsyncEngine:
    """Create an asyncpg-backed SQLAlchemy engine configured for safe pooling."""
    effective_url = settings.app_runtime_database_url or settings.database_url
    db_url, connect_args = normalize_asyncpg_url(effective_url)
    if os.environ.get("VERCEL") == "1":
        return create_async_engine(
            db_url,
            echo=settings.db_echo,
            poolclass=pool.NullPool,
            connect_args=connect_args,
        )
    return create_async_engine(
        db_url,
        echo=settings.db_echo,
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout_seconds,
        connect_args=connect_args,
    )


def get_engine() -> AsyncEngine:
    """Lazily initialize and return the process-wide async engine."""
    global _engine, _session_factory
    if _engine is None:
        settings = get_settings()
        _engine = build_async_engine(settings)
        _session_factory = async_sessionmaker(
            bind=_engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return the initialized async session factory."""
    if _session_factory is None:
        get_engine()
    assert _session_factory is not None
    return _session_factory


async def dispose_engine() -> None:
    """Cleanly close all pooled connections during application shutdown."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_factory = None


async def apply_rls_tenant_scope(session: AsyncSession, organization_id: uuid.UUID) -> None:
    """Bind PostgreSQL transaction-local RLS parameter app.current_org_id.

    Uses is_local=true so the parameter automatically clears at transaction end,
    preventing tenant context leakage across asyncpg connection pools.
    """
    await session.execute(
        text("SELECT set_config('app.current_org_id', :org_id, true)"),
        {"org_id": str(organization_id)},
    )


async def apply_rls_user_scope(session: AsyncSession, user_id: uuid.UUID) -> None:
    """Bind PostgreSQL transaction-local RLS parameter app.current_user_id."""
    await session.execute(
        text("SELECT set_config('app.current_user_id', :user_id, true)"),
        {"user_id": str(user_id)},
    )


async def apply_rls_supplier_scope(session: AsyncSession, supplier_id: uuid.UUID) -> None:
    """Bind PostgreSQL transaction-local RLS parameter app.current_supplier_id.

    Explicitly clears app.current_org_id so a restricted supplier portal session can NEVER
    read cafe-internal tenant tables (orders, employees, inventory, audit logs, other suppliers).
    """
    await session.execute(text("SELECT set_config('app.current_org_id', '', true)"))
    await session.execute(
        text("SELECT set_config('app.current_supplier_id', :supplier_id, true)"),
        {"supplier_id": str(supplier_id)},
    )


async def apply_rls_context(
    session: AsyncSession,
    *,
    user_id: uuid.UUID | None = None,
    organization_id: uuid.UUID | None = None,
) -> None:
    """Bind both user and organization transaction-local RLS variables cleanly."""
    if user_id is not None:
        await apply_rls_user_scope(session, user_id)
    if organization_id is not None:
        await apply_rls_tenant_scope(session, organization_id)


@asynccontextmanager
async def db_session(
    *,
    user_id: uuid.UUID | None = None,
    organization_id: uuid.UUID | None = None,
) -> AsyncGenerator[AsyncSession, None]:
    """Open a transactional AsyncSession with optional transaction-local RLS context."""
    session_factory = get_session_factory()
    async with session_factory() as session, session.begin():
        await apply_rls_context(session, user_id=user_id, organization_id=organization_id)
        yield session


@asynccontextmanager
async def tenant_scoped_session(
    organization_id: uuid.UUID | None = None,
    *,
    user_id: uuid.UUID | None = None,
) -> AsyncGenerator[AsyncSession, None]:
    """Yield a transactional AsyncSession strictly bound to a verified organization_id."""
    resolved_org_id = organization_id or current_org_id_ctx.get()
    if resolved_org_id is None:
        raise TenantContextMissingError()

    resolved_user_id = user_id or current_user_id_ctx.get()
    org_token = current_org_id_ctx.set(resolved_org_id)
    user_token = current_user_id_ctx.set(resolved_user_id)
    session_factory = get_session_factory()
    try:
        async with session_factory() as session, session.begin():
            await apply_rls_context(
                session, user_id=resolved_user_id, organization_id=resolved_org_id
            )
            yield session
    finally:
        current_org_id_ctx.reset(org_token)
        current_user_id_ctx.reset(user_token)


@asynccontextmanager
async def supplier_scoped_session(
    supplier_id: uuid.UUID,
    *,
    user_id: uuid.UUID,
) -> AsyncGenerator[AsyncSession, None]:
    """Yield a transactional AsyncSession strictly bound to ONE supplier_id (zero org access)."""
    session_factory = get_session_factory()
    async with session_factory() as session, session.begin():
        await apply_rls_user_scope(session, user_id)
        await apply_rls_supplier_scope(session, supplier_id)
        yield session


async def check_database_health() -> tuple[bool, str]:
    """Verify PostgreSQL connectivity and confirm the runtime role is NOT a superuser."""
    try:
        engine = get_engine()
        async with engine.connect() as conn:
            result = await conn.execute(
                text(
                    "SELECT current_user, rolsuper, rolbypassrls "
                    "FROM pg_roles WHERE rolname = current_user"
                )
            )
            row = result.first()
            if row is None:
                return False, "Unable to inspect active database role"
            role_name, is_super, can_bypass_rls = row[0], bool(row[1]), bool(row[2])
            if is_super or can_bypass_rls:
                return (
                    False,
                    f"Insecure database role '{role_name}': superuser or bypassrls enabled",
                )
            return True, f"connected (role={role_name}, rls_enforced=true)"
    except Exception as exc:
        return False, f"unavailable ({type(exc).__name__})"
