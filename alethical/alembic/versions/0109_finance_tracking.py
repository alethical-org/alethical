"""Owner-private donor and vendor subscriptions and retained activity."""

from alembic import op

revision = "0109_finance_tracking"
down_revision = "0108_dashboard_lobbyist_index"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE cf_contribution_notice ADD COLUMN tracking_copy jsonb")
    # The two import paths can finish independently. Existing historical data only has
    # a provable complete-list checkpoint, so initialize from that checkpoint alone.
    op.execute("""
        UPDATE cf_contribution_notice n SET tracking_copy = jsonb_build_object(
            'id', id, 'registration_number', registration_number, 'filing_year', filing_year,
            'notice_period', notice_period, 'special_election', special_election,
            'board_notice_id', board_notice_id, 'committee_name_as_listed', committee_name_as_listed,
            'committee_name_as_filed', committee_name_as_filed, 'contributor_name', contributor_name,
            'contributor_registration_number', contributor_registration_number,
            'document_hash', document_hash, 'amendment_index', amendment_index,
            'in_kind', in_kind, 'loan', loan, 'in_kind_description', in_kind_description,
            'contribution_date', contribution_date, 'submitted_on', submitted_on, 'amount', amount::text,
            'first_listed_at', first_listed_at, 'accepted_at', fetched_at
        )
        WHERE n.parse_error IS NULL AND n.document_hash IS NOT NULL AND n.amount IS NOT NULL
          AND n.contribution_date IS NOT NULL
          AND n.fetched_at <= (SELECT max(fetched_at) FROM cf_notice_list_copy)
    """)
    op.execute("""
        CREATE TABLE finance_tracking_watch (
            owner text NOT NULL, id uuid NOT NULL, created_at timestamptz DEFAULT now() NOT NULL,
            role text NOT NULL, subject_kind text NOT NULL, subject_key text NOT NULL,
            label text NOT NULL, path text NOT NULL, mentions boolean NOT NULL, paused boolean NOT NULL,
            baseline_release_id uuid NOT NULL, last_release_id uuid NOT NULL,
            CONSTRAINT pk_finance_tracking_watch PRIMARY KEY (owner,id),
            CONSTRAINT fk_finance_tracking_watch_baseline_release_id_cf_release
                FOREIGN KEY (baseline_release_id) REFERENCES cf_release(id),
            CONSTRAINT fk_finance_tracking_watch_last_release_id_cf_release
                FOREIGN KEY (last_release_id) REFERENCES cf_release(id),
            CONSTRAINT uq_finance_tracking_watch_owner_role_subject_kind_subject_key
                UNIQUE (owner,role,subject_kind,subject_key)
        )
    """)
    op.execute("""
        CREATE TABLE finance_tracking_activity (
            owner text NOT NULL, id uuid NOT NULL, watch_id uuid NOT NULL,
            release_id uuid, version_key text NOT NULL, dataset text NOT NULL,
            fingerprint varchar(64) NOT NULL, occurrence integer NOT NULL, kind text NOT NULL,
            match text NOT NULL, active boolean NOT NULL, alert boolean NOT NULL,
            observed_at timestamptz NOT NULL, first_seen timestamptz, previous_id uuid,
            record jsonb NOT NULL, last_snapshot_id uuid NOT NULL, last_row_number integer NOT NULL,
            CONSTRAINT pk_finance_tracking_activity PRIMARY KEY (owner,id),
            CONSTRAINT fk_finance_tracking_activity_release_id_cf_release
                FOREIGN KEY (release_id) REFERENCES cf_release(id),
            CONSTRAINT fk_finance_tracking_activity_owner_finance_tracking_watch
                FOREIGN KEY (owner,watch_id) REFERENCES finance_tracking_watch(owner,id) ON DELETE CASCADE,
            CONSTRAINT uq_finance_tracking_activity_version UNIQUE
                (owner,watch_id,version_key,dataset,fingerprint,occurrence,kind,match)
        )
    """)
    op.create_index(
        "ix_tracking_activity_watch_current",
        "finance_tracking_activity",
        ["owner", "watch_id", "active"],
    )
    op.create_index(
        "ix_tracking_activity_owner_date",
        "finance_tracking_activity",
        ["owner", "observed_at", "id"],
    )
    for table in ("finance_tracking_watch", "finance_tracking_activity"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"REVOKE ALL ON TABLE {table} FROM PUBLIC")
        for role in ("anon", "authenticated"):
            op.execute(f"""DO $$ BEGIN
                IF EXISTS (SELECT FROM pg_roles WHERE rolname = '{role}') THEN
                    REVOKE ALL ON TABLE {table} FROM {role};
                END IF;
            END $$""")


def downgrade() -> None:
    op.drop_table("finance_tracking_activity")
    op.drop_table("finance_tracking_watch")
    op.drop_column("cf_contribution_notice", "tracking_copy")
