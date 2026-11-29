"""SCH-01 real loopback TLS SMTP, never external mail destinations."""

import base64
import socket
import ssl
import threading
from contextlib import contextmanager
from datetime import UTC, datetime
from email import policy
from email.parser import BytesParser
from pathlib import Path
from uuid import UUID

import pytest
from pydantic import SecretStr

from app.notifications.smtp import MailConfigurationError, SMTPSettings, SMTPTransport, invitation_bytes

FIXTURES = Path(__file__).parent / "fixtures/smtp"
DISPATCH = UUID("67acda18-2b76-42fd-b905-5c18f36650b8")
WHEN = datetime(2026, 11, 29, 10, tzinfo=UTC)


def settings(port=12345, tls="starttls", **changes):
    values = dict(
        host="localhost",
        port=port,
        tls=tls,
        username=SecretStr("synthetic-operator"),
        password=SecretStr("synthetic-password-only"),
        sender="notices@example.test",
        application_origin="https://assessment.example.test",
        timeout_seconds=2,
    )
    return SMTPSettings(**(values | changes))


def trusted_context():
    return ssl.create_default_context(cafile=str(FIXTURES / "localhost-cert.pem"))


@contextmanager
def smtp_server(mode="success", tls="starttls"):
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    listener.settimeout(5)
    state = dict(port=listener.getsockname()[1], commands=[], messages=[], auth_tls=[], errors=[])
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(FIXTURES / "localhost-cert.pem", FIXTURES / "localhost-key.pem")

    def serve():
        connection = reader = None
        try:
            connection, _ = listener.accept()
            connection.settimeout(5)
            encrypted = tls == "implicit"
            if encrypted:
                connection = context.wrap_socket(connection, server_side=True)
            reader = connection.makefile("rb")

            def reply(line):
                connection.sendall(line + b"\r\n")

            reply(b"421 unavailable" if mode == "greet421" else b"220 localhost synthetic fixture")
            if mode == "greet421":
                return
            while line := reader.readline():
                verb = line.split(b" ", 1)[0].strip().upper()
                state["commands"].append(verb.decode())
                if verb == b"EHLO":
                    reply(
                        b"250-localhost\r\n250 AUTH PLAIN"
                        if encrypted
                        else b"250 localhost"
                        if mode == "no_starttls"
                        else b"250-localhost\r\n250 STARTTLS"
                    )
                elif verb == b"STARTTLS":
                    if mode == "starttls454":
                        reply(b"454 unavailable")
                        return
                    reply(b"220 begin TLS")
                    reader.close()
                    connection = context.wrap_socket(connection, server_side=True)
                    reader = connection.makefile("rb")
                    encrypted = True
                elif verb == b"AUTH":
                    state["auth_tls"].append(encrypted)
                    assert (
                        base64.b64decode(line.split()[2])
                        == b"\x00synthetic-operator\x00synthetic-password-only"
                    )
                    if mode == "timeout_auth":
                        threading.Event().wait(3)
                        return
                    reply(b"535 PRIVATE_SERVER_DETAIL" if mode == "auth535" else b"235 authenticated")
                elif verb == b"MAIL":
                    reply(b"250 sender accepted")
                elif verb == b"RCPT":
                    reply(
                        (mode[4:] if mode.startswith("rcpt") else "250").encode() + b" PRIVATE_SERVER_DETAIL"
                    )
                elif verb == b"DATA":
                    if mode == "drop_before_data":
                        return
                    if mode.startswith("data"):
                        reply(mode[4:].encode() + b" PRIVATE_SERVER_DETAIL")
                        return
                    reply(b"354 send body")
                    chunks = []
                    while (chunk := reader.readline()) not in {b".\r\n", b""}:
                        chunks.append(chunk[1:] if chunk.startswith(b"..") else chunk)
                    state["messages"].append(b"".join(chunks))
                    if mode == "drop_after_body":
                        return
                    if mode == "timeout_after_body":
                        threading.Event().wait(3)
                        return
                    reply(
                        (mode[5:] if mode.startswith("final") else "250").encode() + b" PRIVATE_SERVER_DETAIL"
                    )
                else:
                    reply(b"500 unsupported")
        except (ssl.SSLError, ConnectionResetError, BrokenPipeError):
            pass
        except Exception as error:
            state["errors"].append(type(error).__name__)
        finally:
            if reader:
                reader.close()
            if connection:
                connection.close()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        yield state
    finally:
        listener.close()
        thread.join(timeout=6)
        assert not thread.is_alive() and not state["errors"], state["errors"]


@pytest.mark.parametrize("tls", ["starttls", "implicit"])
def test_verified_tls_auth_single_recipient_and_frozen_message(tls, capsys, caplog):
    with smtp_server(tls=tls) as server:
        config = settings(server["port"], tls)
        expected = invitation_bytes(config, "candidate@example.test", DISPATCH, WHEN)
        assert expected == invitation_bytes(config, "candidate@example.test", DISPATCH, WHEN)
        result = SMTPTransport(config, context=trusted_context()).send_invitation(
            "candidate@example.test", DISPATCH, WHEN
        )
    assert result.status == "accepted" and result.smtp_code == 250
    assert server["auth_tls"] == [True]
    assert server["commands"].count("MAIL") == server["commands"].count("RCPT") == 1
    assert server["messages"] == [expected]
    parsed = BytesParser(policy=policy.default).parsebytes(expected)
    assert parsed["To"] == "candidate@example.test" and parsed["Cc"] is None and parsed["Bcc"] is None
    assert parsed["Message-ID"] == f"<{DISPATCH.hex}@example.test>"
    assert "https://assessment.example.test/" in parsed.get_content()
    assert "synthetic-password" not in expected.decode() and "PRIVATE_SERVER_DETAIL" not in str(result)
    assert not capsys.readouterr().out and not caplog.text


@pytest.mark.parametrize(
    "mode,expected,stage,count",
    [
        ("greet421", "retryable", "connect", 0),
        ("no_starttls", "rejected", "tls", 0),
        ("starttls454", "retryable", "tls", 0),
        ("auth535", "rejected", "auth", 0),
        ("rcpt450", "retryable", "envelope", 0),
        ("rcpt550", "rejected", "envelope", 0),
        ("data450", "retryable", "data", 0),
        ("data550", "rejected", "data", 0),
        ("drop_before_data", "retryable", "data", 0),
        ("final450", "retryable", "data", 1),
        ("final550", "rejected", "data", 1),
        ("drop_after_body", "uncertain", "data", 1),
        ("final399", "uncertain", "data", 1),
        ("timeout_auth", "retryable", "auth", 0),
        ("timeout_after_body", "uncertain", "data", 1),
    ],
)
def test_failure_classification_without_automatic_retry(mode, expected, stage, count):
    with smtp_server(mode) as server:
        result = SMTPTransport(settings(server["port"]), context=trusted_context()).send_invitation(
            "candidate@example.test", DISPATCH, WHEN
        )
    assert result.status == expected and result.stage == stage
    assert len(server["messages"]) == count and server["commands"].count("DATA") <= 1
    assert "PRIVATE_SERVER_DETAIL" not in repr(result)


@pytest.mark.parametrize("tls", ["starttls", "implicit"])
def test_untrusted_certificate_blocks_credentials(tls):
    with smtp_server(tls=tls) as server:
        result = SMTPTransport(settings(server["port"], tls)).send_invitation(
            "candidate@example.test", DISPATCH, WHEN
        )
    assert result.status == "rejected" and not server["auth_tls"] and not server["messages"]


def test_hostname_mismatch_blocks_credentials():
    with smtp_server() as server:
        result = SMTPTransport(
            settings(server["port"], host="127.0.0.1"), context=trusted_context()
        ).send_invitation("candidate@example.test", DISPATCH, WHEN)
    assert result.status == "rejected" and not server["auth_tls"]


def test_insecure_context_refused_before_network():
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    with pytest.raises(MailConfigurationError, match="Verified TLS"):
        SMTPTransport(settings(), context=context)


@pytest.mark.parametrize(
    "changes",
    [
        {"host": "host\r\nPRIVATE_CONFIG"},
        {"port": 0},
        {"port": True},
        {"tls": "plain"},
        {"username": SecretStr("")},
        {"password": SecretStr("bad\nPRIVATE_CONFIG")},
        {"sender": "first@example.test,second@example.test"},
        {"sender": "x@example.test\r\nBcc: victim@example.test"},
        {"application_origin": "http://assessment.example.test"},
        {"application_origin": "https://secret@assessment.example.test"},
        {"application_origin": "https://assessment.example.test/path"},
        {"application_origin": "https://assessment.example.test/?token=PRIVATE_CONFIG"},
        {"application_origin": "https://assessment.example.test/#PRIVATE_CONFIG"},
        {"timeout_seconds": 0},
    ],
)
def test_configuration_rejected_with_safe_error(changes):
    with pytest.raises(MailConfigurationError) as error:
        settings(**changes)
    assert str(error.value) == "Invalid protected SMTP configuration"


@pytest.mark.parametrize(
    "recipient",
    [
        "one@example.test,two@example.test",
        "one@example.test\r\nBcc: two@example.test",
        "Display <one@example.test>",
        "ü@example.test",
        "a..b@example.test",
        "a@localhost",
    ],
)
def test_bad_recipient_rejected_before_network(recipient):
    with pytest.raises(MailConfigurationError, match="Invalid protected invitation intent"):
        SMTPTransport(settings()).send_invitation(recipient, DISPATCH, WHEN)


def test_no_defaults_no_secret_repr_and_aware_intent_required():
    with pytest.raises(MailConfigurationError):
        SMTPSettings.from_mapping({})
    assert repr(settings()) == "SMTPSettings(<protected>)"
    with pytest.raises(MailConfigurationError):
        invitation_bytes(settings(), "candidate@example.test", DISPATCH, WHEN.replace(tzinfo=None))
    with pytest.raises(MailConfigurationError):
        invitation_bytes(settings(), "candidate@example.test", UUID(int=0), WHEN)


def test_closed_loopback_port_is_retryable_before_body():
    with socket.socket() as reserved:
        reserved.bind(("127.0.0.1", 0))
        result = SMTPTransport(settings(reserved.getsockname()[1])).send_invitation(
            "candidate@example.test", DISPATCH, WHEN
        )
    assert result.status == "retryable" and result.stage == "connect"


def test_explicit_mapping_keeps_password_protected():
    prefix = "ASSESSMENT_INVITATION_SMTP_"
    config = SMTPSettings.from_mapping(
        {
            prefix + key: value
            for key, value in {
                "HOST": "mail.vexenlabs.com",
                "PORT": "587",
                "TLS": "starttls",
                "USERNAME": "SYNTHETIC_USER",
                "PASSWORD": "SYNTHETIC_SECRET",
                "SENDER": "notices@example.test",
                "APPLICATION_ORIGIN": "https://assessment.example.test",
            }.items()
        }
    )
    assert config.host == "mail.vexenlabs.com" and config.port == 587 and config.tls == "starttls"
    assert "SYNTHETIC_SECRET" not in repr(config)
