"""PUB-01/SCH-01 archive decisions, preserved delivery and serialized scheduling."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Event
from uuid import UUID, uuid4

import pytest
import test_exam_sittings as sittings
from sqlalchemy import event, text, update
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from test_question_review import context, path

from alembic import command
from app.db.models import Membership

pytestmark = pytest.mark.integration


@pytest.fixture
def setup(security_database):
    return sittings.sitting_setup.__wrapped__(security_database)


def archive_url(setup):
    db, _, _, _, _, body = setup
    return path(db, "exam-blueprints", f"/publications/{body['publication_id']}/archive")


def archive(setup, reason="no_longer_needed"):
    return setup[0].client.put(archive_url(setup), headers=setup[1], json={"reason_code": reason})


def test_archive_retry_conflict_preserves_snapshot_and_provenance(setup):
    db, coordinator, _, _, _, body = setup
    publication_url = archive_url(setup).removesuffix("/archive")
    before = db.client.get(publication_url, headers=coordinator).json()
    with db.admin_engine.begin() as connection:
        provenance = connection.scalar(text("SELECT items FROM publication_provenance"))
    assert (
        db.client.get(archive_url(setup), headers=coordinator).json()["code"]
        == "publication_archive_not_found"
    )
    first = archive(setup)
    assert first.status_code == 200, first.text
    assert first.json()["publication_id"] == body["publication_id"]
    assert archive(setup).json() == first.json()
    assert archive(setup, "superseded").status_code == 409
    assert db.client.get(archive_url(setup), headers=coordinator).json() == first.json()
    assert db.client.get(publication_url, headers=coordinator).json() == before
    publish_url = path(db, "exam-blueprints", f"/drafts/{body['publication_id']}/publish")
    assert db.client.post(publish_url, headers=coordinator).json() == before
    with db.admin_engine.begin() as connection:
        assert connection.scalar(text("SELECT count(*) FROM publication_archives")) == 1
        assert (
            connection.scalar(
                text("SELECT count(*) FROM audit_records WHERE action='exam.publication_archived'")
            )
            == 1
        )
        assert connection.scalar(text("SELECT items FROM publication_provenance")) == provenance


def test_archive_blocks_new_sitting_but_keeps_original_and_registration(setup):
    db, coordinator, _, candidates, url, body = setup
    first = sittings.schedule(setup).json()
    registration = sittings.registration(candidates[0], extra=10)
    saved = db.client.post(
        url + "/registrations", headers=coordinator, json={"registrations": [registration]}
    )
    assert saved.status_code == 200
    assert archive(setup).status_code == 200
    assert db.client.put(url, headers=coordinator, json=body).json() == first
    assert db.client.get(url, headers=coordinator).json() == first
    assert (
        db.client.post(
            url + "/registrations", headers=coordinator, json={"registrations": [registration]}
        ).json()
        == saved.json()
    )
    # Existing sittings remain open for ordinary pre-opening registrations.
    assert (
        db.client.post(
            url + "/registrations",
            headers=coordinator,
            json={"registrations": [sittings.registration(candidates[1])]},
        ).status_code
        == 200
    )
    response = db.client.put(path(db, "exam-sittings", f"/{uuid4()}"), headers=coordinator, json=body)
    assert response.status_code == 409 and response.json()["code"] == "publication_archived"
    login = db.client.post(
        "/api/v1/auth/login", json={"email": candidates[0].hex + "@example.test", "password": db.password}
    )
    headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    eligibility = db.client.get(url + "/eligibility", headers=headers)
    assert eligibility.status_code == 200 and eligibility.json()["allowed_minutes"] == 40
    assert "archive" not in eligibility.text


def test_archive_blocks_new_replacement_but_keeps_committed_replacement_replay(setup):
    db, coordinator, _, _, url, body = setup
    sittings.schedule(setup)
    replacement = {
        "replacement_id": str(uuid4()),
        "opens_at": body["opens_at"],
        "closes_at": body["closes_at"],
        "reason_code": "administrative",
    }
    first = db.client.post(url + "/reschedule", headers=coordinator, json=replacement)
    assert first.status_code == 200, first.text
    assert archive(setup).status_code == 200
    assert db.client.post(url + "/reschedule", headers=coordinator, json=replacement).json() == first.json()
    fresh_url = path(db, "exam-sittings", f"/{replacement['replacement_id']}/reschedule")
    response = db.client.post(
        fresh_url, headers=coordinator, json={**replacement, "replacement_id": str(uuid4())}
    )
    assert response.status_code == 409 and response.json()["code"] == "publication_archived"
    with db.admin_engine.begin() as connection:
        assert connection.scalar(text("SELECT count(*) FROM exam_sittings")) == 2
        assert connection.scalar(text("SELECT count(*) FROM sitting_cancellations")) == 1


@pytest.mark.parametrize("reason", ["superseded", "content_review", "no_longer_needed"])
def test_fixed_archive_reasons(setup, reason):
    assert archive(setup, reason).status_code == 200


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"reason_code": "arbitrary"},
        {"reason_code": None},
        {"reason_code": "superseded", "created_by": str(uuid4())},
    ],
)
def test_invalid_archive_payload_has_no_side_effect(setup, body):
    response = setup[0].client.put(archive_url(setup), headers=setup[1], json=body)
    assert response.status_code == 422
    with setup[0].admin_engine.begin() as connection:
        assert connection.scalar(text("SELECT count(*) FROM publication_archives")) == 0


@pytest.mark.parametrize("table", ["publication_archives", "audit_records", "outbox_deliveries"])
def test_archive_rollback_includes_audit_and_outbox(setup, table):
    db = setup[0]

    def fail(connection, cursor, statement, parameters, ctx, executemany):
        if statement.startswith("INSERT INTO " + table):
            raise SQLAlchemyError("Injected archive failure")

    engine = db.client.app.state.database.engine
    event.listen(engine, "before_cursor_execute", fail)
    try:
        assert archive(setup).status_code == 503
    finally:
        event.remove(engine, "before_cursor_execute", fail)
    with db.admin_engine.begin() as connection:
        assert connection.scalar(text("SELECT count(*) FROM publication_archives")) == 0
        assert (
            connection.scalar(
                text("SELECT count(*) FROM audit_records WHERE action='exam.publication_archived'")
            )
            == 0
        )
    assert sittings.schedule(setup).status_code == 200
    assert archive(setup).status_code == 200


@pytest.mark.parametrize("principal", ["owner", "runtime"])
@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE publication_archives SET reason_code=reason_code",
        "DELETE FROM publication_archives",
        "TRUNCATE publication_archives CASCADE",
    ],
)
def test_archive_history_is_immutable(setup, principal, statement):
    assert archive(setup).status_code == 200
    db = setup[0]
    with pytest.raises(DBAPIError):
        with (db.admin_engine if principal == "owner" else db.runtime_engine).begin() as connection:
            context(connection, db, "candidate")
            connection.execute(text(statement))


@pytest.mark.parametrize(
    "table,trigger",
    [
        ("publication_archives", "publication_archive_guard"),
        ("publication_archives", "archive_truncate_guard"),
        ("exam_sittings", "sitting_publication_archive_guard"),
    ],
)
def test_disabled_archive_guards_fail_closed(security_database, table, trigger):
    db = security_database
    with db.admin_engine.begin() as connection:
        connection.execute(text(f"ALTER TABLE {table} DISABLE TRIGGER {trigger}"))
    assert db.client.get("/api/v1/ready").json()["dependencies"]["runtime_role"] == "unsafe"


def test_wrong_role_tenant_and_revoked_actor_denied(setup):
    db, coordinator, reviewer, _, _, _ = setup
    assert (
        db.client.put(archive_url(setup), headers=reviewer, json={"reason_code": "superseded"}).status_code
        == 403
    )
    wrong = archive_url(setup).replace(str(db.ids["tenant_a"]), str(db.ids["tenant_b"]))
    assert db.client.put(wrong, headers=coordinator, json={"reason_code": "superseded"}).status_code == 404
    assert archive(setup).status_code == 200
    with db.admin_engine.begin() as connection:
        context(connection, db)
        connection.execute(
            update(Membership).where(Membership.id == db.ids["membership_candidate"]).values(role="candidate")
        )
    assert archive(setup).status_code == 403
    assert db.client.get(archive_url(setup), headers=coordinator).status_code == 403
    with db.runtime_engine.begin() as connection:
        context(connection, db, "candidate")
        assert connection.scalar(text("SELECT count(*) FROM publication_archives")) == 0


def test_runtime_and_owner_sql_cannot_schedule_archived_publication(setup):
    db, _, _, _, url, _ = setup
    sittings.schedule(setup)
    assert archive(setup).status_code == 200
    for engine in (db.runtime_engine, db.admin_engine):
        with pytest.raises(DBAPIError) as failure:
            with engine.begin() as connection:
                context(connection, db, "candidate")
                connection.execute(
                    text(
                        "INSERT INTO exam_sittings SELECT tenant_id,:new,publication_id,title,opens_at,closes_at,display_timezone,duration_minutes,policy,created_by,created_at FROM exam_sittings WHERE id=:old"
                    ),
                    {"new": uuid4(), "old": UUID(url.rsplit("/", 1)[-1])},
                )
        assert failure.value.orig.sqlstate == "23514"


@pytest.mark.parametrize("first", ["archive", "schedule"])
def test_archive_and_scheduling_serialize(setup, first):
    db, coordinator, _, _, url, body = setup
    holding = Event()
    release = Event()
    table = "publication_archives" if first == "archive" else "exam_sittings"

    def pause(connection, cursor, statement, parameters, ctx, executemany):
        if statement.startswith("INSERT INTO " + table):
            holding.set()
            assert release.wait(10)

    engine = db.client.app.state.database.engine
    event.listen(engine, "before_cursor_execute", pause)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            one = (
                pool.submit(archive, setup)
                if first == "archive"
                else pool.submit(db.client.put, url, headers=coordinator, json=body)
            )
            assert holding.wait(10)
            two = (
                pool.submit(db.client.put, url, headers=coordinator, json=body)
                if first == "archive"
                else pool.submit(archive, setup)
            )
            release.set()
            a, b = one.result(timeout=20), two.result(timeout=20)
    finally:
        release.set()
        event.remove(engine, "before_cursor_execute", pause)
    assert a.status_code == 200
    assert b.status_code == (409 if first == "archive" else 200), b.text


def test_concurrent_archive_retries_create_one_decision(setup):
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: archive(setup), range(2)))
    assert [r.status_code for r in responses] == [200, 200]
    assert responses[0].json() == responses[1].json()
    with setup[0].admin_engine.begin() as connection:
        assert connection.scalar(text("SELECT count(*) FROM publication_archives")) == 1


def test_database_assigns_archive_time_and_checks_actor(setup):
    db = setup[0]
    with db.admin_engine.begin() as connection:
        context(connection, db, "candidate")
        row = connection.execute(
            text(
                "INSERT INTO publication_archives(tenant_id,publication_id,reason_code,created_by,created_at) VALUES(:tenant,:publication,'superseded',:actor,'2000-01-01') RETURNING created_at"
            ),
            {
                "tenant": db.ids["tenant_a"],
                "publication": UUID(setup[5]["publication_id"]),
                "actor": db.ids["candidate"],
            },
        ).scalar_one()
        assert (datetime.now(UTC) - row).total_seconds() < 30


def test_archive_downgrade_refuses_history(setup, test_database):
    assert archive(setup).status_code == 200
    _, engine, config, _ = test_database
    with pytest.raises(DBAPIError, match="Cannot discard publication archive history"):
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.downgrade(config, "0019_publication_provenance")
    config.attributes.pop("connection", None)


def test_archive_empty_roundtrip_and_metadata(test_database):
    _, engine, config, migrate = test_database
    migrate()
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.check(config)
        command.downgrade(config, "0019_publication_provenance")
    config.attributes.pop("connection", None)
    migrate()


def test_worker_cannot_read_or_mutate_archive(outbox_database):
    db = outbox_database
    assert db.worker_database.readiness()["runtime_role"] == "ok"
    with db.admin_engine.begin() as connection:
        assert not connection.scalar(
            text(
                "SELECT has_any_column_privilege(:role,'publication_archives','SELECT,INSERT,UPDATE') OR has_table_privilege(:role,'publication_archives','DELETE,TRUNCATE')"
            ),
            {"role": db.worker_database.engine.url.username},
        )


def test_archive_is_exact_publication_not_whole_exam(setup):
    db, coordinator, _, _, _, body = setup
    old = body["publication_id"]
    root = path(db, "exam-blueprints", f"/drafts/{old}")
    draft = db.client.get(root, headers=coordinator).json()
    new_id = str(uuid4())
    changed = db.client.post(
        root + "/revisions",
        headers=coordinator,
        json={"id": new_id, "expected_revision": 1, "sections": draft["sections"]},
    )
    assert changed.status_code == 200, changed.text
    assert archive(setup).status_code == 200
    publication = db.client.post(
        path(db, "exam-blueprints", f"/drafts/{new_id}/publish"), headers=coordinator
    )
    assert publication.status_code == 200, publication.text
    assert (
        db.client.put(
            path(db, "exam-sittings", f"/{uuid4()}"),
            headers=coordinator,
            json={**body, "publication_id": new_id},
        ).status_code
        == 200
    )


@pytest.mark.parametrize("permission", ["SELECT", "INSERT"])
def test_missing_archive_grant_fails_readiness(security_database, permission):
    from psycopg import sql
    from sqlalchemy.engine import make_url

    db = security_database
    with db.admin_engine.begin() as connection:
        connection.exec_driver_sql(
            sql.SQL("REVOKE {} ON publication_archives FROM {}")
            .format(sql.SQL(permission), sql.Identifier(make_url(db.runtime_url).username))
            .as_string()
        )
    assert db.client.get("/api/v1/ready").json()["dependencies"]["runtime_role"] == "missing_grants"


@pytest.mark.parametrize("actor", ["outsider", "admin_b"])
def test_owner_sql_cannot_forge_current_archive_actor(setup, actor):
    db = setup[0]
    with pytest.raises(DBAPIError) as failure:
        with db.admin_engine.begin() as connection:
            context(connection, db, actor)
            connection.execute(
                text(
                    "INSERT INTO publication_archives(tenant_id,publication_id,reason_code,created_by) VALUES(:tenant,:publication,'superseded',:actor)"
                ),
                {
                    "tenant": db.ids["tenant_a"],
                    "publication": UUID(setup[5]["publication_id"]),
                    "actor": db.ids[actor],
                },
            )
    assert failure.value.orig.sqlstate == "42501"


@pytest.mark.parametrize("method", ["get", "put"])
def test_archive_requires_authenticated_session(setup, method):
    db = setup[0]
    result = getattr(db.client, method)(
        archive_url(setup), **({"json": {"reason_code": "superseded"}} if method == "put" else {})
    )
    assert result.status_code == 401


def test_unknown_publication_is_not_an_active_archive_state(setup):
    db = setup[0]
    url = path(db, "exam-blueprints", f"/publications/{uuid4()}/archive")
    response = db.client.get(url, headers=setup[1])
    assert response.status_code == 404 and response.json()["code"] != "publication_archive_not_found"
