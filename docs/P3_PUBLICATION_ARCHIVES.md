# PUB-01 / SCH-01 publication archive lifecycle

Accepted baseline acfe457: owner Windows full gate 1032 tests, all four full browser wrappers, schema 0019/grants ready, and all four Foundation gate #24 jobs green in 15m 45s. This increment prepares migration 0020_publication_archives and frontend 0.16.0. Dependency pins remain unchanged. Owner full live-media/browser and actual new CI remain required; P3 is not complete.

## Policy and screen prototype

An archive is an irreversible decision about one exact publication ID, not its whole exam lineage. It prevents creating new sittings, including replacement sittings, using that publication. It does not rewrite a publication, provenance record, draft, sitting, registration, accommodation or acknowledgement. It does not cancel an existing sitting or make an already registered candidate ineligible. Coordinators can publish a later eligible draft and schedule that different publication normally. A content-review archive is not an emergency stop for existing sittings; cancellation has its own existing policy and authority.

| Screen state | Meaning and controls |
| --- | --- |
| Archive status unknown | Frozen snapshot may be inspected; new scheduling stays disabled until a successful status read |
| Active for new sittings | Schedule or explicitly choose a fixed archive reason and confirm the permanent action |
| Archive write uncertain | Retain the exact publication ID, PUT path and reason; lock conflicting controls and offer identical retry |
| Archived | Show UTC decision time and human-readable reason; no archive/restore control; new sitting form disabled |
| Stale second tab | Server rejects new scheduling, retains entered form and requires refreshed publication status |

Existing sitting receipts remain recoverable. An interrupted status refresh removes an unconfirmed active status; a known archived receipt remains visible. Tenant/session unmount discards late responses and protected state is cleared on permission denial/expiry. Pending archive requests use the existing unsaved-work navigation protection. No token, decision or body is saved in browser storage.

## API and replay

Staff with current exams.manage authority use GET or PUT `/api/v1/tenants/{tenant_id}/exam-blueprints/publications/{publication_id}/archive`.

PUT accepts only `reason_code`: superseded, content_review or no_longer_needed. The fixed values avoid arbitrary private reason text. Confirmation explains that existing candidates are unaffected. There is no unarchive or reason-edit endpoint.

The response is publication_id, reason_code, created_by and archived_at. The database assigns the time; callers cannot choose the actor/time. Same-publication, same-reason replay returns the original receipt, even from another currently authorized coordinator. A changed reason conflicts without replacing history. Authority is checked before looking up a replay.

GET of an existing unarchived publication returns 404 with the registered code publication_archive_not_found. A missing/inaccessible publication is a separate generic not-found response; clients must not treat every 404 as proof of active status. Candidate/reviewer access is denied. Current archive status is separate from immutable publication GET and publish-replay responses, which retain their exact original shapes and content.

New sitting and replacement requests reject an archived publication with 409/publication_archived before adding business/audit/outbox rows. Committed sitting/replacement retries are checked first and continue acknowledging original receipts; they never recreate or reactivate anything. Existing sitting registration/import, withdrawal, accommodation, acknowledgement and eligibility retain their existing policies. P4 must preserve this distinction when later implementing actual starts.

## Database, concurrency and privacy

A new publication_archives table has a same-tenant publication FK, fixed-reason constraint, actor FK and immutable server time. Forced RLS permits only current active admin/coordinator reads/inserts in an active institution. Runtime gets SELECT/INSERT only; worker access remains forbidden. No new definer function or private content/hash privilege is introduced. Prior migration bytes, publication JSON v1 and private provenance remain unchanged. There is no data backfill.

The archive insert and new sitting guards take the existing institution mutation lock. API access rechecks live authority under that lock. Archive-first prevents the new sitting; sitting-first allows that sitting to commit before archiving. Membership changes share the same serialization boundary. SQL guards reject owner/runtime archive UPDATE/DELETE/TRUNCATE and reject new sitting inserts against an archived publication even when bypassing the HTTP handler. The API commits the archive, safe-empty exam.publication_archived audit and outbox atomically. This does not claim that privileged ad-hoc SQL automatically produces application audit records or that disabled/replaced guards protect against their operator.

Readiness requires schema 0020, 27 forced-RLS relations, 29 named enabled guards and separated runtime/worker privileges. A disabled guard or missing archive grant fails closed. Downgrade refuses to discard archive rows; an empty archive table can round-trip to 0019. Do not downgrade a populated archive as routine rollback. Legacy publications can be archived by exact ID without rewriting them or inventing missing provenance.

## Installation and gates

Stop the application API. From backend with its activated environment run the guarded installer --check, install and --verify. Focused verification uses random disposable PostgreSQL databases and synthetic users, not application data. The installer does not migrate the configured database or refresh its roles.

After focused checks pass: apply python -m alembic upgrade head; run python -m alembic check/current; refresh python -m app.manage grant-runtime. No worker grant expansion is needed. Restart the API and check normal readiness. Start the dedicated live-media services using the existing scanner override 23310, run full scripts/verify.py --local-postgres and scripts/verify_browser.py, then review/stage intended files, commit/push and obtain actual new CI.

Tests must cover exact-publication scope, replay/conflict, original payload/provenance stability, preserved sitting/registration/eligibility, new replacement rejection and old replacement replay, current authority/tenant/session boundaries, database mutation/truncate/actor/time guards, disabled/missing guards/grants, worker separation, audit/outbox rollback, forced lock order, concurrency, migration/metadata preservation and the actual coordinator UI. The browser harness retains original SQL row/audit assertions and adds exactly one archive decision/event despite committed-response loss; a stale tab must create no new sitting. Narrow viewport, keyboard confirmation, status-read interruption and recovery are part of that journey.

Full accessibility certification, candidate technical readiness, external invitation transport, P3 closure, P4 attempts and P5 grading remain separate. No production, capacity, outbound delivery or WCAG conformance claim is made.


## Authoring evidence

498 portable tests and 168 real PostgreSQL 16.2 integration tests passed, including all 39 archive cases, the existing private provenance cases and sitting/cancellation/replacement regressions. All three P3 browser wrappers passed in 73.34s: four coordinator scenarios (including archive response loss, status-read interruption, stale tab and preserved snapshot/sitting), six sitting-management and five candidate scenarios. SQL confirms exactly one archive row/event and no extra sitting after the rejected stale request. Browser evidence uses authoring Chromium 158.0.8127.0 through the existing optional executable override; CI defaults are unchanged. Ruff lint/format, dependency pins and diff checks passed. Owner Windows/PostgreSQL 17 full live-media/browser and actual new CI remain required.

Frontend 0.16.0 passed all 54 tests, TypeScript, Prettier and the final production build; npm audit reported zero vulnerabilities. Dependency pins/compatibility, accepted migration byte preservation and guarded-installer baseline/apply/idempotence/LF/drift checks passed. No configured application database was migrated, and no application runtime grants or business data were changed; database execution used disposable fixtures.
