"""Allow the scheduler discovery function to read its tenant metadata under RLS."""

from alembic import op

revision = "20261227_0014"
down_revision = "20261226_0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The existing SECURITY DEFINER function and these tables share the migration role.
    # The app role can execute the function but does not receive its metadata policies.
    op.execute(
        "REVOKE EXECUTE ON FUNCTION public.list_active_automation_tenants() FROM PUBLIC"
    )
    op.execute(
        """
        CREATE POLICY organizations_scheduler_discovery ON public.organizations
        FOR SELECT TO CURRENT_USER
        USING (
            status = 'active'
            AND COALESCE((enabled_modules->>'automation_engine')::boolean, true)
        )
        """
    )
    op.execute(
        """
        CREATE POLICY memberships_scheduler_discovery ON public.organization_memberships
        FOR SELECT TO CURRENT_USER
        USING (status = 'active')
        """
    )
    op.execute(
        """
        CREATE POLICY roles_scheduler_discovery ON public.roles
        FOR SELECT TO CURRENT_USER
        USING (slug IN ('owner', 'general_manager'))
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY roles_scheduler_discovery ON public.roles")
    op.execute("DROP POLICY memberships_scheduler_discovery ON public.organization_memberships")
    op.execute("DROP POLICY organizations_scheduler_discovery ON public.organizations")
    op.execute("GRANT EXECUTE ON FUNCTION public.list_active_automation_tenants() TO PUBLIC")
