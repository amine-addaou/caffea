"""Let the scheduler discover active cafes without granting runtime-wide table access."""

from alembic import op

revision = "20261226_0015"
down_revision = "20261226_0014"
branch_labels = None
depends_on = None

_TABLES = ("organizations", "organization_memberships", "roles")

_DISCOVERY_QUERY = """
    SELECT DISTINCT ON (o.id)
        o.id, m.user_id, o.timezone::text
    FROM public.organizations o
    JOIN public.organization_memberships m
      ON m.organization_id = o.id AND m.status = 'active'
    JOIN public.roles r
      ON r.id = m.role_id AND r.slug IN ('owner', 'general_manager')
    WHERE o.status = 'active'
      AND COALESCE((o.enabled_modules->>'automation_engine')::boolean, true)
    ORDER BY o.id, (CASE WHEN r.slug = 'owner' THEN 0 ELSE 1 END), m.created_at ASC
"""


def upgrade() -> None:
    for table in _TABLES:
        op.execute(
            f"""
            CREATE POLICY scheduler_discovery_read ON public.{table}
            FOR SELECT TO CURRENT_USER
            USING (pg_catalog.current_setting('app.scheduler_discovery', true) = 'on');
            """
        )
    # The migrator can set a transaction-local custom GUC, even on installations
    # that disallow an unregistered GUC in the function's DDL SET clause.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.list_active_automation_tenants()
        RETURNS TABLE(organization_id uuid, owner_user_id uuid, timezone text)
        LANGUAGE plpgsql
        VOLATILE
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
        DECLARE
            previous_discovery text := current_setting('app.scheduler_discovery', true);
        BEGIN
            PERFORM set_config('app.scheduler_discovery', 'on', true);
            RETURN QUERY
            /* discovery query */;
            PERFORM set_config('app.scheduler_discovery', COALESCE(previous_discovery, ''), true);
        END;
        $$;
        """.replace("/* discovery query */", _DISCOVERY_QUERY)
    )
    op.execute(
        "REVOKE EXECUTE ON FUNCTION public.list_active_automation_tenants() FROM PUBLIC"
    )


def downgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.list_active_automation_tenants()
        RETURNS TABLE(organization_id uuid, owner_user_id uuid, timezone text)
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public
        AS $$
        /* discovery query */;
        $$;
        """.replace("/* discovery query */", _DISCOVERY_QUERY)
    )
    op.execute("GRANT EXECUTE ON FUNCTION public.list_active_automation_tenants() TO PUBLIC")
    for table in _TABLES:
        op.execute(f"DROP POLICY scheduler_discovery_read ON public.{table};")
