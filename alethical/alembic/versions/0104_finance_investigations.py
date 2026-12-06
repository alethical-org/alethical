"""Private resumable investigations with independent selections and positions."""

from alembic import op

revision = "0104_finance_investigations"
down_revision = "0103_finance_evidence_sets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE finance_workspace_investigation (
            owner TEXT NOT NULL, id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            context JSONB NOT NULL, source_version TEXT NOT NULL,
            picks JSONB NOT NULL, scroll_y INTEGER NOT NULL,
            CONSTRAINT pk_finance_workspace_investigation PRIMARY KEY (owner, id)
        )
    """)
    op.create_index(
        "ix_workspace_investigation_owner_date",
        "finance_workspace_investigation",
        ["owner", "created_at", "id"],
    )
    op.execute("ALTER TABLE finance_workspace_investigation ENABLE ROW LEVEL SECURITY")
    op.execute("REVOKE ALL ON finance_workspace_investigation FROM PUBLIC")
    for role in ("authenticated", "anon"):
        op.execute(f"""DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='{role}')
          THEN REVOKE ALL ON finance_workspace_investigation FROM {role}; END IF; END $$""")


def downgrade() -> None:
    op.drop_table("finance_workspace_investigation")
