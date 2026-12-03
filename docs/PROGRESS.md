# Current checkpoint — 3 December 2026: P3 consolidated review

Runtime baseline **9aef32b**, frontend **0.19.0**, schema **0022_invitation_dispatch** accepted: owner **1236** full Windows/live-media tests (3258.01s), all **five** browser wrappers (266.48s), Foundation gate **#33** / [run 47103925423](https://github.com/m8826825669/assessment-platform/actions/runs/47103925423), all four jobs green in **17m08s**. Owner confirms sign-in survives refresh and logout survives refresh. Controlled Vexen pilot: one processed/accepted notice and intended inbox receipt, delivery disabled afterward; no recurring service or production activation.

**P3 implementation and automated evidence are accepted; formal P3 closure is blocked on targeted human review.** The owner explicitly says remaining stale/failed-request recovery, archive/cancellation warnings, keyboard navigation and narrow-screen/200% zoom checks are not checked. See **P3_ACCEPTANCE.md** and **P3_EXIT_CHECKLIST.md**. P3-001..P3-004 accepted; P3-005 in progress. Do not add P3 to completed_milestones or start P4 yet. This documentation increment changes no runtime/database/grants/credentials/mail configuration and executes no new live tests.

The entries below are historical checkpoints, not current blockers or new verification claims.

# Historical checkpoint — 3 December 2026 (before owner session gates)

Owner accepted candidate duration wording at **75a7c26**, Foundation gate **#32**, run **47060754664**: all four jobs passed on rerun in **19m15s**. Initial Python 3.12 failure was storage/scanner startup before the test gate; root cause unconfirmed.

Prepared frontend **0.19.0** reload-safe HttpOnly browser sessions (IAM-01, SEC-01, TEN-01). Reuses schema 0022 and existing backend expiry/revocation. No migration, grants, credentials, application-data change, SMTP send or deployment. See P3_BROWSER_SESSIONS.md for trust boundary, checks and limitations. Authoring checks: 88 frontend tests, typecheck/format/build, 37 real PostgreSQL identity tests and four P3 browser wrappers (25 scenarios) passed. Linux authoring PostgreSQL was 16.2; Windows/PostgreSQL 17/live-media/new CI remain owner gates. Owner full live-media/browser verification, manual reload/logout review and actual new CI remain required before acceptance.

# Progress

## Prior checkpoint — 3 December 2026 (before reload-safe sessions)

Accepted **9107b11**, coordinator invitation email browser workflows, Foundation gate **#31** ([run 46342535526](https://github.com/m8826825669/assessment-platform/actions/runs/46342535526)): owner screenshot shows all four jobs green in **18m 20s**. Owner full Windows/live-media verification **1236 passed**, 2720.57s; five browser wrappers **5 passed**, 263.94s. Schema remains **0022_invitation_dispatch**.

Owner completed a controlled Vexen SMTP pilot: one pending request, one processed, accepted=1, followed by an inbox screenshot of the expected generic invitation. Candidate local UI showed the upcoming sitting and a separately saved acknowledgement plus browser setup response. Delivery was disabled again; no recurring service or production deployment is approved. Refresh persistence and final P3 sign-off remain open.

Prepared a text-only candidate clarification: replace allowance with time allowed to complete the exam and distinguish access times from completion duration. Server values and all timing/mail behavior remain unchanged. Existing frontend 70 tests/typecheck/targeted formatting are the authoring checks; owner copy review and new CI pending. See P3_CANDIDATE_DURATION_WORDING.md. Apparent sidebar repetition in scrolling screenshots remains unconfirmed.

## Prior checkpoint — 30 November 2026

Accepted **c64b20a**, durable invitation dispatch and isolated mail worker, Foundation gate **#30** screenshot: all four jobs green in **18m 41s**; no run ID supplied. Owner full Windows/live-media gate **1227 passed**, 3118.12s; all four browser wrappers passed, 461.06s. Application schema **0022_invitation_dispatch**, alembic check clean, runtime grants ready. SMTP remains disabled; no actual Vexen delivery evidence is claimed.

Prepared frontend **0.18.0** coordinator Invitation email workspace: offline staff confirmation/revocation, explicit generic dispatch queueing, safe status/history/discovery and reviewed uncertainty resolution. One scoped read collection is added using existing grants. Schema stays 0022 with no migration/grant/credential or configured application-data change. Owner focused/full/browser/new-CI acceptance remains required. Actual provider sandbox delivery, operational activation, human UI review and **final P3 acceptance remain pending**. See P3_INVITATION_EMAIL_BROWSER.md.

## Prior checkpoint — 28 November 2026

Accepted source **70e9664**: registration/sitting lifecycle browser workflows, frontend 0.15.0, schema 0018_invitation_acceptances. Owner full Windows gate: **990 passed**, 2205.18s; all **four browser wrappers passed**, 331.17s. Owner screenshot: **Foundation gate #22**, all four jobs green in **12m 44s**. No workflow run ID was supplied. Earlier login failure did not recur; cause remains unresolved. The short desktop sidebar defect is corrected and covered by the accepted browser gate.

**P3 remains in progress.** Review completed against accepted source; see P3_ACCEPTANCE_REVIEW.md for the evidence matrix and source findings. Next bounded increment: **PUB-01 publication immutability and provenance hardening**. Publication archive, readiness scope/evidence, targeted manual UI review and external invitation delivery remain open. Actual attempts/deadlines/answer persistence stay P4; grading stays P5. No runtime/schema/grant changes or new test run occurred during this documentation review.

Entries below are chronological history. Their earlier pending statuses do not supersede this checkpoint. Do not claim final P3 or production acceptance.

## Prior implementation — publication hardening

Prepared 0019_publication_provenance over accepted b8e48da / Foundation gate #23 (14m 47s). Publications gain immutable/truncate guards and separate SQL-derived, ordered exact-source provenance; v1 publication bytes and legacy receipts remain unchanged. Hashes stay private from runtime SQL and HTTP. Readiness and safe-column runtime grants change; owner application migration/grant refresh must follow disposable focused verification. See P3_PUBLICATION_HARDENING.md. Owner full live-media/all-browser and new CI remain pending; P3 stays open.

## Historical progress

Controlling baseline MASTER_ROADMAP.md v1.0; detailed phase plan P2_QUESTION_BANK_PLAN.md. Updated 2 November 2026. Source/API/UI 0.12.0, P2-007. Original roadmap and Word baseline unchanged.

## Accepted

P0/P1 and P2-001 through P2-006 accepted. Latest owner evidence: 652 strict tests, VERIFICATION=PASS; all five API dependencies ok; worker healthy; pushed commit 6bae92a, main/origin/main and green Foundation gate #7. Full SHA, workflow run ID and individual job logs not supplied. See LOCAL_VERIFICATION_P2_006.md.

## Current: P2-007

Next.js/TypeScript institution workspace: memory-only login and institution switch, permission-based navigation, paged/filterable bank, structured seven-type editor, immutable save/history/inspection, conflict/validation recovery, safe saved candidate rendering, independent review/return/retirement, approved coordinator previews, active taxonomy administration, private image reserve/upload/scan/reuse and atomic JSON import/retry/receipt controls. Clear staff-only marking fields and responsive/keyboard-oriented native controls.

Fixed upstream Node proxy forwards explicit headers, bounded bytes and no-store responses without cookies or public storage URLs. Added exact-version reviewer preview API using existing review authority, projection and verified media. Eight accepted migration files, head 0008, Python dependency locks, content v1 and domain reference remain unchanged; no grants or media policy refresh needed.

## Evidence and next gate

Authoring portable gate: 393 tests passed, no skips; dependencies, Ruff lint/format passed. Frontend component/proxy tests, TypeScript, formatting and production build evidence in VALIDATION_P2_007.txt. Standard Python collection 659 (393 portable / 266 integration), including seven new reviewer-preview cases. Separate real browser harness collects one Python test launching three Playwright scenarios against disposable restricted PostgreSQL/private S3/ClamAV fixtures.

P2-007 is NOT accepted yet. Authoring environment could not run supported real PostgreSQL/storage/browser services; managed preview failed on incompatible launcher flags. No browser screenshot, live journey, WCAG certification or new CI success is invented. Follow P2_007_UPGRADE_WINDOWS.md: strict backend, frontend and actual browser gates, manual UI checks/readiness/worker, then new commit and actual CI. Only then enter P2-008 milestone acceptance; P2 overall remains incomplete.

## Limits

No candidate exam runner/response persistence, grading, exam assembly, branding/member management UI, production deployment or support console. Memory-only drafts and retry keys are lost on reload; retain uncertain import keys privately. Internal JSON imports only; static PNG/JPEG media only; initial taxonomy picker caps active terms at 10,000 and feedback display at 100. Automated focus/narrow checks do not establish complete accessibility. Production storage/support/licensing/retention/recovery/capacity decisions remain deferred as documented. Existing TestClient deprecation warning tracked.

## Owner gate and correction 0.12.1

Owner strict backend: 659 passed in 664.15s, VERIFICATION=PASS, schema/media healthy. Original frontend checks/build passed; live browser gate failed on decorative navigation accessible names and ambiguous alert locators. npm reported moderate/critical Vitest development-tool findings. Frontend-only 0.12.1 corrects those names/selectors and pins Vitest 4.1.12. API/backend source remains 0.12.0. Follow P2_007_FIXES_WINDOWS.md; actual corrected browser/new-CI acceptance remains pending. See LOCAL_VERIFICATION_P2_007.md and VALIDATION_P2_007_FIXES.txt.

### Saved-editor and layout correction 0.12.2

Owner 0.12.1: zero npm vulnerabilities; 17 frontend tests/type/format/build pass; role/tenant browser scenario passes, two scenarios fail. Saved-editor snapshot confirms a populated prompt with no server error; exact implicit-label matching includes textarea text. Source 0.12.2 separates label/control, constrains responsive intrinsic sizes, waits for reload completion and retains the no-overflow assertion with numeric diagnostics. New saved parent/child label regression increases frontend tests to 18. Backend/API remains 0.12.0; dependencies stay as 0.12.1. Corrected real browser/new CI pending; use P2_007_FIXES_0_12_2_WINDOWS.md.

### Table-label containment correction0.12.3

Owner0.12.2 proves all seven-type author/review/coordinator/immutable snapshot and tenant/role browser journeys. Frontend18/type/format/build pass. Only final narrow width fails (390 viewport,474 document,390 body). Source0.12.3 replaces absolute hidden table action labels with explicit accessible names and contains positioned descendants in the scrolling table. Diagnostic includes positioned table/shadow content; strict width assertion unchanged. No dependency/backend/schema change. Follow P2_007_FIXES_0_12_3_WINDOWS.md; viewport/manual/new-CI acceptance remains pending.

## P2-008 acceptance work (8 November 2026)

P2-007 accepted on the owner evidence in LOCAL_VERIFICATION_P2_007.md. P2-008 adds an immediate history-state update after review decisions and strengthens the existing browser and PostgreSQL regressions. The phase remains open until the corrected source passes the strict local and CI gates in P2_008_ACCEPTANCE.md.


## P3 baseline verification and revision work — 27 November 2026

Owner evidence closes the current fixed-draft/publication/audit/access increment at 3c22436. Full Windows verification passed 680 tests, zero skips; Foundation gate #12 (45951039305) succeeded in 7m 36s. P2 acceptance is recorded from prior owner strict/backend/frontend/browser evidence and green run #11 at 63b4e96. The repository backlog previously lagged this evidence.

P3 revisioned drafts are now implemented under migration 0013, with immutable lineage, same-exam counters, replay and stale-write checks, audit/outbox atomicity, publication fencing and preserved historical publication reads. Authoring unit tests 398 passed; lint/format and offline SQL passed; 20 new PostgreSQL cases collect. Real database execution, full gate and new CI remain pending. See P3_DRAFT_REVISIONS.md. No P3 milestone completion is claimed. Scheduling and coordinator acceptance remain planned.


27 November 2026 ? Owner verification for migration 0013 passed. The corrected legacy-data preservation test passed, application schema comparison is clean, and the full Windows gate passed 703 tests with zero failures, errors or skips. Dependencies, lint, formatting and live PostgreSQL/media checks passed. Remote CI remains pending.


## P3-004 scheduling foundation - 27 November 2026

Owner baseline 6af1026 is verified by 703 passing local tests and green Foundation gate #13 in 7m 23s. Prepared migration 0014 for immutable exact-publication sittings, atomic JSON candidate registration batches, recorded extra-time allowances and candidate timing eligibility. Added tenant/role SQL policies, guarded inserts, safe audit/outbox actions and readiness/grant checks. Authoring pinned unit suite 425 passed, lint/format/dependency/offline SQL passed, 27 integration cases collect. Real PostgreSQL, full regression and new CI remain pending. See P3_SITTINGS.md for boundaries and remaining P3-004 work.


27 November 2026 - Owner verification for migration 0014 passed. The corrected downgrade/reupgrade test passed; application revision 0014_exam_sittings and runtime grants are ready. Full Windows verification passed 757 tests with zero failures, errors or skips. Dependencies, lint, formatting and PostgreSQL/live-media checks passed. Remote CI remains pending. P3-004 remains incomplete.


## P3-004 cancellation increment - 27 November 2026

Scheduling foundation 43bc993 is accepted on owner evidence: 757 strict local tests, schema 0014/runtime grants ready and green Foundation gate #14 (46013682334), all four jobs successful in 7m 59s. Added a separate immutable pre-opening cancellation receipt, retry/conflict rules, blocked new registrations, candidate cancellation eligibility, tenant SQL boundaries and atomic audit/outbox. Migration 0015 extends readiness/runtime grants; worker privileges remain separate. See P3_CANCELLATIONS.md. Owner full live-media gate and new CI remain pending; P3 stays open.

Authoring cancellation evidence: 426 portable tests passed; real PostgreSQL 16.2 focused runs passed 62 and 136 tests (overlapping), including all 24 cancellation cases and migration/schema checks. Repository lint/format, dependency checks and guarded-installer smoke tests passed. Owner PostgreSQL 17/full live-media verification and new CI are still pending.


## P3-004 registration decisions - 27 November 2026

Cancellation cc82675 is accepted on owner evidence: 782 strict local tests and green Foundation gate #15, run 46030933675 (9m 11s), all four jobs green. Migration 0016 adds immutable withdrawal/accommodation decisions with per-registration revisions and separate staff-only private reasons. Candidate timing uses current allowance and terminal withdrawal, original receipts stay frozen, and transaction/SQL guards fence races and preserve audit/outbox atomicity. P3 remains open; see P3_REGISTRATION_CHANGES.md. Owner full live-media verification and new CI are pending.

Registration-decision authoring checks: 442 portable tests and 222 real PostgreSQL 16.2 integration tests passed, including 44 new lifecycle/privacy/rollback/concurrency/grant cases. Metadata/schema and downgrade/reupgrade checks, repository lint/format/dependency checks and guarded-installer baseline/replay/drift checks passed. Owner PostgreSQL 17/full live-media verification and new CI remain pending; P3 is not complete.


## P3-004 CSV registration import - 28 November 2026

Registration decisions e7fae39 are accepted on owner evidence: 842 full local tests and green Foundation gate #16, run 46107461594 (9m 43s), all four jobs green. Added bounded raw UTF-8 CSV preview and atomic registration commit for existing candidate accounts, with safe row diagnostics and original receipt/effective-state distinction. JSON and CSV reuse shared planning/persistence; original snapshots, audit actions and schema/grants remain unchanged at 0016. Owner full verification/new CI for this source are pending. P3 remains open; see P3_REGISTRATION_CSV.md.

CSV authoring evidence: 473 portable tests and 251 distinct real PostgreSQL 16.2 integration tests passed across disjoint 130/121-case runs, including all 22 CSV cases. Lint/format/dependency and guarded installer checks passed. Schema/grants remain unchanged at 0016; owner PostgreSQL 17/full live-media verification and new CI are pending.


## P3-004 sitting replacement - 28 November 2026

CSV baseline 9c638bf is accepted on owner evidence: 895 strict local tests and Foundation gate #17, run 46113506495 (9m 33s), all four jobs green. Added atomic pre-opening sitting replacement: exact publication/title/policy retained, original cancelled, immutable link persisted with audit/outbox and SQL/tenant guards. No registration or allowance is silently copied; explicit new registration is required. Migration 0017 extends readiness/runtime grants. Owner full live-media verification and new CI remain pending. P3 remains open; see P3_RESCHEDULING.md.

Rescheduling authoring evidence: 484 portable tests and 288 distinct real PostgreSQL 16.2 integration tests passed across disjoint 169/119-case runs, including all 37 new replacement cases. Migration/metadata, SQL guards, tenant/worker separation, transaction rollback/concurrency, repository lint/format/dependency and guarded-installer checks passed. Owner PostgreSQL 17/full live-media verification and new CI remain pending; P3 is not complete.


## P3-004 candidate invitation inbox - 28 November 2026

Rescheduling 51d35c5 is accepted on owner evidence: 943 strict local tests and Foundation gate #18, run 46121352839 (13m 43s), all four jobs green. Migration 0018 adds candidate-owned in-app invitation discovery and immutable audited acknowledgements, with current-state timing, tenant/SQL guards and no change to existing start eligibility. Acceptance remains optional for all registrations, is not an attempt start, and is not copied on rescheduling. Owner full gate/new CI are pending; external delivery and candidate/coordinator browser acceptance remain open. See P3_INVITATION_INBOX.md. P3 is not complete.

Invitation authoring evidence: 496 portable tests and 323 distinct real PostgreSQL 16.2 integration tests passed across disjoint 42- and 281-case runs, including all 35 new invitation cases. Coverage includes forced RLS and runtime/worker grants, immutable SQL guards, migration/metadata round trips, current authority, safe projections, rollback, retry and concurrent registration changes. Owner PostgreSQL 17/full live-media verification and new CI remain pending. P3 remains in progress.


## P3 candidate invitation browser journey - 28 November 2026

799c74c is accepted on owner evidence: 990 strict local tests, schema 0018 and green Foundation gate #19, run 46128839007 in 11m 39s, all four jobs green. This increment adds a permission-scoped candidate inbox, explicit server-time invitation detail, optional acknowledgement with uncertain-response recovery and historical/current-revision separation. Frontend 0.13.0 pins security patch Next.js 16.4.6. No application schema/grant changes. Owner browser/full/new-CI evidence remain pending; coordinator workflows, external delivery and final P3 acceptance remain open. See P3_CANDIDATE_BROWSER.md.

Authoring verification: 496 portable backend tests and all 35 real PostgreSQL invitation API tests passed. All 29 frontend tests, TypeScript checks, Prettier, production build, dependency pin checks and repository Ruff checks passed. npm audit reports zero vulnerabilities after the Next.js patch. All five actual candidate browser scenarios passed against the restricted API and disposable PostgreSQL 16.2, using authoring Chromium 158.0.8127.0; pinned Playwright Chromium download was blocked in this environment. SQL confirms exactly three acknowledgement receipts/events (one seeded plus two browser acknowledgements), with no duplicate on lost-response retry. The 390px focus issue was corrected without weakening assertions or increasing timeouts. Existing media authoring browser scenarios were not rerun here and remain part of owner/CI acceptance. Owner Windows/full live-media/all-browser/new-CI evidence remains pending. P3 is not complete.


## P3 coordinator assembly and new sitting browser workflow - 28 November 2026

1b3df29 is accepted on owner evidence: 990 strict backend tests, both full browser wrappers and green Foundation gate #20, all four jobs in 16m 2s. This increment adds coordinator-safe approved selection, ordered sections/coverage diagnostics, immutable draft revision/recovery, frozen public publication and explicit-offset scheduling with original-request retry. Frontend 0.14.0; schema/grants unchanged at 0018. Owner focused/full/all-browser/new-CI evidence is pending. External delivery and remaining registration/lifecycle screens remain open; P3 is not complete. See P3_COORDINATOR_BROWSER.md.

Authoring evidence: 496 portable backend tests and 47 real PostgreSQL draft-revision/sitting API tests passed. All 42 frontend tests, TypeScript checks, Prettier, production build, repository Ruff and dependency-pin checks passed; npm audit reports zero vulnerabilities. Three coordinator browser scenarios passed against the restricted API and disposable PostgreSQL 16.2 on authoring Chromium 158.0.8127.0, including lost responses for initial draft, revision, publication and sitting, stale second-tab retention/latest reload, explicit coverage/order, publication stability after a later revision, keyboard/390px layout and role/tenant boundaries. All five accepted candidate browser scenarios also passed after shared navigation changes. SQL confirms four immutable draft rows (two created/two revised), one publication and one sitting with matching audit counts and no duplicate on retries. The timezone accessible label was corrected, and the keyboard check waits for the ready control without weakening assertions or extending timeouts. Existing live-media authoring journeys were not rerun here; owner Windows/full live-media/all-browser and new CI remain required. P3 remains incomplete.


## P3 registration and pre-opening sitting management browser increment - 28 November 2026

654d270 is accepted on owner evidence: 990 strict backend tests, three full browser wrappers and Foundation gate #21, all four jobs green in 11m 36s. This increment adds staff sitting discovery, CSV preview/atomic import/replay, original and current registration views, accommodation/withdrawal decisions, acknowledgement/history inspection, cancellation and explicit replacement registration. Frontend 0.15.0; dependency pins, API, schema and grants remain unchanged at 0018. Owner focused/full/all-browser/new-CI evidence is pending. External invitation delivery, manual accessibility review and final P3 acceptance remain open. See P3_SITTING_BROWSER.md.

Authoring verification: 496 portable backend tests, 127 real PostgreSQL lifecycle API tests and all 54 frontend tests passed. TypeScript, Prettier, production build, Ruff and dependency-pin checks passed; npm audit found zero vulnerabilities. All 14 browser scenarios passed across the three restricted-API wrappers: six sitting management, three coordinator and five candidate scenarios. New coverage includes interrupted registration/sitting refreshes retaining unsaved proposals; SQL row and audit counts confirm retries create no duplicates. Authoring used disposable PostgreSQL 16.2 and Chromium 158.0.8127.0 via the optional executable override. Owner Windows verification, PostgreSQL 17 CI, full live-media/browser gates and actual new CI remain pending.


Publication hardening authoring evidence: 497 portable tests and 369 distinct real PostgreSQL 16.2 integration tests passed, including all 41 new provenance cases and a separate non-superuser/non-BYPASSRLS migration-owner publish/downgrade-refusal check. Migration/metadata, privacy, mutation/truncate, missing/disabled guard, worker separation, rollback, concurrency and repository static/dependency checks passed. Owner full live-media/browser and actual new CI remain pending; P3 stays open.


All three P3 browser wrappers passed in 78.99s against the updated restricted API/schema, covering 14 scenarios (six sitting management, three coordinator and five candidate). Fresh frontend installation passed all 54 tests and npm audit found zero vulnerabilities. Authoring used Chromium 158.0.8127.0 via the existing optional executable override. An initial local dependency-symlink setup failed before usable browser execution; it was stopped and replaced with a fresh checkout-local npm ci. No test assertions, retries or timeouts were weakened. Existing live-media authoring browser journeys were not rerun here; owner full gates and actual new CI remain required.


Archive authoring evidence: 498 portable tests, 168 real PostgreSQL 16.2 integration cases (all 39 new archive cases plus provenance/sitting/cancellation/replacement regressions), and 15 actual browser scenarios across three P3 wrappers passed. Narrow keyboard archive, lost committed-response retry, status-read failure, stale scheduling rejection, frozen publication/sitting recovery and SQL single-event counts passed. Owner application migration/grants, full live-media/browser and actual new CI remain pending.

Frontend 0.16.0 passed all 54 tests, TypeScript, Prettier and the final production build; npm audit reported zero vulnerabilities. Dependency pins/compatibility, accepted migration byte preservation and guarded-installer baseline/apply/idempotence/LF/drift checks passed. No configured application database was migrated, and no application runtime grants or business data were changed; database execution used disposable fixtures.


## P3 candidate readiness authoring evidence — 29 November 2026

498 portable and 62 real PostgreSQL invitation/sitting tests passed. Frontend 0.17.0 passed 54 tests, type/format/build, zero audit vulnerabilities, and all 16 P3 browser scenarios across the three restricted-API wrappers. New coverage exercises optional local reminders, actual offline/GET-failure recovery, clock independence, stale-detail acknowledgement gating, reset/403 privacy cleanup and narrow keyboard navigation; original acknowledgement SQL receipt/event counts stay three. Chromium 143.0.7499.0 via optional authoring override; pinned download was HTTP 403. Schema/API/grants/dependency pins remain unchanged; no application data or external effects were changed. Guarded-installer baseline/apply/idempotence/verify-before-install/exact-LF/drift-refusal checks passed; owner/full live-media/browser/new-CI acceptance remains pending; P3 remains open. See P3_CANDIDATE_READINESS.md.


## Vexen SMTP transport authoring evidence — 29 November 2026

**542 portable tests passed** in 15.98s, including **44 new transport cases** with actual loopback STARTTLS/implicit-TLS sessions, certificate/hostname denial, authentication and recipient refusal, pre/post-body disconnect and timeout, safe diagnostics, deterministic message bytes and no automatic retries. Repository Ruff lint/format, dependency pins and compatibility passed. No external Vexen connection, real email, new database/browser execution or application migration/grant operation occurred. Existing routes, audit worker, UI, schema and dependency pins are unchanged. Owner full live-media/browser/new-CI and later durable dispatch/recipient-confirmation/provider-sandbox gates remain pending.

## Institution-confirmed recipients authoring evidence — 29 November 2026

544 portable tests passed, plus 87 real PostgreSQL 16.2 cases covering all 44 new recipient-decision cases, invitation/access regressions and populated legacy upgrade; 38 additional audit/outbox integration cases passed. New coverage includes positive readiness, missing guards/grants, role/session/user/institution revocation before replay, immutable owner/runtime history, two concurrent retry patterns, atomic rollback at decision/audit/event/delivery stages, bounded address-free history and worker contact-access denial. Repository Ruff lint/format, dependency pins and installed-package compatibility passed. Accepted migrations 0001–0020 remain unchanged. No frontend/browser or actual SMTP execution is claimed for this increment; no configured application database, runtime grants or external messages were changed. Owner focused verification, application migration/runtime grants, full live-media/browser gates and actual new CI remain required; P3 stays open.

## Durable invitation dispatch authoring evidence — 29 November 2026

552 portable tests passed (13.89s). All 57 new real PostgreSQL dispatch cases passed in a clean run, plus 133 recipient/invitation/audit/outbox/database/legacy-upgrade regressions (167.20s): 190 focused database cases in total. End-to-end actual loopback STARTTLS exercises acceptance, permanent recipient refusal, lost final response and successful SMTP acceptance followed by database receipt/history failure. Separate function-only credentials, a non-superuser table/function owner, concurrency/fences, bounded retries, live suppression, immutable history, atomic intent/resolution rollback, no-send recovery, blocked uncertainty bypass and archive-preserved existing sittings passed. The final empty migration downgrade/re-upgrade and metadata check passed in a fresh process; populated downgrade refuses removal. No assertions, retry policy or timeouts were weakened to obtain these results.

Ruff lint/format (205 files), dependency pins/compatibility and diff checks passed. Guarded installer checks passed for accepted baseline, read-only mode, verify-before-install, exact payload/LF output, CRLF input, idempotence, atomic drift refusal and symlink escape refusal. Existing migrations 0001–0021, frontend, dependency locks and accepted SMTP adapter bytes are unchanged. No application database migration, application role/grant/credential update, actual Vexen connection or real external message occurred. Owner focused/application migration/runtime grants/full live-media/browser/new-CI acceptance, separately configured mail principal and authorized actual sandbox delivery remain pending. P3 remains open.

## Coordinator invitation email browser authoring evidence — 30 November 2026

552 portable tests passed (13.43s); 145 real PostgreSQL dispatch/list/recipient/invitation cases passed (291.30s), including nine new scoped-list checks. Frontend 0.18.0 passed all 70 tests, TypeScript, Prettier and the final production build; npm audit reported zero vulnerabilities. All four P3 restricted-API browser wrappers passed (99.52s), covering 21 scenarios: five new invitation-email, six sitting lifecycle, four coordinator and six candidate journeys. The final new five-scenario wrapper passed again after local validation/pagination tightening (23.51s), including a completed delayed old-tenant response and completed candidate-role loading. Exact SQL counts prove one logical confirm/queue/resolve despite response-loss retries, preserved revocation, two total dispatches and no candidate acknowledgement; browser actions never invoked SMTP.

Authoring used Debian Chromium headless shell 156.0.8078.108 through the existing executable override: the pinned Playwright download returned HTTP 403, and the full browser encountered the environment's Unix-socket restriction before scenarios ran. An initial sign-in locator was corrected to match its actual accessible arrow label; no assertions, retries or timeouts were weakened. The actual Vexen service was not contacted. Dependency pins/compatibility, Ruff and diff checks passed; guarded-installer baseline/read-only/verify-before-install/exact-payload/LF/CRLF/idempotence/drift/escape checks passed. Generated Next tooling files are not included in the installer. Prior migrations, SQL grants, SMTP adapter/worker and Python dependency locks remain unchanged. No configured application database, credentials, grant operation or external message was changed. Owner focused/full live-media/all-five-browser/new-CI and human UI/provider sandbox acceptance remain pending; P3 stays open.
