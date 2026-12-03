# Historical P3 review notice

The 28 November findings below are preserved for provenance. Publication hardening/provenance, archiving, readiness and bounded external email are now implemented and accepted through **9aef32b**. See **P3_ACCEPTANCE.md** for the current matrix. P3 closure remains blocked on targeted human review explicitly not yet performed by the owner; do not treat this old review's proposed implementation tasks as new work.

# P3 acceptance review — 28 November 2026

Requirements: ASM-01, PUB-01, SCH-01, TEN-01, ACC-01 and GOV-01.
Reviewed source: 70e9664 (registration and sitting lifecycle browser workflows).
Decision: accept that bounded browser increment; retain P3 in progress. Do not enter P4 yet.

## Current addendum — 29 November 2026

The source findings below are historical observations against 70e9664. Publication immutability/private provenance was accepted at acfe457 (0019), archive lifecycle at cc331be (0020), and bounded candidate readiness at 00df91e (frontend 0.17.0). Findings 1–4 have accepted bounded implementation evidence. Owner readiness evidence: 1072 full Windows/live-media tests (1947.09s), four browser wrappers (201.73s), and Foundation gate #26 screenshot, all four jobs green in 14m 52s. No workflow run ID or individual logs supplied; no new runtime or manual UI test was executed by this addendum.

P3_EXIT_CHECKLIST.md is the current consolidated matrix and pending human-review worksheet. The owner selected Email as the first external invitation channel; P3_EMAIL_INVITATIONS_DESIGN.md defines a proposed contract and unresolved provider/recipient decisions. External delivery is not implemented, worksheet observations are not yet supplied, and P3 remains open. The “Next bounded increment” section below is historical; it does not supersede this checkpoint. Do not enter P4 or infer production acceptance from this review.

## Accepted evidence and provenance

- Owner Windows full gate: 990 tests passed, one non-failing Starlette deprecation warning, 2205.18 seconds. Dependency compatibility/pins, Ruff lint/format and schema comparison passed.
- Owner full browser gate: all four Python suite wrappers passed in 331.17 seconds, including the real media authoring journey and the short desktop sidebar regression.
- Owner focused sitting increment: 54 frontend tests, 496 portable backend tests, 127 lifecycle integration tests, three browser wrappers, TypeScript, formatting, production build and zero npm audit vulnerabilities.
- Owner screenshot: Foundation gate #22 for 70e9664; PostgreSQL 17 / Python 3.11, 3.12 and 3.13 plus partial Windows / Python 3.12 all green in 12m 44s. No workflow run ID or individual job logs were supplied; none are inferred.
- Schema is 0018_invitation_acceptances; frontend is 0.15.0. This review does not migrate an application database, refresh grants or change runtime behavior.
- The earlier fixture-login 401 did not recur in the focused rerun or final full gate. Its cause remains unknown; passing reruns are not a root-cause diagnosis. Authentication was not changed.

This review inspected the accepted source and existing tests. It did not execute a new database, browser, accessibility or production test run. Owner results above are explicitly separate from review-time evidence.

## Requirement and exit-gate mapping

| Area | Delivered and accepted scope | Remaining work before closure |
| --- | --- | --- |
| ASM-01 / P3-002 | Ordered exact-version selections, count and saved-taxonomy coverage diagnostics, immutable draft lineage, stale revision protection, recovery and coordinator browser flow | Carry accepted evidence into final P3 exit checklist; no random/automatic assembly claim |
| PUB-01 / P3-003 | Transactional publication, exact-version public snapshots, private source references, media object versions, revision/retirement serialization and historical replay | Publication database immutability hardening and explicit contract provenance; archive lifecycle is absent |
| SCH-01 / P3-004 | Exact-publication sittings, frozen timing/allowance, atomic JSON/CSV registrations, withdrawal/amendment, cancellation/replacement and candidate inbox/optional acknowledgement | Readiness scope and evidence; external invitation delivery remains explicitly open |
| ACC-01 / P3-005 | Tested keyboard/focus, narrow viewport and short desktop logout recovery in delivered journeys | Targeted manual review of coordinator/candidate P3 screens; full WCAG conformance remains a later P6 gate |
| GOV-01 / P3-005 | Full local and actual new-commit CI evidence for delivered increments | Consolidated P3 acceptance record and explicit treatment of every retained requirement |

## Source findings

### 1. Publication invariants need database hardening

`backend/alembic/versions/0010_exam_publications.py` enables forced RLS with SELECT/INSERT policies, and `backend/app/db/provisioning.py` grants only SELECT/INSERT to runtime. Those controls prohibit ordinary runtime updates/deletes. However, the accepted migration chain has no publication UPDATE/DELETE rejection trigger comparable to the immutable draft guard in 0013. An elevated migration owner can bypass RLS; runtime grants alone do not prove that owner-level history-rewrite attempts are rejected.

This is an invariant coverage gap, not evidence that an ordinary coordinator can bypass runtime permissions. Add a new forward migration and meaningful direct-SQL tests, with readiness detection for missing/disabled guards. Preserve accepted migration bytes and historical publication JSON. Examine destructive operations such as TRUNCATE explicitly; do not promise protection against an administrator deliberately disabling all controls.

### 2. Publication provenance falls short of the written contract

`docs/P3_EXAM_CONTRACT.md` explicitly requires selected version IDs and hashes. `app/exam_blueprint_api.py::publish_draft` freezes version IDs, public content/taxonomy and exact media key/version/digest/length. Its private grading entries contain only version_id and approval_event_id. The stored publication builder does not capture each question's content hash explicitly.

The exact immutable question-version reference is useful provenance; private keys are not leaking through the coordinator response. Do not restore the removed coordinator private-source SELECT policy to obtain more data. First define a safe provenance representation and compatible server-side population path. Preserve existing v1 publication bytes; do not silently backfill or invent original-publication hashes. P5 grading still needs authorized exact-source resolution or an independently restricted frozen grading representation.

### 3. Archive lifecycle is missing

The roadmap and P3 contract include archived exam versions. There is no archive API, decision record or browser action in the reviewed exam publication module. A sitting cancellation or replacement is a different operation. Define archive semantics before implementation: which future operations are blocked, how historical publication reads/retries behave, and how already scheduled sittings are preserved. Use append-only decisions and real concurrency/rollback/authority tests rather than rewriting publication JSON. These semantics are proposed acceptance work, not an already approved product policy change.

### 4. Timing eligibility is only part of readiness

`assessment_core/scheduling.py::start_readiness` and scheduling/invitation APIs derive current window, registration status, allowed duration and hypothetical deadline from server time. Candidate views display those values safely. They do not test browser capabilities, connectivity or candidate preparation; `P3_SITTINGS.md` explicitly disclaims device/media checks.

A bounded readiness follow-up should show current server-derived registration/timing facts, clear setup guidance, safe refresh/recovery and the limits of each check. Browser-local observations must not grant eligibility or reserve a start. Actual attempt creation, autosave, enforcement and deadline extensions remain P4. Do not add camera/microphone permissions when the fixed pilot has no such requirement.

### 5. External invitation delivery is not implemented

The in-app inbox and optional immutable acknowledgement are accepted. The outbox consumer remains local-only; it is not an email/SMS delivery service. Do not mark external delivery complete or silently remove it from existing follow-up records. Record a destination/provider and the required privacy, retry and idempotency contract before implementation. No messages or transport configuration are authorized by this review.

### 6. Current summaries lag the accepted increments

BACKLOG.json still describes coordinator/browser gates as pending or cites much older evidence. PROGRESS.md opens with a historical P2-007 pending status. Keep the chronological entries, but add a prominent current checkpoint and update P3 evidence so a new session does not mistake historical limitations for the current baseline.

## Next bounded increment

Select **PUB-01 publication immutability and provenance hardening**, within P3-003. This precedes archive/readiness work and P4 delivery. Its acceptance plan is:

1. Write the compatible invariant/provenance design against existing immutable version and approval records; keep coordinator private-source reads forbidden and published v1 bytes unchanged.
2. Add a new forward migration for publication mutation guards and any separately versioned provenance storage required by that design. Preserve old migrations and legacy rows; define safe behavior when old provenance is unavailable.
3. Extend metadata, restricted grants, readiness and safe audit contracts only where required. Do not broaden worker access or place keys/reasons in public payloads/events.
4. Test runtime/owner rewrite denial, missing/disabled guards, legacy preservation and migration round trip, exact provenance after edits/retirement, wrong tenant/role, publication retry/concurrency and audit/outbox rollback using real PostgreSQL.
5. Pass focused checks, full live-media backend and all browser gates, then actual new CI. Do not accept the implementation from unit or static review alone.

After that increment: resolve and implement archive semantics; close readiness and targeted manual UI review; resolve external invitation delivery; then consolidate the final P3 acceptance checklist. No milestone order, production release or consequential scoring policy is changed by this review.
