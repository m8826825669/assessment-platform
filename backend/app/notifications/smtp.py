"""SCH-01/SEC-01 single-recipient SMTP transport, without retries or queue effects."""

import re
import smtplib
import ssl
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import format_datetime
from typing import Literal, Mapping
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import SecretStr


class MailConfigurationError(ValueError):
    """Safe configuration/intent failure; values must never be included."""


def _ascii_text(value: str) -> bool:
    return isinstance(value, str) and bool(value) and all(32 <= ord(c) < 127 for c in value)


def _mailbox(value: str) -> bool:
    if not _ascii_text(value) or len(value) > 254 or value.count("@") != 1:
        return False
    local, domain = value.rsplit("@", 1)
    return (
        len(local) <= 64
        and re.fullmatch(r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~.-]+", local) is not None
        and not local.startswith(".")
        and not local.endswith(".")
        and ".." not in local
        and _host(domain)
        and "." in domain
    )


def _host(value: str) -> bool:
    return (
        _ascii_text(value)
        and len(value) <= 253
        and all(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", p) for p in value.split("."))
    )


@dataclass(frozen=True, repr=False)
class SMTPSettings:
    host: str
    port: int
    tls: Literal["starttls", "implicit"]
    username: SecretStr
    password: SecretStr
    sender: str
    application_origin: str
    timeout_seconds: int = 30

    def __repr__(self):
        return "SMTPSettings(<protected>)"

    def __post_init__(self):
        valid = (
            _host(self.host)
            and type(self.port) is int
            and 1 <= self.port <= 65535
            and self.tls in {"starttls", "implicit"}
            and isinstance(self.username, SecretStr)
            and isinstance(self.password, SecretStr)
            and _ascii_text(self.username.get_secret_value())
            and _ascii_text(self.password.get_secret_value())
            and _mailbox(self.sender)
            and type(self.timeout_seconds) is int
            and 1 <= self.timeout_seconds <= 600
        )
        try:
            origin = urlsplit(self.application_origin)
            valid = valid and (
                _ascii_text(self.application_origin)
                and origin.scheme == "https"
                and origin.hostname is not None
                and _host(origin.hostname)
                and origin.username is None
                and origin.password is None
                and origin.path in {"", "/"}
                and not origin.query
                and not origin.fragment
                and (origin.port is None or 1 <= origin.port <= 65535)
                and "?" not in self.application_origin
                and "#" not in self.application_origin
                and "\\" not in self.application_origin
            )
        except (ValueError, TypeError):
            valid = False
        if not valid:
            raise MailConfigurationError("Invalid protected SMTP configuration")

    @classmethod
    def from_mapping(cls, environment: Mapping[str, str]):
        """Only explicitly supplied settings; does not connect or read a process .env."""
        prefix = "ASSESSMENT_INVITATION_SMTP_"
        try:
            return cls(
                host=environment[prefix + "HOST"],
                port=int(environment[prefix + "PORT"]),
                tls=environment[prefix + "TLS"],
                username=SecretStr(environment[prefix + "USERNAME"]),
                password=SecretStr(environment[prefix + "PASSWORD"]),
                sender=environment[prefix + "SENDER"],
                application_origin=environment[prefix + "APPLICATION_ORIGIN"],
                timeout_seconds=int(environment.get(prefix + "TIMEOUT_SECONDS", "30")),
            )
        except (KeyError, ValueError, TypeError):
            raise MailConfigurationError("Invalid protected SMTP configuration") from None


@dataclass(frozen=True)
class SMTPOutcome:
    status: Literal["accepted", "retryable", "rejected", "uncertain"]
    stage: str
    smtp_code: int | None = None


def invitation_bytes(
    settings: SMTPSettings, recipient: str, dispatch_id: UUID, requested_at: datetime
) -> bytes:
    """Use an already authorized immutable intent; this function grants no recipient authority."""
    if (
        not _mailbox(recipient)
        or not isinstance(dispatch_id, UUID)
        or dispatch_id.int == 0
        or not isinstance(requested_at, datetime)
        or requested_at.tzinfo is None
        or requested_at.utcoffset() is None
    ):
        raise MailConfigurationError("Invalid protected invitation intent")
    message = EmailMessage(policy=SMTP)
    message["From"] = settings.sender
    message["To"] = recipient
    message["Subject"] = "You have an assessment invitation"
    message["Date"] = format_datetime(requested_at.astimezone(UTC), usegmt=True)
    message["Message-ID"] = f"<{dispatch_id.hex}@{settings.sender.rsplit('@', 1)[1].lower()}>"
    message.set_content(
        "Sign in to the assessment workspace to review your current invitations.\n\n"
        + settings.application_origin.rstrip("/")
        + "/\n\nOpening this link does not acknowledge an invitation or start an exam.\n"
    )
    return message.as_bytes()


def _negative(code: int, stage: str, *, after_body=False) -> SMTPOutcome:
    if 400 <= code <= 499:
        return SMTPOutcome("retryable", stage, code)
    if 500 <= code <= 599:
        return SMTPOutcome("rejected", stage, code)
    return SMTPOutcome("uncertain" if after_body else "rejected", stage)


class SMTPTransport:
    def __init__(self, settings: SMTPSettings, *, context: ssl.SSLContext | None = None):
        self.settings = settings
        self.context = context if context is not None else ssl.create_default_context()
        if self.context.verify_mode != ssl.CERT_REQUIRED or not self.context.check_hostname:
            raise MailConfigurationError("Verified TLS is required")
        self.context.minimum_version = max(self.context.minimum_version, ssl.TLSVersion.TLSv1_2)

    def send_invitation(self, recipient: str, dispatch_id: UUID, requested_at: datetime) -> SMTPOutcome:
        body = invitation_bytes(self.settings, recipient, dispatch_id, requested_at)
        client = None
        stage, body_started = "connect", False
        try:
            if self.settings.tls == "implicit":
                client = smtplib.SMTP_SSL(
                    self.settings.host,
                    self.settings.port,
                    timeout=self.settings.timeout_seconds,
                    context=self.context,
                )
            else:
                client = smtplib.SMTP(
                    self.settings.host, self.settings.port, timeout=self.settings.timeout_seconds
                )
            stage = "tls"
            code, _ = client.ehlo()
            if code != 250:
                return _negative(code, stage)
            if self.settings.tls == "starttls":
                client.starttls(context=self.context)
                code, _ = client.ehlo()
                if code != 250:
                    return _negative(code, stage)
            stage = "auth"
            client.login(self.settings.username.get_secret_value(), self.settings.password.get_secret_value())
            stage = "envelope"
            code, _ = client.mail(self.settings.sender)
            if code != 250:
                return _negative(code, stage)
            code, _ = client.rcpt(recipient)
            if code not in {250, 251, 252}:
                return _negative(code, stage)
            stage = "data"
            code, _ = client.docmd("DATA")
            if code != 354:
                return _negative(code, stage)
            # After 354, any transport failure may have lost the final acceptance.
            body_started = True
            quoted = b"\r\n".join(
                b"." + line if line.startswith(b".") else line for line in body.split(b"\r\n")
            )
            client.send(quoted + b".\r\n")
            code, _ = client.getreply()
            return (
                SMTPOutcome("accepted", stage, 250)
                if code == 250
                else _negative(code, stage, after_body=True)
            )
        except ssl.SSLCertVerificationError:
            return SMTPOutcome("rejected", stage)
        except smtplib.SMTPResponseException as error:
            return _negative(error.smtp_code, stage, after_body=body_started)
        except smtplib.SMTPNotSupportedError:
            return SMTPOutcome("rejected", stage)
        except (OSError, smtplib.SMTPException):
            return SMTPOutcome("uncertain" if body_started else "retryable", stage)
        finally:
            if client is not None:
                # Cleanup failure cannot undo confirmed DATA acceptance or expose server text.
                with suppress(OSError, smtplib.SMTPException):
                    client.close()
