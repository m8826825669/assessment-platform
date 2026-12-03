"""SCH-01/TEN-01/GOV-01 registration and sitting lifecycle real browser gate."""

import os
import shutil
import socket
import subprocess
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

import uvicorn
from sqlalchemy import text
from test_exam_sittings import registration, sitting_setup
from test_question_review import context

from app.db.models import Membership


def test_real_sitting_management_journeys(security_database):
    db = security_database
    db.client.app.state.settings = db.settings.model_copy(
        update={"login_account_limit": 100, "login_ip_limit": 200}
    )
    setup = sitting_setup.__wrapped__(db)
    _, staff, _, candidates, original, body = setup
    import_ids = [uuid4(), uuid4(), uuid4()]
    for day, title in enumerate(("Registration workshop", "Cancellation workshop", "Replacement workshop")):
        identity = uuid4()
        url = original.rsplit("/", 1)[0] + "/" + str(identity)
        opening = datetime.fromisoformat(body["opens_at"]) + timedelta(days=day)
        response = db.client.put(
            url,
            headers=staff,
            json={
                **body,
                "title": title,
                "opens_at": opening.isoformat(),
                "closes_at": (opening + timedelta(hours=2)).isoformat(),
            },
        )
        assert response.status_code == 200, response.text
        if day == 2:
            row = registration(candidates[0], extra=10)
            response = db.client.post(url + "/registrations", headers=staff, json={"registrations": [row]})
            assert response.status_code == 200, response.text
    with db.admin_engine.begin() as connection:
        context(connection, db, tenant="b")
        connection.execute(
            Membership.__table__.insert().values(
                id=uuid4(), tenant_id=db.ids["tenant_b"], user_id=db.ids["candidate"], role="coordinator"
            )
        )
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
        ASSESSMENT_BROWSER_CANDIDATE_ID=str(candidates[0]),
        ASSESSMENT_BROWSER_SECOND_CANDIDATE_ID=str(candidates[1]),
        ASSESSMENT_BROWSER_CANDIDATE_EMAIL=candidates[0].hex + "@example.test",
        ASSESSMENT_BROWSER_IMPORT_ONE=str(import_ids[0]),
        ASSESSMENT_BROWSER_IMPORT_TWO=str(import_ids[1]),
        ASSESSMENT_BROWSER_REPLACEMENT_REG=str(import_ids[2]),
        ASSESSMENT_SITTING_BROWSER_GATE="1",
        ASSESSMENT_BROWSER_EXECUTABLE=os.environ.get("ASSESSMENT_BROWSER_EXECUTABLE", ""),
        NEXT_TELEMETRY_DISABLED="1",
    )
    try:
        deadline = time.monotonic() + 20
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.1)
        assert server.started, "Isolated sitting-management browser API did not start"
        result = subprocess.run(
            [npm, "run", "test:browser", "--", "sittings.spec.ts"],
            cwd=root / "frontend",
            env=environment,
            check=False,
        )
        assert result.returncode == 0, "Sitting-management browser gate failed; inspect Playwright output"
        with db.admin_engine.begin() as connection:
            context(connection, db)
            for table, count in [
                ("exam_sittings", 4),
                ("sitting_registrations", 4),
                ("registration_changes", 3),
                ("sitting_cancellations", 2),
                ("sitting_reschedules", 1),
            ]:
                assert connection.scalar(text("SELECT count(*) FROM " + table)) == count
            for action, count in [
                ("exam.candidate_registered", 4),
                ("exam.registration_accommodation_changed", 2),
                ("exam.registration_withdrawn", 1),
                ("exam.sitting_cancelled", 2),
                ("exam.sitting_rescheduled", 1),
            ]:
                assert (
                    connection.scalar(
                        text("SELECT count(*) FROM audit_records WHERE action=:action"), {"action": action}
                    )
                    == count
                )
    finally:
        server.should_exit = True
        thread.join(timeout=15)
        listener.close()
