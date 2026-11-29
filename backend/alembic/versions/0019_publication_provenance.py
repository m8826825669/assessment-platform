"""PUB-01 publication mutation guards and ordered exact-source provenance."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0019_publication_provenance"
down_revision = "0018_invitation_acceptances"
branch_labels = None
depends_on = None


def upgrade():
    # Derive selection hashes from their immutable review binding, not private content access.
    op.add_column("question_selections", sa.Column("content_hash", sa.String(64)))
    op.execute("ALTER TABLE question_selections DISABLE TRIGGER question_selection_guard")
    op.execute("ALTER TABLE question_selections NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE question_review_events NO FORCE ROW LEVEL SECURITY")
    op.execute("""
        UPDATE question_selections s SET content_hash=e.content_hash
        FROM question_review_events e WHERE e.id=s.last_event_id
          AND e.tenant_id=s.tenant_id AND e.question_id=s.question_id AND e.version_id=s.version_id
    """)
    op.execute("ALTER TABLE question_review_events FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE question_selections FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE question_selections ENABLE TRIGGER question_selection_guard")
    op.alter_column("question_selections", "content_hash", nullable=False)
    op.create_check_constraint(
        "selection_hash_format", "question_selections", "content_hash ~ '^[0-9a-f]{64}$'"
    )
    op.execute("""
        CREATE FUNCTION selection_hash_guard() RETURNS trigger LANGUAGE plpgsql
        SET search_path=pg_catalog, public AS $$
        BEGIN
            IF TG_OP='INSERT' THEN
                SELECT e.content_hash INTO NEW.content_hash FROM public.question_review_events e
                WHERE e.id=NEW.last_event_id AND e.tenant_id=NEW.tenant_id
                  AND e.question_id=NEW.question_id AND e.version_id=NEW.version_id AND e.action='approve';
                IF NEW.content_hash IS NULL THEN
                    RAISE EXCEPTION 'Exact approval source required' USING ERRCODE='23514';
                END IF;
            ELSIF NEW.content_hash IS DISTINCT FROM OLD.content_hash THEN
                RAISE EXCEPTION 'Selection source hash is immutable' USING ERRCODE='42501';
            END IF;
            RETURN NEW;
        END $$
    """)
    op.execute(
        "CREATE TRIGGER selection_hash_guard BEFORE INSERT OR UPDATE ON question_selections FOR EACH ROW EXECUTE FUNCTION selection_hash_guard()"
    )
    # Legacy publication bytes are retained; no provenance is fabricated for them.
    op.add_column(
        "exam_publications",
        sa.Column("provenance_required", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.alter_column("exam_publications", "provenance_required", server_default=sa.true())
    op.create_table(
        "publication_provenance",
        sa.Column("tenant_id", sa.Uuid(), primary_key=True),
        sa.Column("publication_id", sa.Uuid(), primary_key=True),
        sa.Column("schema_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("items", JSONB(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "publication_id"],
            ["exam_publications.tenant_id", "exam_publications.id"],
            name="fk_provenance_publication",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "schema_version=1 AND jsonb_typeof(items)='array' AND jsonb_array_length(items) BETWEEN 1 AND 2000",
            name="provenance_profile",
        ),
    )
    op.execute("ALTER TABLE publication_provenance ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE publication_provenance FORCE ROW LEVEL SECURITY")
    scope = """tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid AND EXISTS (
        SELECT 1 FROM public.memberships m JOIN public.users u ON u.id=m.user_id
        JOIN public.institutions i ON i.id=m.tenant_id
        WHERE m.tenant_id=publication_provenance.tenant_id
          AND m.user_id=NULLIF(current_setting('app.actor_user_id',true),'')::uuid
          AND m.role IN ('admin','coordinator') AND m.status='active' AND u.is_active AND i.status='active')"""
    op.execute(
        f"CREATE POLICY publication_provenance_read ON publication_provenance FOR SELECT USING ({scope})"
    )
    op.execute(
        f"CREATE POLICY publication_provenance_create ON publication_provenance FOR INSERT WITH CHECK ({scope})"
    )
    op.execute("""
        CREATE FUNCTION publication_immutable_guard() RETURNS trigger LANGUAGE plpgsql
        SET search_path=pg_catalog, public AS $$
        BEGIN
            IF TG_OP='INSERT' THEN
                NEW.provenance_required := true;
                RETURN NEW;
            END IF;
            RAISE EXCEPTION 'Publication history is immutable' USING ERRCODE='42501';
        END $$
    """)
    op.execute(
        "CREATE TRIGGER publication_immutable_guard BEFORE INSERT OR UPDATE OR DELETE ON exam_publications FOR EACH ROW EXECUTE FUNCTION publication_immutable_guard()"
    )
    op.execute(
        "CREATE TRIGGER publication_truncate_guard BEFORE TRUNCATE ON exam_publications FOR EACH STATEMENT EXECUTE FUNCTION publication_immutable_guard()"
    )
    op.execute("""
        CREATE FUNCTION publication_provenance_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
        SET search_path=pg_catalog, public AS $$
        DECLARE publication public.exam_publications%ROWTYPE; expected jsonb; item_count integer; matched integer;
        BEGIN
            IF TG_OP<>'INSERT' THEN
                RAISE EXCEPTION 'Publication provenance is immutable' USING ERRCODE='42501';
            END IF;
            PERFORM 1 FROM public.institutions WHERE id=NEW.tenant_id FOR UPDATE;
            IF NEW.tenant_id IS DISTINCT FROM NULLIF(current_setting('app.tenant_id',true),'')::uuid
              OR NOT EXISTS (SELECT 1 FROM public.memberships m JOIN public.users u ON u.id=m.user_id
                  JOIN public.institutions i ON i.id=m.tenant_id WHERE m.tenant_id=NEW.tenant_id
                    AND m.user_id=NULLIF(current_setting('app.actor_user_id',true),'')::uuid
                    AND m.role IN ('admin','coordinator') AND m.status='active' AND u.is_active AND i.status='active') THEN
                RAISE EXCEPTION 'Current publication authority required' USING ERRCODE='42501';
            END IF;

            SELECT * INTO publication FROM public.exam_publications
                WHERE tenant_id=NEW.tenant_id AND id=NEW.publication_id;
            IF publication.id IS NULL OR NOT publication.provenance_required
              OR publication.snapshot->>'schema_version' IS DISTINCT FROM '1'
              OR jsonb_typeof(publication.snapshot->'sections') IS DISTINCT FROM 'array' THEN
                RAISE EXCEPTION 'New exact publication required' USING ERRCODE='23514';
            END IF;
            SELECT count(*) INTO item_count FROM jsonb_array_elements(publication.snapshot->'sections') s,
                LATERAL jsonb_array_elements(s->'items') i;
            SELECT count(*), jsonb_agg(jsonb_build_object(
                    'version_id', q.version_id, 'question_id', q.question_id,
                    'content_hash', q.content_hash, 'approval_event_id', q.last_event_id)
                    ORDER BY s.position,i.position)
              INTO matched,expected
              FROM jsonb_array_elements(publication.snapshot->'sections') WITH ORDINALITY s(section,position),
                   LATERAL jsonb_array_elements(s.section->'items') WITH ORDINALITY i(item,position)
              JOIN public.question_selections q ON q.version_id=(i.item->>'version_id')::uuid
              WHERE q.tenant_id=NEW.tenant_id AND q.state='approved'
                AND i.item->'snapshot'->>'question_id'=q.question_id::text
                AND i.item->'snapshot'->'content'=q.public_content
                AND i.item->'snapshot'->>'title'=q.title
                AND publication.snapshot->'grading'->(q.version_id::text)=jsonb_build_object(
                    'version_id',q.version_id,'approval_event_id',q.last_event_id);
            IF matched<>item_count OR matched<1 OR matched>2000 OR NEW.items IS DISTINCT FROM '[]'::jsonb
              OR (SELECT count(DISTINCT x->>'question_id') FROM jsonb_array_elements(expected) x)<>matched THEN
                RAISE EXCEPTION 'Publication provenance does not match exact approved sources' USING ERRCODE='23514';
            END IF;
            NEW.items := expected;
            RETURN NEW;
        END $$
    """)
    op.execute(
        "CREATE TRIGGER publication_provenance_guard BEFORE INSERT OR UPDATE OR DELETE ON publication_provenance FOR EACH ROW EXECUTE FUNCTION publication_provenance_guard()"
    )
    op.execute(
        "CREATE TRIGGER provenance_truncate_guard BEFORE TRUNCATE ON publication_provenance FOR EACH STATEMENT EXECUTE FUNCTION publication_provenance_guard()"
    )
    op.execute("""
        CREATE FUNCTION publication_provenance_required() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
        SET search_path=pg_catalog, public AS $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM public.publication_provenance
                           WHERE tenant_id=NEW.tenant_id AND publication_id=NEW.id) THEN
                RAISE EXCEPTION 'Publication provenance must commit atomically' USING ERRCODE='23514';
            END IF;
            RETURN NULL;
        END $$
    """)
    op.execute(
        "CREATE CONSTRAINT TRIGGER publication_provenance_required AFTER INSERT ON exam_publications DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION publication_provenance_required()"
    )

    op.execute("REVOKE ALL ON FUNCTION publication_provenance_guard() FROM PUBLIC")
    op.execute("REVOKE ALL ON FUNCTION publication_provenance_required() FROM PUBLIC")


def downgrade():
    # The migration owner must see every row even without BYPASSRLS.
    op.execute("ALTER TABLE publication_provenance NO FORCE ROW LEVEL SECURITY")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM publication_provenance) THEN
                RAISE EXCEPTION 'Cannot discard publication provenance history';
            END IF;
        END $$
    """)
    op.execute("DROP TRIGGER publication_provenance_required ON exam_publications")
    op.execute("DROP FUNCTION publication_provenance_required()")
    op.execute("DROP TRIGGER publication_truncate_guard ON exam_publications")
    op.execute("DROP TRIGGER publication_immutable_guard ON exam_publications")
    op.execute("DROP FUNCTION publication_immutable_guard()")
    op.drop_table("publication_provenance")
    op.execute("DROP FUNCTION publication_provenance_guard()")
    op.drop_column("exam_publications", "provenance_required")
    op.execute("DROP TRIGGER selection_hash_guard ON question_selections")
    op.execute("DROP FUNCTION selection_hash_guard()")
    op.drop_constraint(
        op.f("ck_question_selections_selection_hash_format"), "question_selections", type_="check"
    )
    op.drop_column("question_selections", "content_hash")
