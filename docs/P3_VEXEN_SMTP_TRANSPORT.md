# Vexen Mail SMTP transport foundation

29 November 2026. Requirements SCH-01, SEC-01, GOV-01. Baseline 18bbec8 (Foundation gate #27, all four jobs green in 14m 0s). Schema stays 0020_publication_archives; no migration/grant/API/frontend/dependency-pin changes.

## Selected transport and scope

The owner selected Vexen Mail SMTP and supplied mail.vexenlabs.com, port 587, STARTTLS. IMAP/TLS port 993 is incoming-mail configuration and is not used by this outgoing transport. The owner subsequently supplied sender support@vexenlabs.com and public origin https://exam.vexenlabs.com, and selected institution staff recording an offline address check. Authenticated SMTP credentials stay local and are not configured here. See P3_EMAIL_RECIPIENTS.md for the prepared confirmation prerequisite. No actual provider connection, credential lookup, account setup or external message was performed by this increment.

This increment implements an explicitly invoked transport library, not the candidate email workflow. It is not imported by application startup, HTTP routes or the existing audit receipt worker. No automatic registration sends or historical backfill can occur by installing it. The current worker remains local-only. There is no CLI send command. Database permission/tenant/recipient authorization, durable dispatch intent/leases, suppression/reconciliation and coordinator UI must be implemented and accepted separately before the adapter is connected to candidate data.

## Configuration boundary

SMTPSettings.from_mapping accepts an explicit mapping; it does not load a process .env, contact a server or activate sending. Missing/invalid settings fail with a fixed safe error. The proposed mapping keys are ASSESSMENT_INVITATION_SMTP_HOST, PORT, TLS, USERNAME, PASSWORD, SENDER, APPLICATION_ORIGIN and optional TIMEOUT_SECONDS. Every key uses the ASSESSMENT_INVITATION_SMTP_ prefix. TLS values are starttls or implicit; selected Vexen configuration is starttls/587. No plaintext/downgrade mode exists. Default socket timeout is 30 seconds, configurable 1–600; a timeout after body transmission is uncertain, not a delivery rejection.

Do not populate credentials in chat, source, audit or delivered examples. The eventual dedicated worker will obtain secrets locally through its deployment secret configuration. Settings repr masks every field and credentials use SecretStr. Usernames/passwords and envelope addresses use a conservative ASCII profile; SMTPUTF8, display names, address lists and internationalized mailbox syntax are not accepted in this first transport. Reject control/header injection characters, malformed single addresses and non-HTTPS origins. The configured origin must have no user information, path beyond root, query, fragment or redirect. The link is a fixed sign-in workspace root.

Verified TLS and hostname validation are mandatory, with TLS 1.2 minimum. STARTTLS must succeed before authentication; EHLO is repeated after upgrade. Missing STARTTLS, untrusted certificates and hostname mismatch cannot fall back to cleartext. The production default is the platform trust store. The injectable SSL context exists for private-CA deployments and tests, but must retain certificate and hostname verification. No fixture CA/key is loaded in production.

## Message and outcomes

One fixed generic plain-text invitation per explicit call, one sender and one recipient, no CC/BCC. The message contains only a sign-in reminder and configured HTTPS root, not exam title/time/content, marking material, accommodation reason, registration token or password. Dispatch UUID and original requested_at determine stable Message-ID and Date headers. The caller must persist/freeze those values, recipient, sender, origin and template version before calling; the stateless transport itself is not an idempotency ledger and does not validate tenant authority.

| Outcome | Meaning | Required future worker treatment |
| --- | --- | --- |
| accepted | Final DATA reply was 250 | Record provider acceptance; not inbox delivery or candidate acknowledgement |
| retryable | Known temporary negative response, or connection failure before body transmission | Apply future bounded policy only after eligibility recheck; transport itself never retries |
| rejected | Permanent negative/configuration/TLS-policy response | Record safe terminal reason for review; do not retry blindly |
| uncertain | Disconnect/timeout/unexpected reply after 354/body transmission began | Park for reconciliation; no automatic resend |

Results contain only status, phase and optional numeric reply code. Server reply bodies, addresses and credentials are neither logged nor returned. smtplib debugging is never enabled. Host/process instrumentation (including Python audit hooks) is outside this module's control and must not capture SMTP payloads/secrets. Confirmed acceptance survives cleanup failure; there is no QUIT-based reversal of acceptance. Unexpected local programming errors are not evidence that a send was unsent; future durable dispatch must treat an interrupted in-flight lease conservatively.

SMTP Message-ID does not guarantee duplicate prevention. Calling the stateless adapter twice can send twice; the later durable worker must enforce immutable dispatch identity and unknown-outcome fencing. A provider-specific reconciliation process remains open. Short socket timeouts can increase uncertainty; sender limits/timeouts must be reviewed with Vexen Mail before real use.

## Tests and next gates

Tests use one-connection loopback SMTP fixtures with real TLS and synthetic credentials/addresses only. The fixture certificate/private key in tests/fixtures/smtp are deliberately public, disposable test material for localhost; never use them for a real server. The certificate is valid from 29 November 2026 to 26 November 2036; fixture renewal is required outside that period. Tests load this CA explicitly; normal SMTPTransport uses default verification and rejects it. Tests require no external DNS/SMTP account, OpenSSL executable, PostgreSQL, MinIO or ClamAV. Both STARTTLS and implicit TLS are exercised; the selected deployment profile is STARTTLS.

Authoring: 542 portable tests passed in 15.98s, including 44 new configuration/message and real loopback TLS/SMTP cases. Ruff, dependency-pin and compatibility checks passed. No new database, browser or external-server tests were executed; the adapter is not integrated with those boundaries. Owner sequence: guarded installer --check/install/--verify, full backend live-media gate, inspect changes, commit/push and actual new CI. Existing full browser gate remains a regression gate for final acceptance; this transport-only increment introduces no browser flow. No application migration or grant refresh is required. A local-fixture pass is not Vexen server interoperability or real mailbox delivery evidence.

Next: supply sender and HTTPS application origin without passwords, approve a recipient-confirmation design, then implement tenant-bound durable intents/worker/reconciliation before any approved sandbox external send. Manual P3 review, external invitation acceptance and final P3 sign-off stay open.

References: https://docs.python.org/3.12/library/smtplib.html ; SMTP uncertainty and duplicate risk: https://www.rfc-editor.org/rfc/rfc5321.html sections 4.5.3.2.6 and 6.1. This application chooses conservative unknown-outcome handling; SMTP supplies no exactly-once dispatch contract.
