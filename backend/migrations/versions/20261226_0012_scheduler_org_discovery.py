"""Add RLS-safe tenant discovery function for the 24/7 autonomous automation scheduler.

Revision ID: 20261226_0012
Revises: 20261225_0011
Create Date: 2026-12-26 16:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "20261226_0012"
down_revision: str | Sequence[str] | None = "20261225_0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.list_active_automation_tenants()
        RETURNS TABLE(organization_id uuid, owner_user_id uuid, timezone text)
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public
        AS $$
            SELECT DISTINCT ON (o.id)
                o.id AS organization_id,
                m.user_id AS owner_user_id,
                o.timezone::text AS timezone
            FROM public.organizations o
            JOIN public.organization_memberships m
              ON m.organization_id = o.id AND m.status = 'active'
            JOIN public.roles r
              ON r.id = m.role_id AND r.slug IN ('owner', 'general_manager')
            WHERE o.status = 'active'
              AND COALESCE((o.enabled_modules->>'automation_engine')::boolean, true) = true
            ORDER BY o.id, (CASE WHEN r.slug = 'owner' THEN 0 ELSE 1 END), m.created_at ASC;
        $$;
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_runtime') THEN
                GRANT EXECUTE ON FUNCTION public.list_active_automation_tenants() TO app_runtime;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS public.list_active_automation_tenants();")
