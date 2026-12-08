"""Immutable party-approved candidate spending by source filing and schedule row."""

from alembic import op

revision = "0110_party_approved_spending"
down_revision = "0109_finance_tracking"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE cf_party_approved_catalogue (
            batch_id uuid NOT NULL, payer text NOT NULL, year int NOT NULL,
            checked_at timestamptz NOT NULL, editions jsonb NOT NULL,
            CONSTRAINT pk_cf_party_approved_catalogue PRIMARY KEY (batch_id,payer,year)
        )
    """)
    op.create_index(
        "ix_approved_catalogue_checked",
        "cf_party_approved_catalogue",
        ["year", "payer", "checked_at"],
    )
    op.execute("""
        CREATE TABLE cf_party_approved_report (
            id varchar(64) CONSTRAINT pk_cf_party_approved_report PRIMARY KEY,
            doc_hash varchar(64) NOT NULL,
            batch_id uuid NOT NULL,
            indexed_at timestamptz NOT NULL DEFAULT now(),
            payer text NOT NULL, payer_name text NOT NULL, year int NOT NULL,
            report_type text NOT NULL, special boolean NOT NULL, amendment int NOT NULL,
            period_start date NOT NULL, period_end date NOT NULL,
            has_schedule boolean NOT NULL, source_url text NOT NULL,
            support_state text NOT NULL, support_rows jsonb NOT NULL,
            non_itemized_paid numeric, non_itemized_unpaid numeric, non_itemized_total numeric,
            CONSTRAINT ck_cf_party_approved_report_period CHECK (period_end >= period_start),
            CONSTRAINT ck_cf_party_approved_report_amendment CHECK (amendment >= 0)
        )
    """)
    op.create_index(
        "ix_party_approved_catalogue",
        "cf_party_approved_report",
        ["payer", "year", "report_type", "special", "amendment"],
    )
    op.execute("""
        CREATE TABLE cf_party_approved_row (
            filing varchar(64) NOT NULL CONSTRAINT fk_cf_party_approved_row_filing_cf_party_approved_report REFERENCES cf_party_approved_report(id) ON DELETE CASCADE,
            ordinal integer NOT NULL, candidate text NOT NULL, candidate_name text NOT NULL,
            vendor text NOT NULL, reported_date date NOT NULL, purpose text NOT NULL,
            paid numeric NOT NULL, unpaid numeric NOT NULL, total numeric NOT NULL,
            page integer NOT NULL, line integer NOT NULL, CONSTRAINT pk_cf_party_approved_row PRIMARY KEY (filing, ordinal),
            CONSTRAINT ck_cf_party_approved_row_amount CHECK (paid + unpaid = total),
            CONSTRAINT ck_cf_party_approved_row_locator CHECK (ordinal > 0 AND page > 0 AND line > 0)
        )
    """)
    op.create_index(
        "ix_party_approved_candidate", "cf_party_approved_row", ["candidate", "filing"]
    )
    op.create_index(
        "ix_party_approved_vendor", "cf_party_approved_row", ["vendor", "filing"]
    )
    for table in (
        "cf_party_approved_report",
        "cf_party_approved_row",
        "cf_party_approved_catalogue",
    ):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("cf_party_approved_row")
    op.drop_table("cf_party_approved_report")
    op.drop_table("cf_party_approved_catalogue")
