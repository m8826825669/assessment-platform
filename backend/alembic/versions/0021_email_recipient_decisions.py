"""SCH-01 institution-attested email recipient decisions, without mail dispatch."""

import sqlalchemy as sa

from alembic import op

revision = "0021_email_recipient_decisions"
down_revision = "0020_publication_archives"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "email_recipient_decisions",
        sa.Column("tenant_id", sa.Uuid(), primary_key=True),
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "candidate_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(12), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "candidate_user_id"],
            ["memberships.tenant_id", "memberships.user_id"],
            name="fk_email_recipient_membership",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "candidate_user_id", "revision", name="uq_email_recipient_revision"),
        sa.CheckConstraint("revision BETWEEN 1 AND 1000000", name="email_recipient_revision"),
        sa.CheckConstraint("action IN ('confirm','revoke')", name="email_recipient_action"),
        sa.CheckConstraint(
            "email=lower(trim(email)) AND length(email) BETWEEN 3 AND 254", name="email_recipient_address"
        ),
    )
    op.execute("ALTER TABLE email_recipient_decisions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE email_recipient_decisions FORCE ROW LEVEL SECURITY")
    scope = """tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid AND EXISTS (
        SELECT 1 FROM public.memberships m JOIN public.users u ON u.id=m.user_id
        JOIN public.institutions i ON i.id=m.tenant_id
        WHERE m.tenant_id=email_recipient_decisions.tenant_id
        AND m.user_id=NULLIF(current_setting('app.actor_user_id',true),'')::uuid
        AND m.role IN ('admin','coordinator') AND m.status='active' AND u.is_active AND i.status='active')"""
    op.execute(f"CREATE POLICY email_recipients_read ON email_recipient_decisions FOR SELECT USING ({scope})")
    op.execute(
        f"CREATE POLICY email_recipients_create ON email_recipient_decisions FOR INSERT WITH CHECK ({scope})"
    )
    op.execute("""
        CREATE FUNCTION email_recipient_guard() RETURNS trigger LANGUAGE plpgsql
        SET search_path=pg_catalog, public AS $$
        DECLARE prior public.email_recipient_decisions%ROWTYPE;
        BEGIN
            IF TG_OP<>'INSERT' THEN
                RAISE EXCEPTION 'Email recipient history is immutable' USING ERRCODE='42501';
            END IF;
            PERFORM 1 FROM public.institutions WHERE id=NEW.tenant_id FOR UPDATE;
            IF NEW.tenant_id IS DISTINCT FROM NULLIF(current_setting('app.tenant_id',true),'')::uuid
              OR NEW.created_by IS DISTINCT FROM NULLIF(current_setting('app.actor_user_id',true),'')::uuid
              OR NOT EXISTS (SELECT 1 FROM public.memberships m JOIN public.users u ON u.id=m.user_id
                  JOIN public.institutions i ON i.id=m.tenant_id WHERE m.tenant_id=NEW.tenant_id
                  AND m.user_id=NEW.created_by AND m.role IN ('admin','coordinator') AND m.status='active'
                  AND u.is_active AND i.status='active') THEN
                RAISE EXCEPTION 'Current recipient authority required' USING ERRCODE='42501';
            END IF;
            SELECT * INTO prior FROM public.email_recipient_decisions
                WHERE tenant_id=NEW.tenant_id AND candidate_user_id=NEW.candidate_user_id
                ORDER BY revision DESC LIMIT 1;
            IF NEW.revision<>COALESCE(prior.revision,0)+1 THEN
                RAISE EXCEPTION 'Recipient revision conflict' USING ERRCODE='23514';
            END IF;
            IF NEW.action='confirm' THEN
                IF NOT EXISTS (SELECT 1 FROM public.memberships m JOIN public.users u ON u.id=m.user_id
                    WHERE m.tenant_id=NEW.tenant_id AND m.user_id=NEW.candidate_user_id
                    AND m.role='candidate' AND m.status='active' AND u.is_active AND u.email=NEW.email) THEN
                    RAISE EXCEPTION 'Current candidate address required' USING ERRCODE='23514';
                END IF;
            ELSIF NEW.action='revoke' THEN
                IF prior.id IS NULL OR prior.action<>'confirm' OR NEW.email IS DISTINCT FROM prior.email THEN
                    RAISE EXCEPTION 'Confirmed recipient required for revocation' USING ERRCODE='23514';
                END IF;
            END IF;
            NEW.created_at := clock_timestamp();
            RETURN NEW;
        END $$
    """)
    op.execute(
        "CREATE TRIGGER email_recipient_guard BEFORE INSERT OR UPDATE OR DELETE ON email_recipient_decisions FOR EACH ROW EXECUTE FUNCTION email_recipient_guard()"
    )
    op.execute(
        "CREATE TRIGGER email_recipient_truncate_guard BEFORE TRUNCATE ON email_recipient_decisions FOR EACH STATEMENT EXECUTE FUNCTION email_recipient_guard()"
    )


def downgrade():
    op.execute("ALTER TABLE email_recipient_decisions NO FORCE ROW LEVEL SECURITY")
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM email_recipient_decisions) THEN
            RAISE EXCEPTION 'Cannot discard recipient confirmation history';
        END IF;
    END $$""")
    op.drop_table("email_recipient_decisions")
    op.execute("DROP FUNCTION email_recipient_guard()")
