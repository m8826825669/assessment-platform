# Durable invitation dispatch — bounded Vexen pilot

29 November 2026. SCH-01, TEN-01, IAM-01, SEC-01, GOV-01, INT-01. Baseline 38a9298 / Foundation gate #29, all four jobs green in 19m 15s. Owner accepted 1162 full Windows/live-media tests, four browser wrappers, schema 0021 and runtime grants. This increment adds forward migration 0022_invitation_dispatch; existing migrations, SMTP adapter, frontend and dependency locks remain unchanged. It does not enable a service, populate a mail backlog from registrations, migrate an application database, provision application credentials or send actual Vexen mail.

## Intent and staff API

An active administrator/coordinator explicitly queues one generic notice for an active registration. Confirmation and registration revision are exact bindings, not instructions to look up a replacement address later. The candidate must have the latest applicable institution offline confirmation, current candidate membership/account, active institution, uncancelled sitting and an unclosed window. Publication archive does not cancel an existing sitting. Optional in-app acknowledgement is independent and neither required nor manufactured by email.

All paths are under /api/v1/tenants/{tenant_id}/invitation-dispatches. No endpoint sends SMTP or accepts an address, subject, body, SMTP settings or redirect.

| Method/path | Behavior |
| --- | --- |
| PUT /{dispatch_id} | Body registration_id, registration_revision, confirmation_id; explicit v1 intent and safe audit/outbox commit together |
| GET /{dispatch_id} | Safe intent identity, current status, transition sequence and attempt count |
| GET /{dispatch_id}/history?offset=0&limit=25 | Descending bounded immutable event history; limit up to 100, offset up to 1000000 |
| POST /{dispatch_id}/resolve | Only uncertain; expected_sequence, outcome accepted or rejected, basis provider_evidence_reviewed; records reviewed evidence, never sends or requeues |

A globally unique, nonzero caller dispatch UUID binds the original actor and three body fields. Identical retries return that original intent with its current status; changed reuse conflicts. Current actor/session/tenant authority is checked before replay. Another UUID cannot duplicate the same exact registration revision/confirmation/template binding. Pending, processing, sending or uncertain work for the same registration also blocks a new intent even after reconfirmation or registration amendment. Resolve uncertainty first; never use a new key to bypass it. After a terminal state, a different current revision/confirmation can support a separately authorized notice; this is an explicit new notice and can duplicate a previously received generic message. There is no resend/requeue endpoint, automatic reminder, bulk import of mail jobs, or automatic retry of uncertain outcomes.

Read receipts/history exclude raw addresses, transport replies, private accommodation reasons, content, hashes, secrets and lease tokens. Candidate/reviewer/author/foreign staff access is denied. Intent requested and reviewed resolution use registered safe-empty audit actions; audit/outbox failures roll back business changes. The existing generic audit worker continues writing local audit receipts only. It cannot execute delivery functions or read queue/contact data.

## Queue and network boundary

Two forced-RLS relations hold the protected intent/current scheduling state and immutable safe transition history. The dispatch row is also the durable, explicitly versioned work record (template_version=1), separate from audit.recorded.v1. A request never commits a generic audit event that a mail worker later reinterprets as a send. Identity fields cannot be changed by the API; protected histories cannot be updated, deleted or truncated. Empty migration round trip is supported; populated downgrade refuses history loss.

The delivery principal has SELECT on alembic_version and EXECUTE only on mail_claim, mail_begin, mail_finish, mail_recover and mail_queue_status. It gets no direct identity, recipient, question, provenance, scheduling, queue, audit or outbox table privileges. It cannot call the staff resolution or private eligibility/transition helpers. Schema owners remain trusted operators, not service credentials. Function bodies have fixed search paths, qualified relations, PUBLIC execution revoked, tenant-specific live checks and no arbitrary SQL/recipient parameters. Their owner may be a non-superuser table owner; forced policies remain enabled. Do not transfer function ownership to an application principal.

1. Claim one due row with SKIP LOCKED and a fresh UUID fence. This reservation has no recipient address and cannot send. Processing reservations expire after 300 database seconds and may be reclaimed with a new token.
2. Under the institution lock, recheck exact confirmation, current address, registration revision/status, sitting close/cancellation, candidate/account/institution and original requesting staff role/account. Revoked staff also suppresses queued work; an expired login session does not retract a durable authorized request. An ineligible intent becomes suppressed.
3. Commit a sending barrier with a 300-second fence before returning its single protected destination/date to the process. Only a successfully returned commit permits transport invocation. A lost commit response or crash after this point is conservatively unknown, even if no bytes were sent.
4. SMTP uses the existing fixed generic plain-text template, stable dispatch Message-ID/date, one recipient and normal authenticated sign-in link. No business transaction or institution lock is held across network I/O.
5. Record a classified result atomically with immutable history. Confirmed acceptance is not inbox delivery, bounce status, acknowledgement or exam start. Unknown adapter exceptions are uncertain. A lost finish commit or crash after acceptance leaves a sending barrier that expires to uncertain, never an automatically resendable pending job.

A state change after the final eligibility check can race a network send. There is no claim of atomic cancellation, SMTP exactly-once delivery or cryptographic proof of provider acceptance. Generic content sends candidates to current server state. A delayed old process may finish network I/O after lease expiry; its result cannot overwrite a newer fence, and uncertain work is never automatically reclaimed for another send.

## Status and retries

| State/event | Meaning |
| --- | --- |
| pending | Explicit intent queued or classified safe retry scheduled |
| processing | Fenced pre-send reservation; no message has been authorized by this reservation yet |
| sending | Committed send barrier; actual network result may be unknown |
| accepted | Adapter reported confirmed DATA acceptance, or staff recorded reviewed acceptance (history distinguishes resolved_accepted) |
| rejected | Confirmed permanent rejection, retry budget exhausted, or reviewed rejection; history distinguishes them |
| suppressed | Current eligibility/binding failed before the send barrier; terminal |
| uncertain | Possible send without a durable confirmed outcome; terminal until evidence review |

Maximum three transport attempts per intent. Only the adapter's retryable outcome schedules pending at 60 then 120 database seconds after the failed attempts; third retryable result is terminal rejected. Stable identity/date/content apply on all retries; Message-ID is correlation, not recipient-side deduplication. Certificate/authentication/permanent rejection follows the accepted SMTP adapter classification. No provider failover, bounce webhook or automatic reconciliation is implemented.

The bounded --recover operator mode parks up to 20 expired sending barriers without SMTP credentials or network sends. Normal claims also park encountered expired sending barriers. --status is read-only; an expired sending row remains labelled sending until recovery runs. Reconciliation requires staff to check provider evidence outside this application, explicitly attest basis=provider_evidence_reviewed and fence the current sequence. It records accepted/rejected only; it is not an assumption that an absent log proves unsent. Where evidence is inconclusive, leave uncertain. No raw provider logs or recipient addresses are stored in the resolution audit. Exact same-actor resolution replay is read-only; stale or changed resolution conflicts.

## Local installation and later activation

Installer --check/install/--verify uses the activated backend Python and disposable PostgreSQL. Verification includes actual local-loopback TLS SMTP with synthetic recipients only. No frontend change means no npm install/build is required by this installer. After focused pass, stop API; application upgrade/check/current to 0022 and grant-runtime are required, followed by both full live-media/browser gates and new actual CI. A generic audit worker's grants do not become delivery grants.

A separate delivery role can then be provisioned with python -m app.manage create-mail-worker-role --write-env (or grant-mail-worker for an existing dedicated role). Password input is private; configuration writes ASSESSMENT_MAIL_WORKER_DATABASE_URL without replacing API/owner/audit-worker URLs. Never supply an owner, runtime or generic worker URL to the delivery process. Normal API and audit-worker startup never import a running delivery loop. No scheduler/service installation is included.

The standalone command python -m app.mail_worker --status checks role isolation and reports counts. python -m app.mail_worker --recover parks expired barriers without a send. Actual delivery additionally requires ASSESSMENT_INVITATION_DELIVERY_ENABLED=1 and explicit --once --send, with --limit 1 by default (maximum 20). This double gate is separate from the install/verify workflow and is not a request to run actual delivery now.

Approved pilot profile: mail.vexenlabs.com, 587, starttls, support@vexenlabs.com, https://exam.vexenlabs.com; SMTP timeout at most 30 seconds per socket operation. Configure ASSESSMENT_INVITATION_SMTP_HOST/PORT/TLS/USERNAME/PASSWORD/SENDER/APPLICATION_ORIGIN privately in the process environment or backend .env; the transport supplies no defaults. Credentials are not included in this artifact. CLI rejects a changed sender/origin/provider profile before any claim or network call. A changed profile/template requires its own source/configuration review. The settings file and its backups remain private and untracked.

## Retention, evidence and remaining gates

For this bounded pilot, dispatch identity and outcome history are retained immutably with the existing confirmation records for operational reconciliation. There is no automatic purge, address replication in the queue or generic audit payload, downloadable private history, arbitrary provider-text storage or broad operator export. Institution retention/erasure policy, production encryption/secret rotation, durable scheduling, throughput/latency/service monitoring and reviewed deletion/export need release decisions before production; no indefinite legal-retention claim is made.

Authoring evidence is recorded in PROGRESS.md before delivery. Real PostgreSQL cases cover API authority/replay/conflict, live suppression, SQL binding/immutable history, atomic intent/history/audit/outbox and resolution rollback, concurrent requests/workers, stale fences, crashes before/after send barriers, accepted-send receipt failure, bounded retries, credential isolation, migration preservation and a non-superuser function owner. End-to-end loopback STARTTLS checks exercise confirmed acceptance, permanent refusal and lost response after message body. These do not verify the actual Vexen server, sender ownership, domain deployment, credentials, inbox delivery or bounce handling.

Coordinator UI, actual explicitly authorized sandbox recipient/delivery evidence, human P3 UI review and final P3 acceptance remain open. P4 attempts/deadlines/answer persistence and P5 scoring are unchanged and remain future work. Do not start a production mail service or send to real candidates as part of installer acceptance.

## Coordinator browser follow-up — 30 November 2026

Dispatch backend accepted at c64b20a / Foundation gate #30. P3_INVITATION_EMAIL_BROWSER.md describes prepared frontend 0.18.0 controls and a new staff GET collection at /invitation-dispatches?registration_id=... with bounded offset/limit and safe projections. No migration/grant refresh or SMTP activation is added. Owner focused/full/browser/new-CI and actual sandbox delivery acceptance remain pending.
