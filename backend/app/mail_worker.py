"""Explicit Vexen invitation delivery; never run by API startup or the audit worker."""

import argparse
import json
import os
import sys
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import create_engine

from app.config import Settings
from app.notifications.delivery import DeliveryWorker
from app.notifications.smtp import SMTPSettings, SMTPTransport


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--status", action="store_true")
    mode.add_argument("--once", action="store_true")
    mode.add_argument(
        "--recover", action="store_true", help="Park up to 20 expired send barriers without SMTP"
    )
    parser.add_argument("--send", action="store_true", help="Explicitly permit external SMTP for this run")
    parser.add_argument("--limit", type=int, default=1)
    args = parser.parse_args()
    engine = None
    try:
        config = Settings()
        if config.mail_worker_database_url is None:
            raise ValueError("Configure separate mail database credentials")
        transport = None
        if args.once:
            environment = {**dotenv_values(Path.cwd() / ".env"), **os.environ}
            if not args.send or environment.get("ASSESSMENT_INVITATION_DELIVERY_ENABLED") != "1":
                raise ValueError("Explicit --send and invitation delivery enablement required")
            settings = SMTPSettings.from_mapping(environment)
            if (
                settings.host,
                settings.port,
                settings.tls,
                settings.sender,
                settings.application_origin.rstrip("/"),
            ) != (
                "mail.vexenlabs.com",
                587,
                "starttls",
                "support@vexenlabs.com",
                "https://exam.vexenlabs.com",
            ) or settings.timeout_seconds > 30:
                raise ValueError(
                    "Use the approved Vexen pilot transport profile and timeout at most 30 seconds"
                )
            transport = SMTPTransport(settings)
        engine = create_engine(
            config.mail_worker_database_url.get_secret_value(),
            hide_parameters=True,
            connect_args={"connect_timeout": 3, "options": "-c statement_timeout=5000 -c timezone=UTC"},
        )
        worker = DeliveryWorker(engine, transport)
        if args.once:
            print(json.dumps({"processed": worker.run_once(args.limit)}))
        if args.recover:
            print(json.dumps({"parked_uncertain": worker.recover()}))
        print(json.dumps({"mail_queue": worker.status()}, sort_keys=True))
    except Exception:
        print(
            "MAIL_WORKER=FAILED; check private configuration, role grants and queue status; never blindly resend uncertain work",
            file=sys.stderr,
        )
        raise SystemExit(1) from None
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    main()
