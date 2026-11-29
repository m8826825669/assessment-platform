"""PUB-01/SCH-01 append-only publication archive decisions."""

import sqlalchemy as sa

from alembic import op

revision = "0020_publication_archives"
down_revision = "0019_publication_provenance"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "publication_archives",
        sa.Column("tenant_id", sa.Uuid(), primary_key=True),
        sa.Column("publication_id", sa.Uuid(), primary_key=True),
        sa.Column("reason_code", sa.String(24), nullable=False),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "publication_id"],
            ["exam_publications.tenant_id", "exam_publications.id"],
            name="fk_archive_publication",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "reason_code IN ('superseded','content_review','no_longer_needed')", name="archive_reason"
        ),
    )
    op.execute("ALTER TABLE publication_archives ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE publication_archives FORCE ROW LEVEL SECURITY")
    scope = """tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid AND EXISTS (
        SELECT 1 FROM public.memberships m JOIN public.users u ON u.id=m.user_id
        JOIN public.institutions i ON i.id=m.tenant_id
        WHERE m.tenant_id=publication_archives.tenant_id
          AND m.user_id=NULLIF(current_setting('app.actor_user_id',true),'')::uuid
          AND m.role IN ('admin','coordinator') AND m.status='active' AND u.is_active AND i.status='active')"""
    op.execute(f"CREATE POLICY publication_archives_read ON publication_archives FOR SELECT USING ({scope})")
    op.execute(
        f"CREATE POLICY publication_archives_create ON publication_archives FOR INSERT WITH CHECK ({scope})"
    )
    op.execute("""
        CREATE FUNCTION publication_archive_guard() RETURNS trigger LANGUAGE plpgsql
        SET search_path=pg_catalog, public AS $$
        BEGIN
            IF TG_OP<>'INSERT' THEN
                RAISE EXCEPTION 'Publication archive decisions are immutable' USING ERRCODE='42501';
            END IF;
            PERFORM 1 FROM public.institutions WHERE id=NEW.tenant_id FOR UPDATE;
            IF NEW.tenant_id IS DISTINCT FROM NULLIF(current_setting('app.tenant_id',true),'')::uuid
              OR NEW.created_by IS DISTINCT FROM NULLIF(current_setting('app.actor_user_id',true),'')::uuid
              OR NOT EXISTS (SELECT 1 FROM public.memberships m JOIN public.users u ON u.id=m.user_id
                    JOIN public.institutions i ON i.id=m.tenant_id WHERE m.tenant_id=NEW.tenant_id
                      AND m.user_id=NEW.created_by AND m.role IN ('admin','coordinator')
                      AND m.status='active' AND u.is_active AND i.status='active')
              OR NOT EXISTS (SELECT 1 FROM public.exam_publications WHERE tenant_id=NEW.tenant_id AND id=NEW.publication_id) THEN
                RAISE EXCEPTION 'Current publication authority required' USING ERRCODE='42501';
            END IF;
            NEW.created_at := clock_timestamp();
            RETURN NEW;
        END $$
    """)
    op.execute(
        "CREATE TRIGGER publication_archive_guard BEFORE INSERT OR UPDATE OR DELETE ON publication_archives FOR EACH ROW EXECUTE FUNCTION publication_archive_guard()"
    )
    op.execute(
        "CREATE TRIGGER archive_truncate_guard BEFORE TRUNCATE ON publication_archives FOR EACH STATEMENT EXECUTE FUNCTION publication_archive_guard()"
    )
    op.execute("""
        CREATE FUNCTION sitting_publication_archive_guard() RETURNS trigger LANGUAGE plpgsql
        SET search_path=pg_catalog, public AS $$
        BEGIN
            PERFORM 1 FROM public.institutions WHERE id=NEW.tenant_id FOR UPDATE;
            IF EXISTS (SELECT 1 FROM public.publication_archives
                       WHERE tenant_id=NEW.tenant_id AND publication_id=NEW.publication_id) THEN
                RAISE EXCEPTION 'Archived publications cannot create new sittings' USING ERRCODE='23514';
            END IF;
            RETURN NEW;
        END $$
    """)
    op.execute(
        "CREATE TRIGGER sitting_publication_archive_guard BEFORE INSERT ON exam_sittings FOR EACH ROW EXECUTE FUNCTION sitting_publication_archive_guard()"
    )


def downgrade():
    op.execute("ALTER TABLE publication_archives NO FORCE ROW LEVEL SECURITY")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM publication_archives) THEN
                RAISE EXCEPTION 'Cannot discard publication archive history';
            END IF;
        END $$
    """)
    op.execute("DROP TRIGGER sitting_publication_archive_guard ON exam_sittings")
    op.execute("DROP FUNCTION sitting_publication_archive_guard()")
    op.drop_table("publication_archives")
    op.execute("DROP FUNCTION publication_archive_guard()")
