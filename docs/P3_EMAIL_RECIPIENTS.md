# Institution-confirmed email recipients

29 November 2026. Requirements SCH-01, TEN-01, IAM-01, SEC-01, GOV-01. Baseline 355be61; new forward migration 0021_email_recipient_decisions. Owner selected institution staff recording an offline identity/address check for this pilot. This is a staff attestation, not proof of mailbox access or email-link verification.

## Boundary and behavior

An active administrator/coordinator with exams.manage may attest the exact normalized email already stored for an active candidate in that institution. The request must explicitly state confirmation_basis=institution_offline_check. No account address is changed, and no alternative address may be substituted. The application cannot prove an offline check happened: staff remain accountable for that assertion. Existing candidates start unconfirmed; there is no automatic backfill or conversion of registrations/acknowledgements into recipient approval.

Decisions append immutable, monotonically revisioned confirm/revoke records per institution/candidate. The institution mutation lock and expected_revision fence competing decisions. A caller-supplied decision UUID plus identical actor/candidate/action/revision/email replays the original receipt. Changed reuse conflicts; a new request with a stale revision fails without mutation. Replaying an old confirmation after revocation returns history without restoring current approval. Another staff actor cannot take over the original actor's retry key, although authorized staff may read the bounded history.

Current institution_confirmed is true only when the latest decision is confirm, its frozen address equals the current account address, and candidate role/membership/account are active. It is an informational read, not a send reservation. An address mismatch, suspended membership, role change or inactive user makes the current status false. Returning the account to the same address/status can make a still-unrevoked attestation applicable again; this is not a permanent address-change event log. Explicit revocation prevents that until a new confirmation. The future worker must recheck current eligibility and bind a specific confirmation revision before send.

Revocation requires a prior latest confirmation and remains possible when the candidate is inactive/suspended or has changed role. Revocation preserves the prior frozen address and historical receipts. If membership no longer exists, the history FK prevents its destructive removal; ordinary membership suspension does not erase history. The API does not start attempts, change sitting timing/registration/allowance, acknowledge invitations, enqueue email dispatch or contact SMTP.

## Staff API

All routes are below /api/v1/tenants/{tenant_id}/exam-email-recipients. Current actor/session/tenant authority is rechecked before any historical retry. Missing and cross-tenant targets use generic errors.

| Method/path | Contract |
| --- | --- |
| GET /{candidate_user_id} | Current revision, institution_confirmed, and latest safe receipt; revision zero if no decisions |
| GET /{candidate_user_id}/history?offset=0&limit=25 | Descending revisions; bounded offset/limit and has_more; safe receipts only |
| PUT /{candidate_user_id}/decisions/{decision_id} | Append/replay confirm or revoke with expected_revision; atomic decision/audit/outbox |

Confirm body example with a synthetic address:

```json
{"action":"confirm","expected_revision":0,"email":"candidate@example.test","confirmation_basis":"institution_offline_check"}
```

Revoke body:

```json
{"action":"revoke","expected_revision":1}
```

Receipts contain decision/candidate/actor UUIDs, revision, action, basis and server timestamp. They never return the address. Staff must obtain/check the exact address from their existing authorized institutional process. Invalid-body errors, audit snapshots and generic outbox events exclude raw addresses and address hashes. Candidate, reviewer, author and generic audit-worker access is denied. No candidate-facing contact history or new private-source bypass is introduced.

## SQL and audit

One forced-RLS relation with staff SELECT/INSERT scope, same-tenant membership FK, per-candidate unique revision, normalized address constraint and mutation/truncate guards. The insertion guard rechecks current staff authority under the institution row lock, enforces next revision, binds confirmations to a currently active candidate's exact account address, and enforces revocation lineage. It overwrites supplied timestamps with database time. Application confirmation additionally uses the SMTP adapter's conservative ASCII single-mailbox validation; database binding to an account is not itself proof that a mailbox is deliverable.

Two registered safe-empty audit actions, exam.email_recipient_confirmed and exam.email_recipient_revoked, use the decision UUID as subject. Decision/audit/event/delivery staging and commit share one transaction. No independently committed audit or SMTP effect is added. Readiness now requires 0021, 28 forced-RLS relations, 31 enabled named guards and the new restricted grants. Runtime gains only SELECT/INSERT on this table; UPDATE/DELETE/TRUNCATE remain forbidden. Generic worker gains no contact-table privileges, and provisioning/readiness rejects accidental exposure.

Accepted migrations 0001–0020 stay unchanged. Downgrade to 0020 is permitted only with empty recipient history; populated history refuses removal. Do not downgrade an application database to work around a check failure.

## Verification and installation

Authoring results are recorded in PROGRESS.md before delivery. Real PostgreSQL cases cover confirmation/revocation/replay, concurrency, raw-address privacy, invalid bodies, tenant/role/current-identity denial, live candidate/address changes, immutable SQL history, forged actor/time/revision/address, rollback, missing guards/grants, worker separation and migration/schema round trip. No new browser or actual Vexen mailbox delivery claim is made.

Owner sequence: installer --check/install/--verify using disposable PostgreSQL. Only after focused pass, stop the application API, upgrade to 0021, run alembic check/current, refresh grant-runtime, then full live-media/backend and full browser gates plus actual new CI. No application migration or runtime-grant operation is performed by the installer.

## Approved transport inputs and remaining work

Owner-provided settings: mail.vexenlabs.com:587 STARTTLS; sender support@vexenlabs.com; public origin https://exam.vexenlabs.com. These values are recorded configuration choices, not verification of sender authorization, domain deployment, authenticated credentials or real delivery. Passwords stay out of chat/source. This increment connects no candidate data to the SMTP adapter.

Next bounded integration: durable dispatch intent and safe status API, separate restricted delivery worker, immutable confirmation binding, suppression for changed/revoked/inactive/closed registrations and uncertain-outcome fencing/reconciliation. No send is triggered by installing or calling this recipient API. Actual sandbox delivery and its explicit recipient, coordinator UI, human P3 review and final milestone acceptance remain open.
