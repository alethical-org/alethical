"""Keep the first platform and method for each shared Supabase account.

The OAuth provider links its PKCE state to the user inside the account creation
transaction. This is the only point when that state can supply the original site.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0112_account_signup_origin"
down_revision = "0111_research_money_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "account_signup_origin",
        sa.Column("subject", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("platform", sa.Text()),
        sa.Column("method", sa.Text()),
        sa.Column("creation_transaction", sa.BigInteger()),
        sa.CheckConstraint(
            "platform IN ('alethical.com', 'alethical.ai')", name="platform"
        ),
        sa.CheckConstraint("method IN ('email', 'google')", name="method"),
    )
    op.execute("ALTER TABLE public.account_signup_origin ENABLE ROW LEVEL SECURITY")
    op.execute("""
        DO $migration$
        BEGIN
            IF to_regclass('auth.users') IS NULL THEN RETURN; END IF;

            ALTER TABLE public.account_signup_origin ADD CONSTRAINT
              fk_account_signup_origin_subject_users FOREIGN KEY (subject)
              REFERENCES auth.users(id) ON DELETE CASCADE;

            IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'anon') THEN
                REVOKE ALL ON TABLE public.account_signup_origin FROM anon;
            END IF;
            IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'authenticated') THEN
                REVOKE ALL ON TABLE public.account_signup_origin FROM authenticated;
            END IF;

            CREATE FUNCTION public.alethical_capture_signup() RETURNS trigger
              LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $fn$
            DECLARE
                provider text := NEW.raw_app_meta_data->>'provider';
                site text := NEW.raw_user_meta_data->>'alethical_signup_platform';
            BEGIN
                INSERT INTO public.account_signup_origin(subject, method, platform, creation_transaction)
                VALUES (
                    NEW.id,
                    CASE WHEN provider IN ('google','email') THEN provider END,
                    CASE WHEN provider = 'email' AND site IN ('alethical.com','alethical.ai') THEN site END,
                    CASE WHEN provider = 'google' THEN txid_current() END
                );
                RETURN NEW;
            END
            $fn$;
            REVOKE ALL ON FUNCTION public.alethical_capture_signup() FROM PUBLIC;
            CREATE TRIGGER alethical_capture_signup AFTER INSERT ON auth.users
              FOR EACH ROW EXECUTE FUNCTION public.alethical_capture_signup();

            CREATE FUNCTION public.alethical_capture_google_signup_site() RETURNS trigger
              LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $fn$
            DECLARE site text;
            BEGIN
                site := CASE
                    WHEN NEW.referrer ~* '^https://(www\\.)?alethical\\.com/' THEN 'alethical.com'
                    WHEN NEW.referrer ~* '^https://(www\\.)?alethical\\.ai/' THEN 'alethical.ai'
                END;
                UPDATE public.account_signup_origin SET platform = site, creation_transaction = NULL
                WHERE subject = NEW.user_id AND method = 'google' AND platform IS NULL
                  AND creation_transaction = txid_current();
                RETURN NEW;
            END
            $fn$;
            REVOKE ALL ON FUNCTION public.alethical_capture_google_signup_site() FROM PUBLIC;
            CREATE TRIGGER alethical_capture_google_signup_site AFTER UPDATE OF user_id ON auth.flow_state
              FOR EACH ROW WHEN (OLD.user_id IS NULL AND NEW.user_id IS NOT NULL
                AND NEW.provider_type = 'google' AND NEW.linking_target_id IS NULL)
              EXECUTE FUNCTION public.alethical_capture_google_signup_site();

            -- Supabase documents app_metadata.provider as the original signup
            -- method. GoTrue can recalculate it after removing an identity.
            -- Corroborate it with the unique earliest identity from creation.
            INSERT INTO public.account_signup_origin(subject, method)
            SELECT u.id, u.raw_app_meta_data->>'provider'
              FROM auth.users u
              JOIN LATERAL (
                SELECT i.provider, i.created_at
                  FROM auth.identities i
                 WHERE i.user_id = u.id
                   AND i.created_at = (SELECT min(first_id.created_at)
                     FROM auth.identities first_id WHERE first_id.user_id = u.id)
              ) original ON true
             WHERE u.raw_app_meta_data->>'provider' IN ('email','google')
             GROUP BY u.id, u.created_at, u.raw_app_meta_data
            HAVING count(*) = 1
               AND min(original.provider) = u.raw_app_meta_data->>'provider'
               AND min(original.created_at) BETWEEN u.created_at AND u.created_at + interval '1 second';
        END
        $migration$;
    """)


def downgrade() -> None:
    op.execute("""
        DO $migration$
        BEGIN
            IF to_regclass('auth.flow_state') IS NOT NULL THEN
                DROP TRIGGER IF EXISTS alethical_capture_google_signup_site ON auth.flow_state;
            END IF;
            IF to_regclass('auth.users') IS NOT NULL THEN
                DROP TRIGGER IF EXISTS alethical_capture_signup ON auth.users;
            END IF;
        END
        $migration$;
        DROP FUNCTION IF EXISTS public.alethical_capture_google_signup_site();
        DROP FUNCTION IF EXISTS public.alethical_capture_signup();
    """)
    op.drop_table("account_signup_origin")
