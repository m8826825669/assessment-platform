"""SCH-01 real restricted PostgreSQL queue, send barrier and uncertainty tests."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from uuid import UUID, uuid4

import psycopg
import pytest
import test_exam_invitations
from psycopg import sql
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.pool import NullPool
from test_question_review import context

from alembic import command
from app.db.provisioning import create_mail_worker, grant_mail_worker, grant_runtime, grant_worker
from app.notifications.delivery import DeliveryWorker, assert_mail_worker
from app.notifications.smtp import SMTPOutcome

pytestmark = pytest.mark.integration


class Transport:
    def __init__(self, status="accepted"):
        self.status, self.calls = status, []

    def send_invitation(self, recipient, identity, at):
        self.calls.append((recipient, identity, at))
        return SMTPOutcome(self.status, "data")


@pytest.fixture
def setup(security_database):
    journey = test_exam_invitations.invitation_setup.__wrapped__(security_database)
    db, staff, reviewer, candidates, sitting, body, rows, headers, inbox = journey
    db.staff, db.candidate, db.recipient = staff, headers[0], candidates[0]
    db.reg, db.sitting, db.journey = UUID(rows[0]["id"]), sitting, journey
    db.confirmation = uuid4()
    db.recipient_url = f"/api/v1/tenants/{db.ids['tenant_a']}/exam-email-recipients/{db.recipient}"
    response = db.client.put(
        db.recipient_url + "/decisions/" + str(db.confirmation),
        headers=staff,
        json={
            "action": "confirm",
            "expected_revision": 0,
            "email": db.recipient.hex + "@example.test",
            "confirmation_basis": "institution_offline_check",
        },
    )
    assert response.status_code == 200, response.text
    db.dispatch_id = uuid4()
    db.base = f"/api/v1/tenants/{db.ids['tenant_a']}/invitation-dispatches/"
    db.url = db.base + str(db.dispatch_id)
    db.body = {
        "registration_id": str(db.reg),
        "registration_revision": 1,
        "confirmation_id": str(db.confirmation),
    }
    parsed = make_url(db.admin_engine.url)
    dsn = parsed.set(drivername="postgresql").render_as_string(hide_password=False)
    db.mail_role, password = "assessment_test_mail_" + uuid4().hex[:20], "Fixture mail only " + uuid4().hex
    with psycopg.connect(dsn) as c:
        create_mail_worker(c, db.mail_role, password)
    db.mail_engine = create_engine(
        parsed.set(username=db.mail_role, password=password), hide_parameters=True, poolclass=NullPool
    )
    db.transport = Transport()
    db.mail = DeliveryWorker(db.mail_engine, db.transport)
    try:
        yield db
    finally:
        db.mail_engine.dispose()
        with psycopg.connect(dsn, autocommit=True) as c:
            with suppress(psycopg.Error):
                c.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(db.mail_role)))
            c.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(db.mail_role)))


def enqueue(db, body=None, identity=None, headers=None):
    return db.client.put(
        db.base + str(identity or db.dispatch_id), headers=headers or db.staff, json=body or db.body
    )


def status(db):
    response = db.client.get(db.url, headers=db.staff)
    assert response.status_code == 200, response.text
    return response.json()


def events(db):
    return db.client.get(db.url + "/history?limit=100", headers=db.staff).json()["items"]


def claim(db):
    return db.mail.call("SELECT public.mail_claim(:token)", {"token": uuid4()})


def begin(db, job):
    return db.mail.call(
        "SELECT public.mail_begin(:t,:d,:token)",
        {"t": UUID(job["tenant_id"]), "d": UUID(job["id"]), "token": UUID(job["token"])},
    )


def finish(db, job, outcome):
    return db.mail.call(
        "SELECT public.mail_finish(:t,:d,:token,:s)",
        {"t": UUID(job["tenant_id"]), "d": UUID(job["id"]), "token": UUID(job["token"]), "s": outcome},
    )


def expire(db):
    # Trusted test owner advances the fence to simulate elapsed database time without sleeping.
    with db.admin_engine.begin() as c:
        c.execute(
            text(
                "UPDATE invitation_dispatches SET sequence=sequence+1,lease_expires_at=clock_timestamp()-interval '1 second' WHERE id=:id"
            ),
            {"id": db.dispatch_id},
        )


def due(db):
    with db.admin_engine.begin() as c:
        c.execute(
            text(
                "UPDATE invitation_dispatches SET sequence=sequence+1,available_at=clock_timestamp()-interval '1 second' WHERE id=:id"
            ),
            {"id": db.dispatch_id},
        )


def test_request_replay_conflict_one_binding_and_no_network(setup):
    db = setup
    assert db.client.get("/api/v1/ready").status_code == 200
    first = enqueue(db)
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "pending" and first.json()["attempts"] == 0
    assert enqueue(db).json() == first.json()
    assert enqueue(db, identity=uuid4()).status_code == 409
    assert enqueue(db, {**db.body, "registration_revision": 2}).status_code == 409
    assert len(events(db)) == 1 and not db.transport.calls
    with db.admin_engine.begin() as c:
        context(c, db)
        assert (
            c.scalar(
                text("SELECT count(*) FROM audit_records WHERE action='exam.invitation_dispatch_requested'")
            )
            == 1
        )
        payloads = str(c.scalars(text("SELECT payload FROM outbox_events")).all())
    output = first.text + payloads + str(events(db))
    assert db.recipient.hex + "@example.test" not in output and "lease_token" not in output


def test_send_and_history_are_separate_from_candidate_ack(setup):
    db = setup
    assert enqueue(db).status_code == 200
    assert db.mail.run_once() == 1
    assert status(db)["status"] == "accepted" and status(db)["attempts"] == 1
    assert [r["event"] for r in reversed(events(db))] == ["queued", "claimed", "sending", "accepted"]
    assert db.transport.calls[0][0] == db.recipient.hex + "@example.test"
    assert db.transport.calls[0][1] == db.dispatch_id
    assert db.mail.run_once() == 0 and len(db.transport.calls) == 1
    with db.admin_engine.begin() as c:
        assert c.scalar(text("SELECT count(*) FROM registration_acceptances")) == 0
    assert enqueue(db).json()["status"] == "accepted"


@pytest.mark.parametrize("who", ["candidate", "foreign", "anonymous"])
def test_staff_only_and_cross_tenant_denial(setup, who):
    db = setup
    headers = {"candidate": db.candidate, "foreign": db.login("admin_b"), "anonymous": {}}[who]
    response = db.client.put(db.url, headers=headers, json=db.body)
    assert response.status_code in {401, 403, 404}
    assert db.client.get(db.url, headers=headers).status_code in {401, 403, 404}


@pytest.mark.parametrize("part", ["unconfirmed", "foreign_confirmation", "revision", "withdraw", "cancel"])
def test_enqueue_requires_current_invitation_and_exact_confirmation(setup, part):
    db = setup
    body = dict(db.body)
    if part == "unconfirmed":
        assert (
            db.client.put(
                db.recipient_url + "/decisions/" + str(uuid4()),
                headers=db.staff,
                json={"action": "revoke", "expected_revision": 1},
            ).status_code
            == 200
        )
    elif part == "foreign_confirmation":
        body["confirmation_id"] = str(uuid4())
    elif part == "revision":
        body["registration_revision"] = 2
    elif part == "withdraw":
        assert (
            db.client.put(
                db.sitting + "/registrations/" + str(db.reg) + "/changes/" + str(uuid4()),
                headers=db.staff,
                json={"action": "withdraw", "expected_revision": 1, "reason": "Synthetic withdrawal"},
            ).status_code
            == 200
        )
    else:
        assert (
            db.client.put(
                db.sitting + "/cancellation", headers=db.staff, json={"reason_code": "administrative"}
            ).status_code
            == 200
        )
    assert enqueue(db, body).status_code == 409


@pytest.mark.parametrize(
    "change",
    [
        "address",
        "membership",
        "account",
        "revocation",
        "revision",
        "cancel",
        "closed",
        "institution",
        "staff",
    ],
)
def test_worker_suppresses_live_changes(setup, change):
    db = setup
    assert enqueue(db).status_code == 200
    if change == "revocation":
        assert (
            db.client.put(
                db.recipient_url + "/decisions/" + str(uuid4()),
                headers=db.staff,
                json={"action": "revoke", "expected_revision": 1},
            ).status_code
            == 200
        )
    elif change == "cancel":
        assert (
            db.client.put(
                db.sitting + "/cancellation", headers=db.staff, json={"reason_code": "administrative"}
            ).status_code
            == 200
        )
    elif change == "revision":
        assert (
            db.client.put(
                db.sitting + "/registrations/" + str(db.reg) + "/changes/" + str(uuid4()),
                headers=db.staff,
                json={"action": "withdraw", "expected_revision": 1, "reason": "Synthetic withdrawal"},
            ).status_code
            == 200
        )
    else:
        with db.admin_engine.begin() as c:
            context(c, db)
            if change == "address":
                c.execute(
                    text("UPDATE users SET email='changed@example.test' WHERE id=:id"), {"id": db.recipient}
                )
            elif change == "membership":
                c.execute(
                    text("UPDATE memberships SET status='suspended' WHERE user_id=:id"), {"id": db.recipient}
                )
            elif change == "account":
                c.execute(text("UPDATE users SET is_active=false WHERE id=:id"), {"id": db.recipient})
            elif change == "institution":
                c.execute(
                    text("UPDATE institutions SET status='suspended' WHERE id=:id"),
                    {"id": db.ids["tenant_a"]},
                )
            elif change == "staff":
                creator = enqueue(db).json()["created_by"]
                c.execute(
                    text("UPDATE memberships SET role='author' WHERE user_id=:id"), {"id": UUID(creator)}
                )
            else:
                c.execute(text("ALTER TABLE exam_sittings DISABLE TRIGGER exam_sitting_guard"))
                c.execute(
                    text(
                        "UPDATE exam_sittings SET opens_at=clock_timestamp()-interval '3 hours',closes_at=clock_timestamp()-interval '1 hour' WHERE id=:id"
                    ),
                    {"id": UUID(db.sitting.rsplit("/", 1)[1])},
                )
                c.execute(text("ALTER TABLE exam_sittings ENABLE TRIGGER exam_sitting_guard"))
    assert db.mail.run_once() == 1 and not db.transport.calls
    with db.admin_engine.begin() as c:
        assert (
            c.scalar(text("SELECT status FROM invitation_dispatches WHERE id=:d"), {"d": db.dispatch_id})
            == "suppressed"
        )


@pytest.mark.parametrize("outcome", ["uncertain", "rejected", "retryable"])
def test_outcome_classification_and_bounded_retries(setup, outcome):
    db = setup
    assert enqueue(db).status_code == 200
    db.transport.status = outcome
    assert db.mail.run_once() == 1
    if outcome == "retryable":
        assert status(db)["status"] == "pending" and db.mail.run_once() == 0
        for _ in range(2):
            due(db)
            assert db.mail.run_once() == 1
        assert status(db)["status"] == "rejected" and len(db.transport.calls) == 3
    else:
        assert status(db)["status"] == outcome and db.mail.run_once() == 0
        assert len(db.transport.calls) == 1


def test_crash_before_send_barrier_reclaims_and_fences_old_worker(setup):
    db = setup
    assert enqueue(db).status_code == 200
    old = claim(db)
    expire(db)
    new = claim(db)
    assert begin(db, old) is None
    assert begin(db, new) is not None
    assert finish(db, new, "accepted")
    assert not finish(db, old, "accepted")


def test_crash_after_barrier_parks_and_never_resends(setup):
    db = setup
    assert enqueue(db).status_code == 200
    job = claim(db)
    assert begin(db, job) is not None
    expire(db)
    assert db.mail.run_once() == 1
    assert status(db)["status"] == "uncertain" and not db.transport.calls
    assert not finish(db, job, "accepted") and db.mail.run_once() == 0
    assert enqueue(db, identity=uuid4()).status_code == 409


def test_acceptance_then_receipt_write_failure_is_not_retried(setup, monkeypatch):
    db = setup
    assert enqueue(db).status_code == 200
    original = db.mail.call

    def fail(statement, values=None):
        if "mail_finish" in statement:
            raise RuntimeError("synthetic receipt failure")
        return original(statement, values)

    monkeypatch.setattr(db.mail, "call", fail)
    with pytest.raises(RuntimeError):
        db.mail.run_once()
    assert len(db.transport.calls) == 1
    monkeypatch.setattr(db.mail, "call", original)
    expire(db)
    db.mail.run_once()
    assert status(db)["status"] == "uncertain" and len(db.transport.calls) == 1


def test_barrier_commit_failure_prevents_network(setup, monkeypatch):
    db = setup
    assert enqueue(db).status_code == 200
    original = db.mail.call

    def fail(statement, values=None):
        result = original(statement, values)
        if "mail_begin" in statement:
            raise RuntimeError("synthetic lost commit response")
        return result

    monkeypatch.setattr(db.mail, "call", fail)
    with pytest.raises(RuntimeError):
        db.mail.run_once()
    assert not db.transport.calls
    monkeypatch.setattr(db.mail, "call", original)
    expire(db)
    db.mail.run_once()
    assert status(db)["status"] == "uncertain"


def test_concurrent_workers_reserve_only_one_send(setup):
    db = setup
    assert enqueue(db).status_code == 200
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: DeliveryWorker(db.mail_engine, db.transport).run_once(), range(2)))
    assert sum(results) == 1 and len(db.transport.calls) == 1 and status(db)["status"] == "accepted"


def test_concurrent_request_keys_produce_only_one_intent(setup):
    db = setup
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: enqueue(db, identity=uuid4()).status_code, range(2)))
    assert sorted(results) == [200, 409]


@pytest.mark.parametrize(
    "table",
    [
        "invitation_dispatches",
        "invitation_dispatch_history",
        "audit_records",
        "outbox_events",
        "outbox_deliveries",
    ],
)
def test_atomic_intent_rollback(setup, table):
    db = setup
    with db.admin_engine.begin() as c:
        before = c.scalar(text("SELECT count(*) FROM audit_records"))

    def fail(conn, cursor, statement, params, ctx, many):
        if statement.startswith("INSERT INTO " + table):
            raise SQLAlchemyError("synthetic failure")

    # History is SQL-trigger inserted, so inject its failure with a database trigger instead.
    if table == "invitation_dispatch_history":
        with db.admin_engine.begin() as c:
            c.execute(
                text(
                    "CREATE FUNCTION fail_mail_history() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'synthetic history failure'; END $$"
                )
            )
            c.execute(
                text(
                    "CREATE TRIGGER fail_mail_history BEFORE INSERT ON invitation_dispatch_history FOR EACH ROW EXECUTE FUNCTION fail_mail_history()"
                )
            )
    else:
        event.listen(db.client.app.state.database.engine, "before_cursor_execute", fail)
    try:
        assert enqueue(db).status_code == 503
    finally:
        if table != "invitation_dispatch_history":
            event.remove(db.client.app.state.database.engine, "before_cursor_execute", fail)
    with db.admin_engine.begin() as c:
        assert c.scalar(text("SELECT count(*) FROM invitation_dispatches")) == 0
        assert c.scalar(text("SELECT count(*) FROM invitation_dispatch_history")) == 0
        assert c.scalar(text("SELECT count(*) FROM audit_records")) == before


def test_privilege_separation_and_no_arbitrary_contact_lookup(setup):
    db = setup
    with db.mail_engine.begin() as c:
        assert_mail_worker(c)
    for table in (
        "users",
        "memberships",
        "email_recipient_decisions",
        "invitation_dispatches",
        "invitation_dispatch_history",
        "question_versions",
        "outbox_events",
    ):
        with pytest.raises(DBAPIError), db.mail_engine.begin() as c:
            c.execute(text("SELECT * FROM " + table))
    for function in (
        "mail_claim(:token)",
        "mail_begin(:token,:token,:token)",
        "mail_finish(:token,:token,:token,'accepted')",
    ):
        with pytest.raises(DBAPIError), db.runtime_engine.begin() as c:
            c.execute(text("SELECT public." + function), {"token": uuid4()})
    with pytest.raises(DBAPIError), db.mail_engine.begin() as c:
        c.execute(
            text("SELECT public.mail_resolve(:t,:d,1,'accepted')"), {"t": db.ids["tenant_a"], "d": uuid4()}
        )
    parsed = make_url(db.admin_engine.url)
    with psycopg.connect(parsed.set(drivername="postgresql").render_as_string(hide_password=False)) as c:
        for grant in (grant_runtime, grant_worker):
            with pytest.raises(ValueError):
                grant(c, db.mail_role)
        with pytest.raises(ValueError):
            grant_mail_worker(c, make_url(db.runtime_url).username)


def test_reviewed_resolution_is_fenced_audited_and_never_requeues(setup):
    db = setup
    assert enqueue(db).status_code == 200
    db.transport.status = "uncertain"
    db.mail.run_once()
    sequence = status(db)["sequence"]
    body = {"expected_sequence": sequence, "outcome": "accepted", "basis": "provider_evidence_reviewed"}
    resolved = db.client.post(db.url + "/resolve", headers=db.staff, json=body)
    assert resolved.status_code == 200, resolved.text
    assert db.client.post(db.url + "/resolve", headers=db.staff, json=body).json() == resolved.json()
    assert (
        db.client.post(
            db.url + "/resolve", headers=db.staff, json={**body, "outcome": "rejected"}
        ).status_code
        == 409
    )
    assert events(db)[0]["event"] == "resolved_accepted" and db.mail.run_once() == 0
    assert len(db.transport.calls) == 1


@pytest.mark.parametrize("table", ["invitation_dispatches", "invitation_dispatch_history"])
@pytest.mark.parametrize("operation", ["UPDATE", "DELETE", "TRUNCATE"])
def test_history_and_binding_are_protected(setup, table, operation):
    db = setup
    assert enqueue(db).status_code == 200
    statement = {
        "UPDATE": "UPDATE "
        + table
        + (" SET registration_revision=9" if table == "invitation_dispatches" else " SET event='accepted'"),
        "DELETE": "DELETE FROM " + table,
        "TRUNCATE": "TRUNCATE " + table + " CASCADE",
    }[operation]
    for engine in (db.admin_engine, db.runtime_engine):
        with pytest.raises(DBAPIError), engine.begin() as c:
            c.execute(text(statement))


def test_migration_roundtrip_empty_and_populated_refusal(test_database):
    _, engine, config, migrate = test_database
    migrate()
    with engine.begin() as c:
        config.attributes["connection"] = c
        command.check(config)
        command.downgrade(config, "0021_email_recipient_decisions")
        command.upgrade(config, "head")
        command.check(config)
    config.attributes.pop("connection", None)


@pytest.mark.parametrize(
    "mode,expected", [("success", "accepted"), ("rcpt550", "rejected"), ("drop_after_body", "uncertain")]
)
def test_real_loopback_starttls_end_to_end(setup, mode, expected, caplog):
    import importlib.util
    from pathlib import Path

    from app.notifications.smtp import SMTPTransport

    spec = importlib.util.spec_from_file_location(
        "dispatch_smtp_fixture", Path(__file__).parents[1] / "test_invitation_smtp.py"
    )
    fixture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixture)
    db = setup
    assert enqueue(db).status_code == 200
    with fixture.smtp_server(mode) as server:
        worker = DeliveryWorker(
            db.mail_engine, SMTPTransport(fixture.settings(server["port"]), context=fixture.trusted_context())
        )
        assert worker.run_once() == 1
    assert status(db)["status"] == expected
    assert len(server["messages"]) == (0 if mode == "rcpt550" else 1)
    if server["messages"]:
        message = server["messages"][0]
        assert (db.recipient.hex + "@example.test").encode() in message
        assert db.dispatch_id.hex.encode() in message
        assert b"https://assessment.example.test/" in message and b"Grammar sitting" not in message
    assert worker.run_once() == 0
    assert (
        "PRIVATE_SERVER_DETAIL" not in caplog.text and db.recipient.hex + "@example.test" not in caplog.text
    )


def test_non_superuser_function_owner_obeys_forced_policies(setup):
    db = setup
    owner = "assessment_test_mail_owner_" + uuid4().hex[:15]
    with db.admin_engine.begin() as c:
        original = c.scalar(text("SELECT current_user"))
        c.exec_driver_sql('CREATE ROLE "' + owner + '" NOLOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT')
        for (table,) in c.execute(text("SELECT tablename FROM pg_tables WHERE schemaname='public'")):
            c.exec_driver_sql('ALTER TABLE public."' + table + '" OWNER TO "' + owner + '"')
        functions = list(
            c.scalars(
                text(
                    "SELECT p.oid::regprocedure::text FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public'"
                )
            )
        )
        for function in functions:
            c.exec_driver_sql("ALTER FUNCTION " + function + ' OWNER TO "' + owner + '"')
    try:
        assert db.client.get("/api/v1/ready").status_code == 200
        response = enqueue(db)
        assert response.status_code == 200, response.text
        assert db.mail.run_once() == 1 and status(db)["status"] == "accepted"
    finally:
        with db.admin_engine.begin() as c:
            c.exec_driver_sql('REASSIGN OWNED BY "' + owner + '" TO "' + original + '"')
            c.exec_driver_sql('DROP OWNED BY "' + owner + '"')
            c.exec_driver_sql('DROP ROLE "' + owner + '"')


def test_resolution_audit_failure_rolls_back_status(setup):
    db = setup
    assert enqueue(db).status_code == 200
    db.transport.status = "uncertain"
    db.mail.run_once()
    before = status(db)

    def fail(conn, cursor, statement, params, ctx, many):
        if statement.startswith("INSERT INTO audit_records"):
            raise SQLAlchemyError("synthetic resolve failure")

    event.listen(db.client.app.state.database.engine, "before_cursor_execute", fail)
    try:
        response = db.client.post(
            db.url + "/resolve",
            headers=db.staff,
            json={
                "expected_sequence": before["sequence"],
                "outcome": "rejected",
                "basis": "provider_evidence_reviewed",
            },
        )
        assert response.status_code == 503
    finally:
        event.remove(db.client.app.state.database.engine, "before_cursor_execute", fail)
    assert status(db) == before


@pytest.mark.parametrize("action", ["guard", "grant", "public_execute"])
def test_readiness_or_worker_checks_refuse_weakened_boundary(setup, action):
    db = setup
    with db.admin_engine.begin() as c:
        if action == "guard":
            c.execute(text("ALTER TABLE invitation_dispatches DISABLE TRIGGER mail_dispatch_guard"))
        elif action == "grant":
            c.exec_driver_sql('GRANT SELECT ON users TO "' + db.mail_role + '"')
        else:
            c.execute(text("GRANT EXECUTE ON FUNCTION mail_claim(uuid) TO PUBLIC"))
    if action == "grant":
        with pytest.raises(ValueError):
            db.mail.status()
    else:
        assert db.client.get("/api/v1/ready").status_code == 503


def test_replay_requires_current_staff_authority_and_foreign_ids_hidden(setup):
    db = setup
    assert enqueue(db).status_code == 200
    foreign = db.url.replace(str(db.ids["tenant_a"]), str(db.ids["tenant_b"]))
    assert db.client.get(foreign, headers=db.login("admin_b")).status_code == 404
    with db.admin_engine.begin() as c:
        context(c, db)
        c.execute(text("UPDATE memberships SET role='author' WHERE user_id=:u"), {"u": db.ids["candidate"]})
    assert enqueue(db).status_code == 403
    assert db.client.get(db.url + "/history", headers=db.staff).status_code == 403


def test_uncertain_dispatch_blocks_new_confirmation_bypass_and_recovery_never_sends(setup):
    db = setup
    assert enqueue(db).status_code == 200
    job = claim(db)
    assert begin(db, job) is not None
    expire(db)
    assert db.mail.recover() == 1 and db.mail.recover() == 0
    assert status(db)["status"] == "uncertain" and not db.transport.calls
    new = uuid4()
    assert (
        db.client.put(
            db.recipient_url + "/decisions/" + str(new),
            headers=db.staff,
            json={
                "action": "confirm",
                "expected_revision": 1,
                "email": db.recipient.hex + "@example.test",
                "confirmation_basis": "institution_offline_check",
            },
        ).status_code
        == 200
    )
    assert enqueue(db, {**db.body, "confirmation_id": str(new)}, identity=uuid4()).status_code == 409


def test_adapter_exception_is_uncertain_and_not_automatically_retried(setup):
    db = setup
    assert enqueue(db).status_code == 200

    class Broken:
        def send_invitation(self, *args):
            raise RuntimeError("PRIVATE_ADAPTER_DETAIL")

    worker = DeliveryWorker(db.mail_engine, Broken())
    assert worker.run_once() == 1 and status(db)["status"] == "uncertain"
    assert worker.run_once() == 0


def test_populated_downgrade_refuses_history_removal(setup):
    from pathlib import Path

    from alembic.config import Config

    db = setup
    assert enqueue(db).status_code == 200
    config = Config(str(Path(__file__).parents[2] / "alembic.ini"))
    with pytest.raises(DBAPIError), db.admin_engine.begin() as c:
        config.attributes["connection"] = c
        command.downgrade(config, "0021_email_recipient_decisions")
    assert status(db)["status"] == "pending"


def test_direct_sql_cannot_forge_dispatch_binding_or_preaccepted_state(setup):
    db = setup
    for changes in (
        {"registration_revision": 99},
        {"confirmation_id": uuid4()},
        {"status": "accepted"},
        {"created_by": db.recipient},
        {"id": UUID(int=0)},
    ):
        values = {
            "t": db.ids["tenant_a"],
            "id": uuid4(),
            "registration_id": db.reg,
            "registration_revision": 1,
            "confirmation_id": db.confirmation,
            "created_by": db.ids["candidate"],
            "status": "pending",
            **changes,
        }
        with pytest.raises(DBAPIError), db.runtime_engine.begin() as c:
            context(c, db, actor="candidate")
            c.execute(
                text(
                    "INSERT INTO invitation_dispatches(tenant_id,id,registration_id,registration_revision,confirmation_id,created_by,status) VALUES(:t,:id,:registration_id,:registration_revision,:confirmation_id,:created_by,:status)"
                ),
                values,
            )


def test_real_tls_acceptance_then_database_receipt_failure_is_uncertain(setup):
    import importlib.util
    from pathlib import Path

    from app.notifications.smtp import SMTPTransport

    spec = importlib.util.spec_from_file_location(
        "dispatch_receipt_smtp_fixture", Path(__file__).parents[1] / "test_invitation_smtp.py"
    )
    fixture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixture)
    db = setup
    assert enqueue(db).status_code == 200
    with db.admin_engine.begin() as c:
        c.execute(
            text(
                "CREATE FUNCTION fail_accepted_history() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF NEW.event='accepted' THEN RAISE EXCEPTION 'synthetic accepted history failure'; END IF; RETURN NEW; END $$"
            )
        )
        c.execute(
            text(
                "CREATE TRIGGER fail_accepted_history BEFORE INSERT ON invitation_dispatch_history FOR EACH ROW EXECUTE FUNCTION fail_accepted_history()"
            )
        )
    with fixture.smtp_server() as server:
        worker = DeliveryWorker(
            db.mail_engine, SMTPTransport(fixture.settings(server["port"]), context=fixture.trusted_context())
        )
        with pytest.raises(DBAPIError):
            worker.run_once()
    assert len(server["messages"]) == 1
    assert status(db)["status"] == "sending"
    assert events(db)[0]["event"] == "sending"
    expire(db)
    assert db.mail.recover() == 1 and status(db)["status"] == "uncertain"
    assert db.mail.run_once() == 0


def test_publication_archive_alone_does_not_suppress_existing_sitting_notice(setup):
    db = setup
    assert enqueue(db).status_code == 200
    publication = db.journey[5]["publication_id"]
    url = f"/api/v1/tenants/{db.ids['tenant_a']}/exam-blueprints/publications/{publication}/archive"
    response = db.client.put(url, headers=db.staff, json={"reason_code": "no_longer_needed"})
    assert response.status_code == 200, response.text
    assert db.mail.run_once() == 1 and status(db)["status"] == "accepted"
    assert len(db.transport.calls) == 1
