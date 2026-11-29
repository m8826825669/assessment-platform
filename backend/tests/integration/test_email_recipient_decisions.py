"""SCH-01 staff recipient confirmation: PostgreSQL authority, privacy and history."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import event, insert, select, text, update
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from test_question_review import context

from alembic import command
from app.db.models import EmailRecipientDecision, Membership, User

pytestmark = pytest.mark.integration


@pytest.fixture
def setup(security_database):
    db = security_database
    with db.admin_engine.begin() as c:
        context(c, db)
        c.execute(
            insert(Membership).values(
                id=uuid4(), tenant_id=db.ids["tenant_a"], user_id=db.ids["outsider"], role="coordinator"
            )
        )
    db.staff = db.login("outsider")
    db.candidate = db.login("candidate")
    db.recipient = db.ids["candidate"]
    db.url = f"/api/v1/tenants/{db.ids['tenant_a']}/exam-email-recipients/{db.recipient}"
    return db


def payload(revision=0, **values):
    return {
        "action": "confirm",
        "expected_revision": revision,
        "email": "candidate@example.test",
        "confirmation_basis": "institution_offline_check",
        **values,
    }


def decide(db, body=None, identity=None, headers=None):
    return db.client.put(
        db.url + "/decisions/" + str(identity or uuid4()), headers=headers or db.staff, json=body or payload()
    )


def counts(db):
    with db.admin_engine.begin() as c:
        return tuple(
            c.scalar(text(f"SELECT count(*) FROM {table}"))
            for table in ("email_recipient_decisions", "audit_records", "outbox_events")
        )


def test_confirmation_replay_revocation_and_current_state_are_separate(setup):
    db = setup
    assert db.client.get("/api/v1/ready").status_code == 200
    assert db.client.get(db.url, headers=db.staff).json()["revision"] == 0
    identity = uuid4()
    first = decide(db, identity=identity)
    assert first.status_code == 200, first.text
    assert first.json()["confirmation_basis"] == "institution_offline_check"
    before = counts(db)
    assert decide(db, identity=identity).json() == first.json() and counts(db) == before
    assert decide(db, payload(email="other@example.test"), identity).status_code == 409
    assert db.client.get(db.url, headers=db.staff).json()["institution_confirmed"] is True
    revoked = decide(db, {"action": "revoke", "expected_revision": 1})
    assert revoked.status_code == 200 and revoked.json()["revision"] == 2
    assert decide(db, identity=identity).json() == first.json()
    state = db.client.get(db.url, headers=db.staff).json()
    assert state["revision"] == 2 and state["institution_confirmed"] is False
    assert decide(db, payload(revision=2)).status_code == 200
    history = db.client.get(db.url + "/history?limit=2", headers=db.staff)
    assert history.status_code == 200 and history.json()["has_more"] is True
    assert [row["revision"] for row in history.json()["items"]] == [3, 2]
    assert "candidate@example.test" not in history.text


def test_private_addresses_never_enter_receipt_error_audit_or_outbox(setup, caplog):
    db = setup
    saved = decide(db)
    assert saved.status_code == 200
    bad = decide(db, payload(1, email="sensitive+test@example.test"))
    invalid = decide(db, payload(1, email="PRIVATE_SENTINEL\r\nBcc: leak@example.test"))
    output = saved.text + bad.text + invalid.text + db.client.get(db.url, headers=db.staff).text + caplog.text
    assert (
        "candidate@example.test" not in output
        and "PRIVATE_SENTINEL" not in output
        and "sensitive+test" not in output
    )
    with db.admin_engine.begin() as c:
        for value in c.scalars(
            text("SELECT after_state::text FROM audit_records WHERE action LIKE 'exam.email_recipient_%'")
        ):
            assert value == "{}"
        assert "candidate@example.test" not in str(c.scalars(text("SELECT payload FROM outbox_events")).all())


@pytest.mark.parametrize("change", ["address", "suspended", "role", "inactive_user"])
def test_current_confirmation_invalidates_on_live_identity_change(setup, change):
    db = setup
    assert decide(db).status_code == 200
    with db.admin_engine.begin() as c:
        context(c, db)
        if change == "address":
            c.execute(update(User).where(User.id == db.recipient).values(email="replacement@example.test"))
        elif change == "inactive_user":
            c.execute(update(User).where(User.id == db.recipient).values(is_active=False))
        else:
            c.execute(
                update(Membership)
                .where(Membership.tenant_id == db.ids["tenant_a"], Membership.user_id == db.recipient)
                .values(**({"status": "suspended"} if change == "suspended" else {"role": "author"}))
            )
    state = db.client.get(db.url, headers=db.staff)
    assert state.status_code == 200, state.text
    assert state.json()["institution_confirmed"] is False
    assert decide(db, {"action": "revoke", "expected_revision": 1}).status_code == 200


def test_confirmation_requires_current_matching_address_and_candidate(setup):
    db = setup
    assert decide(db, payload(email="another@example.test")).status_code == 409
    assert counts(db)[0] == 0
    with db.admin_engine.begin() as c:
        context(c, db)
        c.execute(
            update(Membership)
            .where(Membership.tenant_id == db.ids["tenant_a"], Membership.user_id == db.recipient)
            .values(status="suspended")
        )
    assert decide(db).status_code == 409
    assert counts(db)[0] == 0


@pytest.mark.parametrize(
    "body",
    [
        {"action": "confirm", "expected_revision": 0, "email": "candidate@example.test"},
        payload(confirmation_basis="email_verified"),
        payload(email="Candidate@example.test"),
        payload(expected_revision=True),
        payload(extra="private"),
        {"action": "revoke", "expected_revision": 0, "email": "candidate@example.test"},
    ],
)
def test_strict_attestation_and_revision_contract(setup, body):
    assert decide(setup, body).status_code == 422
    assert counts(setup)[0] == 0


def test_stale_and_empty_revoke_are_rejected(setup):
    db = setup
    assert decide(db, {"action": "revoke", "expected_revision": 0}).status_code == 409
    assert decide(db).status_code == 200
    stale = decide(db)
    assert stale.status_code == 409 and stale.json()["code"] == "email_recipient_stale"


@pytest.mark.parametrize("who", ["candidate", "foreign", "none"])
def test_role_tenant_and_auth_boundaries(setup, who):
    db = setup
    headers = db.candidate if who == "candidate" else db.login("admin_b") if who == "foreign" else {}
    response = db.client.put(db.url + "/decisions/" + str(uuid4()), headers=headers, json=payload())
    assert response.status_code in {401, 403, 404}
    assert db.client.get(db.url, headers=headers).status_code in {401, 403, 404}
    assert counts(db)[0] == 0


def test_admin_authorized_and_foreign_target_hidden(setup):
    db = setup
    assert decide(db, headers=db.login("admin_a")).status_code == 200
    unknown = db.url.rsplit("/", 1)[0] + "/" + str(db.ids["admin_b"])
    response = db.client.get(unknown, headers=db.staff)
    assert response.status_code == 404 and response.json()["code"] == "email_recipient_not_found"


def test_replay_rechecks_current_staff_authority(setup):
    db = setup
    identity = uuid4()
    assert decide(db, identity=identity).status_code == 200
    with db.admin_engine.begin() as c:
        context(c, db)
        c.execute(
            update(Membership)
            .where(Membership.tenant_id == db.ids["tenant_a"], Membership.user_id == db.ids["outsider"])
            .values(role="reviewer")
        )
    assert decide(db, identity=identity).status_code == 403


@pytest.mark.parametrize(
    "table", ["email_recipient_decisions", "audit_records", "outbox_events", "outbox_deliveries"]
)
def test_recipient_and_audit_outbox_rollback_together(setup, table):
    db = setup
    before = counts(db)

    def fail(connection, cursor, statement, parameters, context_, executemany):
        if statement.startswith("INSERT INTO " + table):
            raise SQLAlchemyError("synthetic failure")

    event.listen(db.client.app.state.database.engine, "before_cursor_execute", fail)
    try:
        response = decide(db)
        assert response.status_code == 503
    finally:
        event.remove(db.client.app.state.database.engine, "before_cursor_execute", fail)
    assert counts(db) == before


@pytest.mark.parametrize("principal", ["owner", "runtime"])
@pytest.mark.parametrize(
    "verb",
    [
        "UPDATE email_recipient_decisions SET email='changed@example.test'",
        "DELETE FROM email_recipient_decisions",
        "TRUNCATE email_recipient_decisions",
    ],
)
def test_owner_history_rewrite_rejected(setup, verb, principal):
    db = setup
    assert decide(db).status_code == 200
    with (
        pytest.raises(DBAPIError),
        (db.admin_engine if principal == "owner" else db.runtime_engine).begin() as c,
    ):
        context(c, db, actor="outsider")
        c.execute(text(verb))
    assert counts(db)[0] == 1


def test_direct_sql_actor_timestamp_sequence_and_address_guards(setup):
    db = setup
    values = dict(
        tenant_id=db.ids["tenant_a"],
        id=uuid4(),
        candidate_user_id=db.recipient,
        revision=1,
        action="confirm",
        email="candidate@example.test",
        created_by=db.ids["outsider"],
        created_at=datetime(2000, 1, 1, tzinfo=UTC),
    )
    for edits in [
        {"email": "forged@example.test"},
        {"revision": 2},
        {"created_by": db.ids["admin_b"]},
        {"action": "revoke"},
    ]:
        with pytest.raises(DBAPIError), db.admin_engine.begin() as c:
            context(c, db, actor="outsider")
            c.execute(insert(EmailRecipientDecision).values(**(values | edits)))
    with db.admin_engine.begin() as c:
        context(c, db, actor="outsider")
        c.execute(insert(EmailRecipientDecision).values(**values))
        when = c.scalar(select(EmailRecipientDecision.created_at))
        assert when.year != 2000


def test_parallel_same_key_retries_create_one_decision_and_event(setup):
    db = setup
    identity = uuid4()
    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(lambda _: decide(db, identity=identity), range(2)))
    assert [r.status_code for r in replies] == [200, 200]
    assert replies[0].json() == replies[1].json() and counts(db)[0] == 1
    with db.admin_engine.begin() as c:
        assert (
            c.scalar(text("SELECT count(*) FROM audit_records WHERE action='exam.email_recipient_confirmed'"))
            == 1
        )


@pytest.mark.parametrize("guard", ["email_recipient_guard", "email_recipient_truncate_guard"])
def test_missing_guard_fails_readiness(setup, guard):
    db = setup
    with db.admin_engine.begin() as c:
        c.execute(text(f"ALTER TABLE email_recipient_decisions DISABLE TRIGGER {guard}"))
    assert db.client.get("/api/v1/ready").status_code == 503


@pytest.mark.parametrize("privilege", ["SELECT", "INSERT"])
def test_missing_runtime_grant_fails_readiness(setup, privilege):
    db = setup
    with db.admin_engine.begin() as c:
        c.execute(
            text(f'REVOKE {privilege} ON email_recipient_decisions FROM "{db.runtime_engine.url.username}"')
        )
    assert db.client.get("/api/v1/ready").status_code == 503


def test_empty_migration_round_trip_matches_metadata(test_database):
    _, engine, config, migrate = test_database
    migrate()
    with engine.begin() as c:
        config.attributes["connection"] = c
        command.check(config)
        command.downgrade(config, "0020_publication_archives")
        command.upgrade(config, "head")
        command.check(config)
    config.attributes.pop("connection", None)


def test_populated_downgrade_refuses_history_loss(setup):
    db = setup
    assert decide(db).status_code == 200
    from alembic.config import Config

    config = Config("alembic.ini")
    with pytest.raises(DBAPIError), db.admin_engine.begin() as c:
        config.attributes["connection"] = c
        command.downgrade(config, "0020_publication_archives")
    assert counts(db)[0] == 1


def test_parallel_different_keys_cannot_both_advance_same_revision(setup):
    db = setup
    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(lambda _: decide(db), range(2)))
    assert sorted(r.status_code for r in replies) == [200, 409]
    assert counts(db)[0] == 1


def test_worker_cannot_read_recipient_history(outbox_database):
    from psycopg import connect

    from app.db.provisioning import grant_worker

    db = outbox_database
    with db.worker_database.sessions() as session:
        with pytest.raises(DBAPIError):
            session.execute(text("SELECT email FROM email_recipient_decisions"))
    role = db.worker_database.engine.url.username
    dsn = db.admin_engine.url.set(drivername="postgresql").render_as_string(hide_password=False)
    with connect(dsn) as c:
        c.execute('GRANT SELECT ON email_recipient_decisions TO "' + role + '"')
        with pytest.raises(ValueError, match="separate worker"):
            grant_worker(c, role)


def test_wrong_tenant_runtime_sql_cannot_read_confirmations(setup):
    db = setup
    assert decide(db).status_code == 200
    with db.runtime_engine.begin() as c:
        context(c, db, tenant="b", actor="admin_b")
        assert c.scalar(text("SELECT count(*) FROM email_recipient_decisions")) == 0


def test_changed_actor_cannot_take_over_another_staff_retry_key(setup):
    db = setup
    identity = uuid4()
    assert decide(db, identity=identity).status_code == 200
    assert decide(db, identity=identity, headers=db.login("admin_a")).status_code == 409


@pytest.mark.parametrize("change", ["session", "user", "institution"])
def test_retry_cannot_bypass_revoked_live_identity(setup, change):
    db = setup
    identity = uuid4()
    assert decide(db, identity=identity).status_code == 200
    with db.admin_engine.begin() as c:
        if change == "session":
            c.execute(
                text("UPDATE auth_sessions SET revoked_at=clock_timestamp() WHERE user_id=:id"),
                {"id": db.ids["outsider"]},
            )
        elif change == "user":
            c.execute(update(User).where(User.id == db.ids["outsider"]).values(is_active=False))
        else:
            c.execute(
                text("UPDATE institutions SET status='suspended' WHERE id=:id"), {"id": db.ids["tenant_a"]}
            )
    assert decide(db, identity=identity).status_code in {401, 403, 404}
    assert counts(db)[0] == 1
