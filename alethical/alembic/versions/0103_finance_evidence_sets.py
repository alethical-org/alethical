"""Immutable, account-owned evidence for large research collections."""

from alembic import op

revision = "0103_finance_evidence_sets"
down_revision = "0102_finance_workspace"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
CREATE TABLE finance_workspace_evidence_set (
    fingerprint VARCHAR(64) NOT NULL,
    scope JSONB NOT NULL,
    source_version TEXT NOT NULL,
    status TEXT NOT NULL,
    finding_count INTEGER NOT NULL,
    error TEXT,
    gaps JSONB NOT NULL,
    summary JSONB NOT NULL,
    owner TEXT NOT NULL,
    id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_finance_workspace_evidence_set PRIMARY KEY (owner, id),
    CONSTRAINT uq_finance_workspace_evidence_set_owner_fingerprint UNIQUE (owner, fingerprint)
)
""")
    op.execute("ALTER TABLE finance_workspace_evidence_set ENABLE ROW LEVEL SECURITY")
    op.execute("REVOKE ALL ON TABLE finance_workspace_evidence_set FROM PUBLIC")
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='anon') THEN
          REVOKE ALL ON TABLE finance_workspace_evidence_set FROM anon; END IF; END $$""")
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='authenticated') THEN
          REVOKE ALL ON TABLE finance_workspace_evidence_set FROM authenticated; END IF; END $$""")
    op.execute("""
CREATE TABLE finance_workspace_evidence_member (
    owner TEXT NOT NULL,
    set_id UUID NOT NULL,
    position INTEGER NOT NULL,
    key_hash VARCHAR(64) NOT NULL,
    packed_finding BYTEA NOT NULL,
    amount NUMERIC,
    known_count INTEGER NOT NULL,
    missing_count INTEGER NOT NULL,
    kinds INTEGER NOT NULL,
    CONSTRAINT pk_finance_workspace_evidence_member PRIMARY KEY (owner, set_id, position),
    CONSTRAINT fk_finance_workspace_evidence_member_owner_finance_work_8b6b FOREIGN KEY(owner, set_id) REFERENCES finance_workspace_evidence_set (owner, id),
    CONSTRAINT uq_finance_workspace_evidence_member_owner_set_id_key_hash UNIQUE (owner, set_id, key_hash)
)
""")
    op.execute(
        "ALTER TABLE finance_workspace_evidence_member ENABLE ROW LEVEL SECURITY"
    )
    op.execute("REVOKE ALL ON TABLE finance_workspace_evidence_member FROM PUBLIC")
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='anon') THEN
          REVOKE ALL ON TABLE finance_workspace_evidence_member FROM anon; END IF; END $$""")
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='authenticated') THEN
          REVOKE ALL ON TABLE finance_workspace_evidence_member FROM authenticated; END IF; END $$""")


def downgrade() -> None:
    op.drop_table("finance_workspace_evidence_member")
    op.drop_table("finance_workspace_evidence_set")
