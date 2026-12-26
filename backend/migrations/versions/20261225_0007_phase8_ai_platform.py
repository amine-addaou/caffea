"""Phase 8: AI conversations, messages, append-only tool audit & usage ledger with RLS.

Revision ID: 20261225_0007
Revises: 20261225_0006
Create Date: 2026-12-26 00:40:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261225_0007"
down_revision: str | Sequence[str] | None = "20261225_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PHASE8_TABLES = (
    "ai_conversations",
    "ai_messages",
    "ai_tool_executions",
    "ai_usage_ledger",
)


def upgrade() -> None:
    # 1. ai_conversations
    op.create_table(
        "ai_conversations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "branch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("branches.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("response_locale", sa.String(8), nullable=False, server_default="fr"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_ai_conversations_organization_id", "ai_conversations", ["organization_id"])
    op.create_index("ix_ai_conversations_user_id", "ai_conversations", ["user_id"])
    op.create_index(
        "ix_ai_conversations_org_user_upd",
        "ai_conversations",
        ["organization_id", "user_id", "updated_at"],
    )

    # 2. ai_messages
    op.create_table(
        "ai_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "conversation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("ai_conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("agent_name", sa.String(48), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("response_locale", sa.String(8), nullable=False, server_default="fr"),
        sa.Column("provider_used", sa.String(48), nullable=True),
        sa.Column("model_used", sa.String(80), nullable=True),
        sa.Column("prompt_version", sa.String(24), nullable=True),
        sa.Column(
            "provenance",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "suggested_actions",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "security_flags",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_ai_messages_organization_id", "ai_messages", ["organization_id"])
    op.create_index("ix_ai_messages_conversation_id", "ai_messages", ["conversation_id"])
    op.create_index("ix_ai_messages_conv_created", "ai_messages", ["conversation_id", "created_at"])

    # 3. ai_tool_executions (append-only immutable audit log)
    op.create_table(
        "ai_tool_executions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "conversation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("ai_conversations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "message_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("ai_messages.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("agent_name", sa.String(48), nullable=False),
        sa.Column("tool_name", sa.String(80), nullable=False),
        sa.Column("required_permission", sa.String(64), nullable=False),
        sa.Column("authorized", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "input_summary",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "output_summary",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("latency_ms >= 0", name="ck_ai_tool_latency_non_negative"),
    )
    op.create_index(
        "ix_ai_tool_executions_organization_id", "ai_tool_executions", ["organization_id"]
    )
    op.create_index(
        "ix_ai_tools_org_created", "ai_tool_executions", ["organization_id", "created_at"]
    )
    op.create_index("ix_ai_tools_conv", "ai_tool_executions", ["conversation_id"])

    # 4. ai_usage_ledger (append-only metering)
    op.create_table(
        "ai_usage_ledger",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "conversation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("ai_conversations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("provider_name", sa.String(48), nullable=False),
        sa.Column("model_name", sa.String(80), nullable=False),
        sa.Column(
            "fallback_used", sa.Boolean(), nullable=False, default=False, server_default=sa.false()
        ),
        sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "estimated_cost_usd", sa.Numeric(10, 6), nullable=False, server_default="0.000000"
        ),
        sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("input_tokens >= 0", name="ck_ai_usage_in_non_negative"),
        sa.CheckConstraint("output_tokens >= 0", name="ck_ai_usage_out_non_negative"),
        sa.CheckConstraint("estimated_cost_usd >= 0", name="ck_ai_usage_cost_non_negative"),
    )
    op.create_index("ix_ai_usage_ledger_organization_id", "ai_usage_ledger", ["organization_id"])
    op.create_index("ix_ai_usage_org_created", "ai_usage_ledger", ["organization_id", "created_at"])

    # Enable FORCE ROW LEVEL SECURITY on all 4 tables
    for tbl in PHASE8_TABLES:
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;")
        op.execute(
            f"""
            CREATE POLICY {tbl}_tenant_isolation ON {tbl}
            USING (organization_id = public.app_current_org_id())
            WITH CHECK (organization_id = public.app_current_org_id());
            """
        )

    # Append-only immutability trigger on ai_tool_executions
    op.execute(
        """
        CREATE TRIGGER trg_ai_tool_executions_immutable
        BEFORE UPDATE OR DELETE ON ai_tool_executions
        FOR EACH ROW EXECUTE FUNCTION public.prevent_audit_mutation();
        """
    )

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_runtime') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE
                    ON ai_conversations, ai_messages TO app_runtime;
                GRANT SELECT, INSERT ON ai_tool_executions, ai_usage_ledger TO app_runtime;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_ai_tool_executions_immutable ON ai_tool_executions;")
    for tbl in reversed(PHASE8_TABLES):
        op.drop_table(tbl)
