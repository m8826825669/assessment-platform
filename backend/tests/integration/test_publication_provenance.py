"""PUB-01/TEN-01/GOV-01 exact provenance and publication history guards."""

from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

import pytest
import test_publication_access
from sqlalchemy import event, text
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from test_question_review import approve, context, create, decide, path, submit

from alembic import command

pytestmark = pytest.mark.integration


@pytest.fixture
def approved_exam(security_database):
    return test_publication_access.approved_exam.__wrapped__(security_database)


def publish(setup):
    db, question, coordinator, url, get_url = setup
    response = db.client.post(url, headers=coordinator)
    assert response.status_code == 200, response.text
    return db, question, coordinator, response.json(), get_url


def stored(db, identity):
    with db.admin_engine.begin() as connection:
        return connection.scalar(
            text("SELECT items FROM publication_provenance WHERE publication_id=:id"), {"id": UUID(identity)}
        )


def test_provenance_order_hash_binding_and_public_payload(approved_exam):
    db, question, coordinator, url, _ = approved_exam
    author, reviewer = db.login("admin_a"), db.login("outsider")
    second = approve(db, reviewer, submit(db, author, create(db, author)))
    revised = db.client.post(
        url.removesuffix("/publish") + "/revisions",
        headers=coordinator,
        json={
            "id": str(uuid4()),
            "expected_revision": 1,
            "sections": [
                {"version_ids": [second["version_id"]], "minimum": 1, "maximum": 1},
                {"version_ids": [question["version_id"]], "minimum": 1, "maximum": 1},
            ],
        },
    )
    assert revised.status_code == 200, revised.text
    response = db.client.post(
        path(db, "exam-blueprints", f"/drafts/{revised.json()['id']}/publish"), headers=coordinator
    )
    assert response.status_code == 200, response.text
    provenance = stored(db, response.json()["id"])
    assert [x["version_id"] for x in provenance] == [second["version_id"], question["version_id"]]
    for entry in provenance:
        with db.admin_engine.begin() as connection:
            assert entry["content_hash"] == connection.scalar(
                text("SELECT content_hash FROM question_versions WHERE id=:id"),
                {"id": UUID(entry["version_id"])},
            )
    assert "content_hash" not in response.text
    assert "approval_event_id" not in response.text
    assert "grading" not in response.json()


@pytest.mark.parametrize("table", ["exam_publications", "publication_provenance"])
@pytest.mark.parametrize("operation", ["UPDATE", "DELETE", "TRUNCATE"])
@pytest.mark.parametrize("principal", ["owner", "runtime"])
def test_publication_history_mutation_denied(approved_exam, table, operation, principal):
    db, _, _, result, _ = publish(approved_exam)
    identity = UUID(result["id"])
    column = "snapshot" if table == "exam_publications" else "items"
    key = "id" if table == "exam_publications" else "publication_id"
    statement = (
        f"UPDATE {table} SET {column}={column} WHERE {key}=:id"
        if operation == "UPDATE"
        else f"DELETE FROM {table} WHERE {key}=:id"
        if operation == "DELETE"
        else f"TRUNCATE {table} CASCADE"
    )
    with pytest.raises(DBAPIError):
        with (db.admin_engine if principal == "owner" else db.runtime_engine).begin() as connection:
            context(connection, db, "candidate")
            connection.execute(text(statement), {"id": identity})
    assert stored(db, result["id"])


@pytest.mark.parametrize(
    "table,trigger",
    [
        ("exam_publications", "publication_immutable_guard"),
        ("exam_publications", "publication_truncate_guard"),
        ("exam_publications", "publication_provenance_required"),
        ("publication_provenance", "publication_provenance_guard"),
        ("publication_provenance", "provenance_truncate_guard"),
        ("question_selections", "selection_hash_guard"),
    ],
)
def test_readiness_and_business_fail_closed_on_disabled_guard(security_database, table, trigger):
    db = security_database
    with db.admin_engine.begin() as connection:
        connection.execute(text(f"ALTER TABLE {table} DISABLE TRIGGER {trigger}"))
    assert db.client.get("/api/v1/ready").json()["dependencies"]["runtime_role"] == "unsafe"
    response = db.client.post(
        "/api/v1/auth/login", json={"email": "admin_a@example.test", "password": db.password}
    )
    assert response.status_code == 503


@pytest.mark.parametrize("table", ["publication_provenance", "audit_records", "outbox_deliveries"])
def test_provenance_audit_outbox_commit_together(approved_exam, table):
    db, _, coordinator, url, get_url = approved_exam

    def fail(connection, cursor, statement, parameters, ctx, executemany):
        if statement.startswith("INSERT INTO " + table):
            raise SQLAlchemyError("Injected atomic publication failure")

    engine = db.client.app.state.database.engine
    event.listen(engine, "before_cursor_execute", fail)
    try:
        assert db.client.post(url, headers=coordinator).status_code == 503
    finally:
        event.remove(engine, "before_cursor_execute", fail)
    assert db.client.get(get_url, headers=coordinator).status_code == 404
    with db.admin_engine.begin() as connection:
        assert connection.scalar(text("SELECT count(*) FROM publication_provenance")) == 0
        assert (
            connection.scalar(text("SELECT count(*) FROM audit_records WHERE action='exam.published'")) == 0
        )
    assert db.client.post(url, headers=coordinator).status_code == 200


def test_concurrent_publication_retries_one_provenance(approved_exam):
    db, _, coordinator, url, _ = approved_exam
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: db.client.post(url, headers=coordinator), range(2)))
    assert [r.status_code for r in results] == [200, 200]
    assert results[0].json() == results[1].json()
    with db.admin_engine.begin() as connection:
        assert connection.scalar(text("SELECT count(*) FROM publication_provenance")) == 1
        assert (
            connection.scalar(text("SELECT count(*) FROM audit_records WHERE action='exam.published'")) == 1
        )


def test_provenance_survives_retirement_without_private_reads(approved_exam):
    db, question, coordinator, result, get_url = publish(approved_exam)
    before = stored(db, result["id"])
    assert decide(db, db.login("outsider"), question, "retire", "Retained source").status_code == 200
    assert db.client.post(approved_exam[3], headers=coordinator).json() == result
    assert db.client.get(get_url, headers=coordinator).json() == result
    assert stored(db, result["id"]) == before
    with db.runtime_engine.begin() as connection:
        context(connection, db, "candidate")
        assert connection.scalar(text("SELECT count(*) FROM question_versions")) == 0
    for actor in ("candidate", "outsider", "admin_b"):
        for statement in (
            "SELECT items FROM publication_provenance",
            "SELECT content_hash FROM question_selections",
        ):
            with pytest.raises(DBAPIError):
                with db.runtime_engine.begin() as connection:
                    context(connection, db, actor)
                    connection.execute(text(statement))


@pytest.mark.parametrize("forged", [False, True])
def test_new_publication_cannot_omit_or_forge_provenance(approved_exam, forged):
    db, _, coordinator, result, _ = publish(approved_exam)
    new_id = uuid4()
    with pytest.raises(DBAPIError) as failure:
        with db.admin_engine.begin() as connection:
            context(connection, db, "candidate")
            connection.execute(
                text(
                    "INSERT INTO exam_blueprint_drafts(tenant_id,id,exam_id,revision,blueprint) SELECT tenant_id,:new,:new,1,blueprint FROM exam_blueprint_drafts WHERE id=:old"
                ),
                {"new": new_id, "old": UUID(result["id"])},
            )
            connection.execute(
                text(
                    "INSERT INTO exam_publications(tenant_id,id,snapshot,provenance_required) SELECT tenant_id,:new,snapshot,false FROM exam_publications WHERE id=:old"
                ),
                {"new": new_id, "old": UUID(result["id"])},
            )
            if forged:
                connection.execute(
                    text(
                        "INSERT INTO publication_provenance(tenant_id,publication_id,items) SELECT tenant_id,:new,jsonb_set(items,'{0,content_hash}',to_jsonb(repeat('0',64))) FROM publication_provenance WHERE publication_id=:old"
                    ),
                    {"new": new_id, "old": UUID(result["id"])},
                )
    assert failure.value.orig.sqlstate == "23514"


def test_legacy_selection_and_publication_preserved(approved_exam, test_database):
    db, question, _, url, _ = approved_exam
    _, engine, config, migrate = test_database
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, "0018_invitation_acceptances")
    config.attributes.pop("connection", None)
    identity = UUID(url.split("/drafts/")[1].split("/")[0])
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO exam_publications(tenant_id,id,snapshot) VALUES(:tenant,:id,jsonb_build_object('schema_version',1,'legacy',true))"
            ),
            {"tenant": db.ids["tenant_a"], "id": identity},
        )
    migrate()
    with engine.begin() as connection:
        row = connection.execute(
            text("SELECT snapshot,provenance_required FROM exam_publications WHERE id=:id"), {"id": identity}
        ).one()
        assert tuple(row) == ({"schema_version": 1, "legacy": True}, False)
        assert connection.scalar(text("SELECT count(*) FROM publication_provenance")) == 0
        assert (
            connection.scalar(
                text("SELECT content_hash FROM question_selections WHERE version_id=:id"),
                {"id": UUID(question["version_id"])},
            )
            == question["content_hash"]
        )


def test_downgrade_refuses_populated_provenance(approved_exam, test_database):
    publish(approved_exam)
    _, engine, config, _ = test_database
    with pytest.raises(DBAPIError):
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.downgrade(config, "0018_invitation_acceptances")
    config.attributes.pop("connection", None)


def test_empty_migration_roundtrip_and_metadata(test_database):
    _, engine, config, migrate = test_database
    migrate()
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.check(config)
        command.downgrade(config, "0018_invitation_acceptances")
    config.attributes.pop("connection", None)
    migrate()


def test_missing_provenance_grant_fails_readiness(security_database):
    from psycopg import sql
    from sqlalchemy.engine import make_url

    db = security_database
    role = make_url(db.runtime_url).username
    with db.admin_engine.begin() as connection:
        connection.exec_driver_sql(
            sql.SQL("REVOKE INSERT ON publication_provenance FROM {}")
            .format(sql.Identifier(role))
            .as_string()
        )
    assert db.client.get("/api/v1/ready").json()["dependencies"]["runtime_role"] == "missing_grants"


@pytest.mark.parametrize("operation", ["SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE"])
def test_worker_provenance_privileges_remain_separate(outbox_database, operation):
    db = outbox_database
    assert db.worker_database.readiness()["runtime_role"] == "ok"
    with db.admin_engine.begin() as connection:
        role = db.worker_database.engine.url.username
        assert not connection.scalar(
            text("SELECT has_table_privilege(:role,'publication_provenance',:operation)"),
            {"role": role, "operation": operation},
        )


def test_unregistered_candidate_provenance_hidden(approved_exam):
    db, _, coordinator, result, _ = publish(approved_exam)
    with pytest.raises(DBAPIError):
        with db.runtime_engine.begin() as connection:
            context(connection, db, "admin_b")
            connection.execute(text("SELECT items FROM publication_provenance"))


@pytest.mark.parametrize("table", ["question_selections", "publication_provenance"])
def test_readiness_rejects_private_hash_read_grant(security_database, table):
    from psycopg import sql
    from sqlalchemy.engine import make_url

    db = security_database
    role = make_url(db.runtime_url).username
    with db.admin_engine.begin() as connection:
        connection.exec_driver_sql(
            sql.SQL("GRANT SELECT ON {} TO {}")
            .format(sql.Identifier(table), sql.Identifier(role))
            .as_string()
        )
    assert db.client.get("/api/v1/ready").json()["dependencies"]["runtime_role"] == "missing_grants"


@pytest.mark.parametrize("function", ["publication_provenance_guard", "publication_provenance_required"])
def test_privileged_trigger_functions_are_not_runtime_entry_points(security_database, function):
    db = security_database
    with db.admin_engine.begin() as connection:
        definition = connection.execute(
            text("SELECT prosecdef,proconfig FROM pg_proc WHERE oid=to_regprocedure(:name)"),
            {"name": "public." + function + "()"},
        ).one()
        assert definition.prosecdef
        assert "search_path=pg_catalog, public" in definition.proconfig
    with pytest.raises(DBAPIError) as failure:
        with db.runtime_engine.begin() as connection:
            context(connection, db, "admin_a")
            connection.execute(text(f"SELECT public.{function}()"))
    assert failure.value.orig.sqlstate == "42501"


def test_privileged_triggers_work_with_non_bypass_migration_owner(test_database):
    """FORCE RLS must work when definer ownership does not imply superuser/BYPASSRLS."""
    from contextlib import contextmanager

    import conftest as integration_fixtures
    from psycopg import sql

    _, engine, config, _ = test_database
    role = "assessment_test_migration_" + uuid4().hex[:16]
    with engine.begin() as connection:
        original_owner = connection.scalar(text("SELECT current_user"))
        connection.exec_driver_sql(
            sql.SQL("CREATE ROLE {} NOLOGIN NOSUPERUSER NOBYPASSRLS").format(sql.Identifier(role)).as_string()
        )
        connection.exec_driver_sql(
            sql.SQL("GRANT USAGE, CREATE ON SCHEMA public TO {}").format(sql.Identifier(role)).as_string()
        )
        connection.exec_driver_sql(
            sql.SQL("GRANT {} TO {}").format(sql.Identifier(role), sql.Identifier(original_owner)).as_string()
        )
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(role)).as_string())
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
        config.attributes.pop("connection", None)
        with contextmanager(integration_fixtures.security_database.__wrapped__)(test_database) as db:
            setup = test_publication_access.approved_exam.__wrapped__(db)
            published = publish(setup)
            assert stored(db, published[3]["id"])
            with pytest.raises(DBAPIError, match="Cannot discard publication provenance history"):
                with engine.begin() as connection:
                    connection.exec_driver_sql(
                        sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(role)).as_string()
                    )
                    config.attributes["connection"] = connection
                    command.downgrade(config, "0018_invitation_acceptances")
            config.attributes.pop("connection", None)
            assert stored(db, published[3]["id"])
    finally:
        config.attributes.pop("connection", None)
        with engine.begin() as connection:
            connection.exec_driver_sql(
                sql.SQL("REASSIGN OWNED BY {} TO {}")
                .format(sql.Identifier(role), sql.Identifier(original_owner))
                .as_string()
            )
            connection.exec_driver_sql(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)).as_string())
            connection.exec_driver_sql(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)).as_string())
