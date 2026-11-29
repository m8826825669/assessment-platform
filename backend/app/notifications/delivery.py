"""Function-only mail delivery. Commit the send barrier before touching the network."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import text

from app.db.database import EXPECTED_DATABASE_REVISION, RLS_CONFIGURED, RUNTIME_ROLE_SAFE
from app.db.provisioning import MAIL_WORKER_FUNCTIONS
from app.notifications.smtp import SMTPOutcome


def assert_mail_worker(connection):
    if (
        connection.scalar(text("SELECT version_num FROM alembic_version")) != EXPECTED_DATABASE_REVISION
        or not connection.scalar(RUNTIME_ROLE_SAFE)
        or not connection.scalar(RLS_CONFIGURED)
    ):
        raise ValueError("Restricted mail role and current schema required")
    for (table,) in connection.execute(
        text("SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename<>'alembic_version'")
    ):
        if connection.scalar(
            text(
                "SELECT has_any_column_privilege(current_user,:t,'SELECT,INSERT,UPDATE,REFERENCES') OR has_table_privilege(current_user,:t,'DELETE,TRUNCATE,TRIGGER')"
            ),
            {"t": table},
        ):
            raise ValueError("Mail worker must have no direct business table access")
    for signature in MAIL_WORKER_FUNCTIONS:
        if not connection.scalar(
            text("SELECT has_function_privilege(current_user,:f,'EXECUTE')"), {"f": "public." + signature}
        ):
            raise ValueError("Mail worker function grants required")
    for signature in (
        "mail_resolve(uuid,uuid,integer,text)",
        "mail_eligible(uuid,uuid,integer,uuid)",
        "mail_transition(uuid,uuid,text,text,uuid,timestamptz,integer,timestamptz)",
    ):
        if connection.scalar(
            text("SELECT has_function_privilege(current_user,:f,'EXECUTE')"), {"f": "public." + signature}
        ):
            raise ValueError("Mail worker has excess function privileges")


class DeliveryWorker:
    def __init__(self, engine, transport):
        self.engine, self.transport = engine, transport

    def call(self, statement, values=None):
        with self.engine.begin() as connection:
            assert_mail_worker(connection)
            result = connection.scalar(text(statement), values or {})
        # A commit exception prevents any caller from using the returned send reservation.
        return result

    def run_once(self, limit=1):
        if type(limit) is not int or not 1 <= limit <= 20:
            raise ValueError("Use a batch limit from 1 to 20")
        processed = 0
        for _ in range(limit):
            job = self.call("SELECT public.mail_claim(:token)", {"token": uuid4()})
            if job is None:
                break
            processed += 1
            if job.get("parked"):
                continue
            args = {"t": UUID(job["tenant_id"]), "d": UUID(job["id"]), "token": UUID(job["token"])}
            protected = self.call("SELECT public.mail_begin(:t,:d,:token)", args)
            if protected is None:
                continue
            try:
                outcome = self.transport.send_invitation(
                    protected["recipient"], args["d"], datetime.fromisoformat(protected["requested_at"])
                )
                if not isinstance(outcome, SMTPOutcome):
                    outcome = SMTPOutcome("uncertain", "adapter")
            except Exception:
                # Adapter exceptions might have occurred after DATA; never assume unsent.
                outcome = SMTPOutcome("uncertain", "adapter")
            finally:
                protected.clear()
            self.call("SELECT public.mail_finish(:t,:d,:token,:outcome)", {**args, "outcome": outcome.status})
        return processed

    def recover(self):
        return self.call("SELECT public.mail_recover()")

    def status(self):
        return self.call("SELECT public.mail_queue_status()")
