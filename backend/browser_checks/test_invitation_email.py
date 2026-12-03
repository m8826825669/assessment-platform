"""SCH-01 real coordinator email browser journeys; no external SMTP execution."""

import os
import shutil
import socket
import subprocess
import threading
import time
from contextlib import suppress
from pathlib import Path
from uuid import uuid4

import psycopg
import uvicorn
from psycopg import sql
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from test_exam_invitations import invitation_setup
from test_question_review import context

from app.db.models import Membership
from app.db.provisioning import create_mail_worker
from app.notifications.delivery import DeliveryWorker
from app.notifications.smtp import SMTPOutcome


def test_real_coordinator_invitation_email_journeys(security_database):
    db = security_database
    db.client.app.state.settings = db.settings.model_copy(
        update={"login_account_limit": 100, "login_ip_limit": 200}
    )
    journey = invitation_setup.__wrapped__(db)
    _, staff, _, candidates, sitting, _, rows, _, _ = journey
    confirmation, dispatch = uuid4(), uuid4()
    base = f"/api/v1/tenants/{db.ids['tenant_a']}"
    response = db.client.put(
        f"{base}/exam-email-recipients/{candidates[1]}/decisions/{confirmation}",
        headers=staff,
        json={
            "action": "confirm",
            "expected_revision": 0,
            "email": candidates[1].hex + "@example.test",
            "confirmation_basis": "institution_offline_check",
        },
    )
    assert response.status_code == 200, response.text
    response = db.client.put(
        f"{base}/invitation-dispatches/{dispatch}",
        headers=staff,
        json={
            "registration_id": rows[1]["id"],
            "registration_revision": 1,
            "confirmation_id": str(confirmation),
        },
    )
    assert response.status_code == 200, response.text
    with db.admin_engine.begin() as connection:
        context(connection, db, tenant="b")
        connection.execute(
            Membership.__table__.insert().values(
                id=uuid4(), tenant_id=db.ids["tenant_b"], user_id=db.ids["candidate"], role="coordinator"
            )
        )
    parsed = make_url(db.admin_engine.url)
    dsn = parsed.set(drivername="postgresql").render_as_string(hide_password=False)
    role, password = "assessment_test_mail_browser_" + uuid4().hex[:12], "Fixture only " + uuid4().hex
    with psycopg.connect(dsn) as connection:
        create_mail_worker(connection, role, password)
    engine = create_engine(parsed.set(username=role, password=password), hide_parameters=True)

    class SyntheticUncertain:
        calls = 0

        def send_invitation(self, *args):
            self.calls += 1
            return SMTPOutcome("uncertain", "synthetic")

    transport = SyntheticUncertain()
    listener = None
    thread = None
    server = None
    try:
        assert DeliveryWorker(engine, transport).run_once() == 1 and transport.calls == 1
        root = Path(__file__).resolve().parents[2]
        npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
        assert npm and (root / "frontend/node_modules/next").is_dir(), "Run npm ci in frontend first"
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(128)
        server = uvicorn.Server(
            uvicorn.Config(db.client.app, log_level="warning", access_log=False, lifespan="off")
        )
        thread = threading.Thread(target=lambda: server.run(sockets=[listener]), daemon=True)
        thread.start()
        environment = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith("ASSESSMENT_") and key not in {"DATABASE_URL", "MIGRATION_URL"}
        }
        environment.update(
            ASSESSMENT_API_ORIGIN=f"http://127.0.0.1:{listener.getsockname()[1]}",
            ASSESSMENT_BROWSER_PASSWORD=db.password,
            ASSESSMENT_BROWSER_TENANT=str(db.ids["tenant_a"]),
            ASSESSMENT_BROWSER_OTHER_TENANT=str(db.ids["tenant_b"]),
            ASSESSMENT_BROWSER_MAIL_SITTING=sitting.rsplit("/", 1)[1],
            ASSESSMENT_BROWSER_MAIL_REG=rows[0]["id"],
            ASSESSMENT_BROWSER_MAIL_UNCERTAIN_REG=rows[1]["id"],
            ASSESSMENT_BROWSER_MAIL_DISPATCH=str(dispatch),
            ASSESSMENT_BROWSER_MAIL_EMAIL=candidates[0].hex + "@example.test",
            ASSESSMENT_MAIL_BROWSER_GATE="1",
            ASSESSMENT_BROWSER_EXECUTABLE=os.environ.get("ASSESSMENT_BROWSER_EXECUTABLE", ""),
            NEXT_TELEMETRY_DISABLED="1",
        )
        deadline = time.monotonic() + 20
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.1)
        assert server.started, "Isolated email browser API did not start"
        result = subprocess.run(
            [npm, "run", "test:browser", "--", "invitation-mail.spec.ts"],
            cwd=root / "frontend",
            env=environment,
            check=False,
        )
        assert result.returncode == 0, "Invitation email browser gate failed; inspect Playwright output"
        assert transport.calls == 1, "Browser actions must never invoke SMTP"
        with db.admin_engine.begin() as connection:
            context(connection, db)
            assert connection.scalar(text("SELECT count(*) FROM email_recipient_decisions")) == 3
            assert connection.scalar(text("SELECT count(*) FROM invitation_dispatches")) == 2
            assert connection.scalar(text("SELECT count(*) FROM registration_acceptances")) == 0
            for action, count in [
                ("exam.invitation_dispatch_requested", 2),
                ("exam.invitation_dispatch_resolved", 1),
                ("exam.email_recipient_confirmed", 2),
                ("exam.email_recipient_revoked", 1),
            ]:
                assert (
                    connection.scalar(
                        text("SELECT count(*) FROM audit_records WHERE action=:a"), {"a": action}
                    )
                    == count
                )
            assert (
                connection.scalar(
                    text("SELECT status FROM invitation_dispatches WHERE id=:id"), {"id": dispatch}
                )
                == "accepted"
            )
            assert (
                connection.scalar(text("SELECT count(*) FROM invitation_dispatches WHERE status='pending'"))
                == 1
            )
    finally:
        if server:
            server.should_exit = True
        if thread:
            thread.join(timeout=15)
        if listener:
            listener.close()
        engine.dispose()
        with psycopg.connect(dsn, autocommit=True) as connection:
            with suppress(psycopg.Error):
                connection.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)))
            connection.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))
