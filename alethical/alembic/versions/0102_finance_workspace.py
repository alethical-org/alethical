"""Private saved searches, reports and versions, matters and watchlists."""

from alembic import op

revision = "0102_finance_workspace"
down_revision = "0101_national_fcc_search_release"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
CREATE TABLE finance_workspace_matter (
    name TEXT NOT NULL,
    type TEXT NOT NULL,
    parent_client_id UUID,
    owner TEXT NOT NULL,
    id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_finance_workspace_matter PRIMARY KEY (owner, id),
    CONSTRAINT fk_finance_workspace_matter_owner_finance_workspace_matter FOREIGN KEY(owner, parent_client_id) REFERENCES finance_workspace_matter (owner, id)
)
""")
    op.execute("""
CREATE INDEX ix_workspace_matter_owner_date ON finance_workspace_matter (owner, created_at, id)
""")
    op.execute("""
CREATE TABLE finance_saved_search (
    context JSONB NOT NULL,
    matter_id UUID,
    owner TEXT NOT NULL,
    id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_finance_saved_search PRIMARY KEY (owner, id),
    CONSTRAINT fk_finance_saved_search_owner_finance_workspace_matter FOREIGN KEY(owner, matter_id) REFERENCES finance_workspace_matter (owner, id)
)
""")
    op.execute("""
CREATE INDEX ix_workspace_search_matter ON finance_saved_search (owner, matter_id)
""")
    op.execute("""
CREATE INDEX ix_workspace_search_owner_date ON finance_saved_search (owner, created_at, id)
""")
    op.execute("""
CREATE TABLE finance_workspace_report (
    title TEXT NOT NULL,
    matter_id UUID,
    revision INTEGER NOT NULL,
    latest_version INTEGER NOT NULL,
    status TEXT NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
    finding_count INTEGER NOT NULL,
    draft JSONB NOT NULL,
    owner TEXT NOT NULL,
    id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_finance_workspace_report PRIMARY KEY (owner, id),
    CONSTRAINT fk_finance_workspace_report_owner_finance_workspace_matter FOREIGN KEY(owner, matter_id) REFERENCES finance_workspace_matter (owner, id)
)
""")
    op.execute("""
CREATE INDEX ix_workspace_report_matter ON finance_workspace_report (owner, matter_id)
""")
    op.execute("""
CREATE INDEX ix_workspace_report_owner_date ON finance_workspace_report (owner, updated_at, id)
""")
    op.execute("""
CREATE TABLE finance_report_version (
    owner TEXT NOT NULL,
    report_id UUID NOT NULL,
    version INTEGER NOT NULL,
    title TEXT NOT NULL,
    finding_count INTEGER NOT NULL,
    as_of TIMESTAMP WITH TIME ZONE NOT NULL,
    snapshot JSONB NOT NULL,
    CONSTRAINT pk_finance_report_version PRIMARY KEY (owner, report_id, version),
    CONSTRAINT fk_finance_report_version_owner_finance_workspace_report FOREIGN KEY(owner, report_id) REFERENCES finance_workspace_report (owner, id)
)
""")
    op.execute("""
CREATE TABLE finance_watchlist (
    name TEXT NOT NULL,
    revision INTEGER NOT NULL,
    owner TEXT NOT NULL,
    id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_finance_watchlist PRIMARY KEY (owner, id)
)
""")
    op.execute("""
CREATE INDEX ix_workspace_watch_owner_date ON finance_watchlist (owner, created_at, id)
""")
    op.execute("""
CREATE TABLE finance_watch_subject (
    owner TEXT NOT NULL,
    watchlist_id UUID NOT NULL,
    kind TEXT NOT NULL,
    subject_id TEXT NOT NULL,
    label TEXT NOT NULL,
    path TEXT NOT NULL,
    added_at TIMESTAMP WITH TIME ZONE NOT NULL,
    baseline JSONB NOT NULL,
    CONSTRAINT pk_finance_watch_subject PRIMARY KEY (owner, watchlist_id, kind, subject_id),
    CONSTRAINT fk_finance_watch_subject_owner_finance_watchlist FOREIGN KEY(owner, watchlist_id) REFERENCES finance_watchlist (owner, id)
)
""")
    op.execute("""
CREATE TABLE finance_workspace_request (
    owner TEXT NOT NULL,
    id UUID NOT NULL,
    digest VARCHAR(64) NOT NULL,
    result JSONB NOT NULL,
    CONSTRAINT pk_finance_workspace_request PRIMARY KEY (owner, id)
)
""")
    op.execute("""CREATE FUNCTION finance_preserve_report_version() RETURNS trigger
        LANGUAGE plpgsql AS $$ BEGIN
          RAISE EXCEPTION 'Saved report versions are immutable' USING ERRCODE = '55000';
        END; $$""")
    op.execute("""CREATE TRIGGER finance_report_version_immutable BEFORE UPDATE OR DELETE
        ON finance_report_version FOR EACH ROW EXECUTE FUNCTION finance_preserve_report_version()""")
    for table in (
        "finance_workspace_matter",
        "finance_saved_search",
        "finance_workspace_report",
        "finance_report_version",
        "finance_watchlist",
        "finance_watch_subject",
        "finance_workspace_request",
    ):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"REVOKE ALL ON TABLE {table} FROM PUBLIC")
        for role in ("anon", "authenticated"):
            op.execute(f"""DO $$ BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN
                    REVOKE ALL ON TABLE {table} FROM {role};
                END IF;
                END $$""")


def downgrade() -> None:
    op.drop_table("finance_workspace_request")
    op.drop_table("finance_watch_subject")
    op.drop_table("finance_watchlist")
    op.drop_table("finance_report_version")
    op.execute("DROP FUNCTION finance_preserve_report_version()")
    op.drop_table("finance_workspace_report")
    op.drop_table("finance_saved_search")
    op.drop_table("finance_workspace_matter")
