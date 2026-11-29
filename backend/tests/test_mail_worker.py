"""Portable CLI guards; transport/state correctness uses real PostgreSQL/TLS tests."""

from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from app import mail_worker


@pytest.mark.parametrize("enabled,flag", [(None, False), ("1", False), (None, True), ("0", True)])
def test_no_database_or_network_without_explicit_send_enablement(monkeypatch, capsys, enabled, flag):
    monkeypatch.setattr(
        mail_worker,
        "Settings",
        lambda: SimpleNamespace(
            mail_worker_database_url=SecretStr("postgresql+psycopg://private@localhost/test")
        ),
    )
    monkeypatch.setattr(mail_worker, "dotenv_values", lambda path: {})
    monkeypatch.delenv("ASSESSMENT_INVITATION_DELIVERY_ENABLED", raising=False)
    if enabled is not None:
        monkeypatch.setenv("ASSESSMENT_INVITATION_DELIVERY_ENABLED", enabled)

    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected database or SMTP access")

    monkeypatch.setattr(mail_worker, "create_engine", forbidden)
    monkeypatch.setattr(mail_worker, "SMTPTransport", forbidden)
    monkeypatch.setattr("sys.argv", ["mail_worker", "--once"] + (["--send"] if flag else []))
    with pytest.raises(SystemExit) as result:
        mail_worker.main()
    assert result.value.code == 1
    assert "private@localhost" not in capsys.readouterr().err


@pytest.mark.parametrize("mode", ["--status", "--recover"])
def test_status_and_recovery_need_no_smtp_credentials(monkeypatch, capsys, mode):
    monkeypatch.setattr(
        mail_worker,
        "Settings",
        lambda: SimpleNamespace(
            mail_worker_database_url=SecretStr("postgresql+psycopg://private@localhost/test")
        ),
    )
    calls = []

    class Engine:
        def dispose(self):
            calls.append("dispose")

    class Worker:
        def __init__(self, engine, transport):
            assert transport is None

        def status(self):
            return {"uncertain": 1}

        def recover(self):
            calls.append("recover")
            return 1

    monkeypatch.setattr(mail_worker, "create_engine", lambda *a, **k: Engine())
    monkeypatch.setattr(mail_worker, "DeliveryWorker", Worker)
    monkeypatch.setattr("sys.argv", ["mail_worker", mode])
    mail_worker.main()
    assert calls == (["recover", "dispose"] if mode == "--recover" else ["dispose"])
    assert '"uncertain": 1' in capsys.readouterr().out
