"""Policy ads, manual MVP: a private second contact, written-position bylines and
admin-prepared video ads.

Additive only: 6 nullable columns on `policy_ad_revision`, 1 more allowed review
event kind, `payer_name` / `sponsor_type` become nullable because a written position is
free and has no payer, and `review_contact_name` becomes nullable because the form asks
only for an email and another way to reach the buyer. Design: docs/architecture/policy-ads-system-design.md.
"""

from alembic import op
import sqlalchemy as sa

revision = "0118_policy_ad_manual_mvp"
down_revision = "0117_policy_ads"
branch_labels = None
depends_on = None

_OLD_KINDS = (
    "kind IN ('submitted', 'resubmitted', 'approved', 'changes_requested', "
    "'declined', 'suspended', 'placement_updated')"
)
_NEW_KINDS = (
    "kind IN ('submitted', 'resubmitted', 'approved', 'changes_requested', "
    "'declined', 'suspended', 'placement_updated', 'prepared')"
)
_EVENT_KIND = "ck_policy_ad_event_kind"


def upgrade() -> None:
    op.add_column("policy_ad_revision", sa.Column("review_contact_other", sa.Text()))
    op.add_column("policy_ad_revision", sa.Column("author_name", sa.String(200)))
    op.add_column(
        "policy_ad_revision", sa.Column("author_organization", sa.String(300))
    )
    op.add_column("policy_ad_revision", sa.Column("public_message", sa.Text()))
    op.add_column(
        "policy_ad_revision",
        sa.Column(
            "captions_file_id",
            sa.UUID(),
            sa.ForeignKey(
                "policy_ad_file.id",
                name="fk_policy_ad_revision_captions_file_id_policy_ad_file",
            ),
        ),
    )
    op.add_column(
        "policy_ad_revision",
        sa.Column("prepared_at", sa.DateTime(timezone=True)),
    )
    op.drop_constraint(op.f(_EVENT_KIND), "policy_ad_event", type_="check")
    op.create_check_constraint(op.f(_EVENT_KIND), "policy_ad_event", _NEW_KINDS)
    op.alter_column("policy_ad_revision", "payer_name", nullable=True)
    op.alter_column("policy_ad_revision", "sponsor_type", nullable=True)
    op.alter_column("policy_ad_revision", "review_contact_name", nullable=True)


def downgrade() -> None:
    # The older schema needs a payer on every revision: a written position's
    # author stands in for it, as an individual.
    op.execute(
        "UPDATE policy_ad_revision SET payer_name = coalesce(payer_name, author_name, ''),"
        " sponsor_type = coalesce(sponsor_type, 'individual')"
        " WHERE payer_name IS NULL OR sponsor_type IS NULL"
    )
    op.execute(
        "UPDATE policy_ad_revision SET review_contact_name = ''"
        " WHERE review_contact_name IS NULL"
    )
    op.alter_column("policy_ad_revision", "review_contact_name", nullable=False)
    op.alter_column("policy_ad_revision", "sponsor_type", nullable=False)
    op.alter_column("policy_ad_revision", "payer_name", nullable=False)
    op.execute("DELETE FROM policy_ad_event WHERE kind = 'prepared'")
    op.drop_constraint(op.f(_EVENT_KIND), "policy_ad_event", type_="check")
    op.create_check_constraint(op.f(_EVENT_KIND), "policy_ad_event", _OLD_KINDS)
    for column in (
        "prepared_at",
        "captions_file_id",
        "public_message",
        "author_organization",
        "author_name",
        "review_contact_other",
    ):
        op.drop_column("policy_ad_revision", column)
