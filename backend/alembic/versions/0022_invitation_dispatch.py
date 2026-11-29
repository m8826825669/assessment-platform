"""SCH-01 durable invitation intents and a function-only delivery principal."""

import sqlalchemy as sa

from alembic import op

revision = "0022_invitation_dispatch"
down_revision = "0021_email_recipient_decisions"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "invitation_dispatches",
        sa.Column("tenant_id", sa.Uuid(), primary_key=True),
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("registration_id", sa.Uuid(), nullable=False),
        sa.Column("registration_revision", sa.Integer(), nullable=False),
        sa.Column("confirmation_id", sa.Uuid(), nullable=False),
        sa.Column("template_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("sequence", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("lease_token", sa.Uuid(), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["tenant_id", "registration_id"],
            ["sitting_registrations.tenant_id", "sitting_registrations.id"],
            name="fk_dispatch_registration",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "confirmation_id"],
            ["email_recipient_decisions.tenant_id", "email_recipient_decisions.id"],
            name="fk_dispatch_confirmation",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("id", name="uq_dispatch_global_id"),
        sa.UniqueConstraint(
            "tenant_id",
            "registration_id",
            "registration_revision",
            "confirmation_id",
            "template_version",
            name="uq_dispatch_binding",
        ),
        sa.CheckConstraint("registration_revision > 0 AND template_version=1", name="dispatch_binding"),
        sa.CheckConstraint(
            "status IN ('pending','processing','sending','accepted','rejected','suppressed','uncertain')",
            name="dispatch_status",
        ),
        sa.CheckConstraint("attempts BETWEEN 0 AND 3 AND sequence >= 0", name="dispatch_counters"),
        sa.CheckConstraint(
            "(status IN ('processing','sending') AND lease_token IS NOT NULL AND lease_expires_at IS NOT NULL) OR (status NOT IN ('processing','sending') AND lease_token IS NULL AND lease_expires_at IS NULL)",
            name="dispatch_lease",
        ),
    )
    op.create_index("ix_dispatch_available", "invitation_dispatches", ["status", "available_at"])
    op.create_table(
        "invitation_dispatch_history",
        sa.Column("tenant_id", sa.Uuid(), primary_key=True),
        sa.Column("dispatch_id", sa.Uuid(), primary_key=True),
        sa.Column("sequence", sa.Integer(), primary_key=True),
        sa.Column("event", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(
            ["tenant_id", "dispatch_id"],
            ["invitation_dispatches.tenant_id", "invitation_dispatches.id"],
            name="fk_dispatch_history",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("sequence >= 0", name="dispatch_history_sequence"),
        sa.CheckConstraint(
            "event IN ('queued','claimed','sending','accepted','retryable','rejected','suppressed','uncertain','resolved_accepted','resolved_rejected')",
            name="dispatch_history_event",
        ),
    )
    for table in ("invitation_dispatches", "invitation_dispatch_history"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""CREATE POLICY mail_staff_read ON {table} FOR SELECT USING (
            tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid AND EXISTS (
              SELECT 1 FROM public.memberships m JOIN public.users u ON u.id=m.user_id
              JOIN public.institutions i ON i.id=m.tenant_id WHERE m.tenant_id={table}.tenant_id
              AND m.user_id=NULLIF(current_setting('app.actor_user_id',true),'')::uuid
              AND m.role IN ('admin','coordinator') AND m.status='active' AND u.is_active AND i.status='active'))""")
        # Function owner only; delivery login gets EXECUTE, never table access or membership.
        op.execute(f"""CREATE POLICY mail_function_owner ON {table} USING (
            current_user=pg_get_userbyid((SELECT relowner FROM pg_class WHERE oid='public.{table}'::regclass)))
            WITH CHECK (current_user=pg_get_userbyid((SELECT relowner FROM pg_class WHERE oid='public.{table}'::regclass)))""")
    op.execute("""CREATE POLICY mail_staff_insert ON invitation_dispatches FOR INSERT WITH CHECK (
        tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid
        AND created_by=NULLIF(current_setting('app.actor_user_id',true),'')::uuid)""")
    op.execute("""
    CREATE FUNCTION mail_eligible(t uuid, r uuid, v integer, c uuid) RETURNS text
    LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
    DECLARE address text;
    BEGIN
      SELECT e.email INTO address FROM public.sitting_registrations reg
      JOIN public.exam_sittings s ON s.tenant_id=reg.tenant_id AND s.id=reg.sitting_id
      JOIN public.memberships m ON m.tenant_id=reg.tenant_id AND m.user_id=reg.candidate_user_id
      JOIN public.users u ON u.id=m.user_id
      JOIN public.institutions i ON i.id=reg.tenant_id
      JOIN public.email_recipient_decisions e ON e.tenant_id=reg.tenant_id AND e.candidate_user_id=reg.candidate_user_id
      WHERE reg.tenant_id=t AND reg.id=r AND e.id=c AND e.action='confirm' AND e.email=u.email
      AND e.revision=(SELECT max(revision) FROM public.email_recipient_decisions WHERE tenant_id=t AND candidate_user_id=reg.candidate_user_id)
      AND m.role='candidate' AND m.status='active' AND u.is_active AND i.status='active'
      AND s.closes_at>clock_timestamp()
      AND NOT EXISTS(SELECT 1 FROM public.sitting_cancellations WHERE tenant_id=t AND sitting_id=s.id)
      AND v=COALESCE((SELECT revision FROM public.registration_changes WHERE tenant_id=t AND registration_id=r ORDER BY revision DESC LIMIT 1),1)
      AND COALESCE((SELECT action FROM public.registration_changes WHERE tenant_id=t AND registration_id=r ORDER BY revision DESC LIMIT 1),'active')<>'withdraw'
      AND EXISTS(SELECT 1 FROM public.memberships staff JOIN public.users su ON su.id=staff.user_id
        WHERE staff.tenant_id=t AND staff.user_id=NULLIF(current_setting('app.actor_user_id',true),'')::uuid
        AND staff.role IN ('admin','coordinator') AND staff.status='active' AND su.is_active);
      RETURN address;
    END $$;
    REVOKE ALL ON FUNCTION mail_eligible(uuid,uuid,integer,uuid) FROM PUBLIC;
    """)
    op.execute("""
    CREATE FUNCTION mail_dispatch_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,public AS $$
    BEGIN
      IF TG_OP<>'INSERT' THEN
        RAISE EXCEPTION 'Dispatch identity and history are protected' USING ERRCODE='42501';
      END IF;
      PERFORM 1 FROM public.institutions WHERE id=NEW.tenant_id FOR UPDATE;
      IF NEW.tenant_id IS DISTINCT FROM NULLIF(current_setting('app.tenant_id',true),'')::uuid
        OR NEW.created_by IS DISTINCT FROM NULLIF(current_setting('app.actor_user_id',true),'')::uuid
        OR NEW.id='00000000-0000-0000-0000-000000000000'::uuid
        OR EXISTS (SELECT 1 FROM public.invitation_dispatches WHERE tenant_id=NEW.tenant_id AND registration_id=NEW.registration_id AND status IN ('pending','processing','sending','uncertain'))
        OR NEW.status<>'pending' OR NEW.sequence<>0 OR NEW.attempts<>0
        OR NEW.lease_token IS NOT NULL OR NEW.lease_expires_at IS NOT NULL
        OR public.mail_eligible(NEW.tenant_id,NEW.registration_id,NEW.registration_revision,NEW.confirmation_id) IS NULL THEN
        RAISE EXCEPTION 'Current confirmed invitation required' USING ERRCODE='23514';
      END IF;
      NEW.created_at:=clock_timestamp(); NEW.available_at:=NEW.created_at;
      RETURN NEW;
    END $$;
    REVOKE ALL ON FUNCTION mail_dispatch_guard() FROM PUBLIC;
    CREATE TRIGGER mail_dispatch_guard BEFORE INSERT ON invitation_dispatches FOR EACH ROW EXECUTE FUNCTION mail_dispatch_guard();
    """)
    op.execute("""
    CREATE FUNCTION mail_mutation_guard() RETURNS trigger LANGUAGE plpgsql
    SET search_path=pg_catalog,public AS $$
    BEGIN
      IF TG_OP='UPDATE' AND TG_TABLE_NAME='invitation_dispatches'
        AND current_user=pg_get_userbyid((SELECT relowner FROM pg_class WHERE oid=TG_RELID))
        AND (to_jsonb(NEW)-ARRAY['status','sequence','attempts','available_at','lease_token','lease_expires_at'])
          =(to_jsonb(OLD)-ARRAY['status','sequence','attempts','available_at','lease_token','lease_expires_at'])
        AND NEW.sequence=OLD.sequence+1 THEN RETURN NEW; END IF;
      RAISE EXCEPTION 'Dispatch history is immutable' USING ERRCODE='42501';
    END $$;
    REVOKE ALL ON FUNCTION mail_mutation_guard() FROM PUBLIC;
    CREATE TRIGGER mail_dispatch_mutation_guard BEFORE UPDATE OR DELETE ON invitation_dispatches FOR EACH ROW EXECUTE FUNCTION mail_mutation_guard();
    CREATE TRIGGER mail_dispatch_truncate_guard BEFORE TRUNCATE ON invitation_dispatches FOR EACH STATEMENT EXECUTE FUNCTION mail_mutation_guard();
    CREATE TRIGGER mail_history_guard BEFORE UPDATE OR DELETE ON invitation_dispatch_history FOR EACH ROW EXECUTE FUNCTION mail_mutation_guard();
    CREATE TRIGGER mail_history_truncate_guard BEFORE TRUNCATE ON invitation_dispatch_history FOR EACH STATEMENT EXECUTE FUNCTION mail_mutation_guard();
    """)
    op.execute("""
    CREATE FUNCTION mail_history_append() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,public AS $$
    BEGIN
      INSERT INTO public.invitation_dispatch_history(tenant_id,dispatch_id,sequence,event)
        VALUES(NEW.tenant_id,NEW.id,0,'queued'); RETURN NULL;
    END $$;
    REVOKE ALL ON FUNCTION mail_history_append() FROM PUBLIC;
    CREATE TRIGGER mail_history_append AFTER INSERT ON invitation_dispatches FOR EACH ROW EXECUTE FUNCTION mail_history_append();
    """)
    op.execute("""
    CREATE FUNCTION mail_transition(t uuid,d uuid,s text,e text,token uuid,expiry timestamptz,tries integer,due timestamptz)
    RETURNS void LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
    DECLARE n integer;
    BEGIN
      UPDATE public.invitation_dispatches SET status=s,sequence=sequence+1,lease_token=token,
        lease_expires_at=expiry,attempts=tries,available_at=due WHERE tenant_id=t AND id=d RETURNING sequence INTO n;
      INSERT INTO public.invitation_dispatch_history(tenant_id,dispatch_id,sequence,event) VALUES(t,d,n,e);
    END $$;
    REVOKE ALL ON FUNCTION mail_transition(uuid,uuid,text,text,uuid,timestamptz,integer,timestamptz) FROM PUBLIC;
    CREATE FUNCTION mail_claim(token uuid) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,public AS $$
    DECLARE q public.invitation_dispatches%ROWTYPE;
    BEGIN
      IF token IS NULL OR token='00000000-0000-0000-0000-000000000000'::uuid THEN RAISE EXCEPTION 'Invalid lease'; END IF;
      SELECT * INTO q FROM public.invitation_dispatches WHERE
        (status='pending' AND available_at<=clock_timestamp()) OR
        (status IN ('processing','sending') AND lease_expires_at<=clock_timestamp())
        ORDER BY available_at,tenant_id,id FOR UPDATE SKIP LOCKED LIMIT 1;
      IF q.id IS NULL THEN RETURN NULL; END IF;
      IF q.status='sending' THEN
        PERFORM public.mail_transition(q.tenant_id,q.id,'uncertain','uncertain',NULL,NULL,q.attempts,q.available_at);
        RETURN jsonb_build_object('parked',true);
      END IF;
      PERFORM public.mail_transition(q.tenant_id,q.id,'processing','claimed',token,clock_timestamp()+interval '300 seconds',q.attempts,q.available_at);
      RETURN jsonb_build_object('tenant_id',q.tenant_id,'id',q.id,'token',token);
    END $$;
    REVOKE ALL ON FUNCTION mail_claim(uuid) FROM PUBLIC;
    """)
    op.execute("""
    CREATE FUNCTION mail_begin(t uuid,d uuid,token uuid) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,public AS $$
    DECLARE q public.invitation_dispatches%ROWTYPE; address text;
    BEGIN
      SELECT * INTO q FROM public.invitation_dispatches WHERE tenant_id=t AND id=d;
      IF q.id IS NULL THEN RETURN NULL; END IF;
      PERFORM set_config('app.tenant_id',t::text,true);
      PERFORM set_config('app.actor_user_id',q.created_by::text,true);
      PERFORM 1 FROM public.institutions WHERE id=t FOR UPDATE;
      SELECT * INTO q FROM public.invitation_dispatches WHERE tenant_id=t AND id=d FOR UPDATE;
      IF q.status<>'processing' OR q.lease_token IS DISTINCT FROM token OR q.lease_expires_at<=clock_timestamp() THEN RETURN NULL; END IF;
      address:=public.mail_eligible(t,q.registration_id,q.registration_revision,q.confirmation_id);
      IF address IS NULL THEN
        PERFORM public.mail_transition(t,d,'suppressed','suppressed',NULL,NULL,q.attempts,q.available_at);
        RETURN NULL;
      END IF;
      PERFORM public.mail_transition(t,d,'sending','sending',token,clock_timestamp()+interval '300 seconds',q.attempts+1,q.available_at);
      RETURN jsonb_build_object('recipient',address,'requested_at',q.created_at);
    END $$;
    REVOKE ALL ON FUNCTION mail_begin(uuid,uuid,uuid) FROM PUBLIC;
    CREATE FUNCTION mail_finish(t uuid,d uuid,token uuid,outcome text) RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,public AS $$
    DECLARE q public.invitation_dispatches%ROWTYPE; next_status text; due timestamptz;
    BEGIN
      IF outcome NOT IN ('accepted','retryable','rejected','uncertain') OR outcome IS NULL THEN RAISE EXCEPTION 'Invalid outcome'; END IF;
      SELECT * INTO q FROM public.invitation_dispatches WHERE tenant_id=t AND id=d FOR UPDATE;
      IF q.id IS NULL OR q.status<>'sending' OR q.lease_token IS DISTINCT FROM token OR q.lease_expires_at<=clock_timestamp() THEN RETURN false; END IF;
      next_status:=outcome; due:=q.available_at;
      IF outcome='retryable' THEN
        next_status:=CASE WHEN q.attempts<3 THEN 'pending' ELSE 'rejected' END;
        due:=clock_timestamp()+make_interval(secs=>60*power(2,q.attempts-1)::integer);
      END IF;
      PERFORM public.mail_transition(t,d,next_status,outcome,NULL,NULL,q.attempts,due);
      RETURN true;
    END $$;
    REVOKE ALL ON FUNCTION mail_finish(uuid,uuid,uuid,text) FROM PUBLIC;
    CREATE FUNCTION mail_resolve(t uuid,d uuid,n integer,outcome text) RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,public AS $$
    DECLARE q public.invitation_dispatches%ROWTYPE;
    BEGIN
      IF outcome NOT IN ('accepted','rejected') OR outcome IS NULL THEN RAISE EXCEPTION 'Invalid resolution'; END IF;
      PERFORM 1 FROM public.institutions WHERE id=t FOR UPDATE;
      IF t IS DISTINCT FROM NULLIF(current_setting('app.tenant_id',true),'')::uuid OR NOT EXISTS (
        SELECT 1 FROM public.memberships m JOIN public.users u ON u.id=m.user_id JOIN public.institutions i ON i.id=m.tenant_id
        WHERE m.tenant_id=t AND m.user_id=NULLIF(current_setting('app.actor_user_id',true),'')::uuid
        AND m.role IN ('admin','coordinator') AND m.status='active' AND u.is_active AND i.status='active') THEN
        RAISE EXCEPTION 'Current staff required' USING ERRCODE='42501'; END IF;
      SELECT * INTO q FROM public.invitation_dispatches WHERE tenant_id=t AND id=d FOR UPDATE;
      IF q.id IS NULL OR q.status<>'uncertain' OR q.sequence<>n THEN RETURN false; END IF;
      PERFORM public.mail_transition(t,d,outcome,'resolved_'||outcome,NULL,NULL,q.attempts,q.available_at);
      RETURN true;
    END $$;
    REVOKE ALL ON FUNCTION mail_resolve(uuid,uuid,integer,text) FROM PUBLIC;
    CREATE FUNCTION mail_recover() RETURNS integer LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,public AS $$
    DECLARE q public.invitation_dispatches%ROWTYPE; n integer:=0;
    BEGIN
      FOR q IN SELECT * FROM public.invitation_dispatches WHERE status='sending' AND lease_expires_at<=clock_timestamp()
        ORDER BY lease_expires_at,tenant_id,id FOR UPDATE SKIP LOCKED LIMIT 20 LOOP
        PERFORM public.mail_transition(q.tenant_id,q.id,'uncertain','uncertain',NULL,NULL,q.attempts,q.available_at);
        n:=n+1;
      END LOOP;
      RETURN n;
    END $$;
    REVOKE ALL ON FUNCTION mail_recover() FROM PUBLIC;
    CREATE FUNCTION mail_queue_status() RETURNS jsonb LANGUAGE sql SECURITY DEFINER
    SET search_path=pg_catalog,public AS $$
      SELECT COALESCE(jsonb_object_agg(status,n),'{}'::jsonb) FROM
        (SELECT status,count(*) n FROM public.invitation_dispatches GROUP BY status) q
    $$;
    REVOKE ALL ON FUNCTION mail_queue_status() FROM PUBLIC;
    """)


def downgrade():
    op.execute("ALTER TABLE invitation_dispatches NO FORCE ROW LEVEL SECURITY")
    op.execute(
        "DO $$ BEGIN IF EXISTS(SELECT 1 FROM invitation_dispatches) THEN RAISE EXCEPTION 'Cannot discard dispatch history'; END IF; END $$"
    )
    for signature in (
        "mail_claim(uuid)",
        "mail_begin(uuid,uuid,uuid)",
        "mail_finish(uuid,uuid,uuid,text)",
        "mail_resolve(uuid,uuid,integer,text)",
        "mail_queue_status()",
        "mail_recover()",
        "mail_transition(uuid,uuid,text,text,uuid,timestamptz,integer,timestamptz)",
    ):
        op.execute(f"DROP FUNCTION {signature}")
    op.drop_table("invitation_dispatch_history")
    op.drop_table("invitation_dispatches")
    for name in ("mail_history_append", "mail_mutation_guard", "mail_dispatch_guard"):
        op.execute(f"DROP FUNCTION {name}()")
    op.execute("DROP FUNCTION mail_eligible(uuid,uuid,integer,uuid)")
