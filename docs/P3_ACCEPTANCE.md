# P3 consolidated acceptance record — 3 December 2026

Requirements: ASM-01, PUB-01, SCH-01, TEN-01, IAM-01, SEC-01, ACC-01, GOV-01.
Reviewed runtime baseline: **9aef32b**, frontend **0.19.0**, schema **0022_invitation_dispatch**.

**Decision: implementation and automated regression evidence accepted; P3 milestone closure is blocked on targeted human review.** The owner explicitly confirmed that stale/failed-request recovery, archive/cancellation warnings, keyboard navigation and narrow-screen/200% zoom have not been checked. Do not convert automated coverage or screenshots of other tasks into human passes. P3-001 through P3-004 are accepted within the fixed pilot; P3-005 remains in progress. P4 is not opened by this record.

This review changes documentation only. It runs no new application, database, browser, accessibility or mail operation, changes no grants/credentials, and authorizes no deployment. User-supplied evidence is distinguished from authoring/source inspection.

## Controlling exit gate and scope

MASTER_ROADMAP.md defines P3 as fixed assembly, blueprint checks, frozen publications, sittings, registration, accommodations and readiness views. Its gate requires coordinator publish/schedule, clear impossible-blueprint errors, and reproducible eligibility/policy snapshots. P3_EXIT_CHECKLIST.md additionally retains targeted human review and explicit external-email treatment. These exit criteria are preserved. The fixed pilot uses exact approved versions, a 30-minute base duration with recorded extra minutes, server-derived timing and immutable publications/sittings. This is not arbitrary policy configuration or automated/random assembly.

## Implementation and evidence matrix

| Area | Accepted implementation | Evidence and remaining boundary |
| --- | --- | --- |
| ASM-01 / P3-001, P3-002 | Ordered exact-version selections, count/coverage validation, immutable draft lineage, stale revision/replay recovery, coordinator assembly | Existing domain/API/PostgreSQL and coordinator browser regressions; accepted final full gate and CI below. Human error/recovery clarity remains pending. |
| PUB-01 / P3-003 | Frozen public content/media/policy, separate private exact-source provenance, SQL mutation/truncate guards, concurrent publication fencing, permanent exact-publication archive | acfe457 hardening, cc331be archive and final regressions. Existing sittings/receipts survive archive; new sittings/replacements are denied. Legacy snapshots are not rewritten or given invented provenance. Human archive-warning review remains pending. |
| SCH-01 / P3-004 | Exact-publication scheduling, JSON/CSV registration, allowance records/amendment/withdrawal, cancellation/replacement, current eligibility and historical receipts | Final PostgreSQL and sitting/coordinator browser gates. Replacement does not copy registration/allowance/acknowledgement. Normal owner scheduling/registration screens observed; terminal/stale workflow human checks remain pending. |
| SCH-01 candidate views | Own invitations, optional immutable acknowledgement, current server check/timezone/duration, local readiness observations and preparation reminders | Accepted readiness, duration wording and candidate browser scenarios. Owner screenshots show upcoming invitation, saved acknowledgement and browser setup response. No attempt starts or timer runs from acknowledgement/readiness. |
| SCH-01 external email | Institution offline recipient attestation, durable tenant-bound dispatch, isolated worker, suppression, bounded known-safe retry and uncertain-outcome review, coordinator status/history | 0021 recipient decisions, 0022 dispatch, 9107b11 browser workflow, local TLS/SMTP and real PostgreSQL regression evidence; one owner-authorized actual Vexen pilot accepted and received in the intended mailbox. This closes the bounded external-send pilot gap; it does not establish production activation or exactly-once/inbox delivery for all messages. |
| TEN-01 / IAM-01 / SEC-01 | Restricted principals and tenant/role checks, candidate-safe projections, no marking/provenance disclosure, HttpOnly cookie bootstrap, backend expiry/revocation and stale-tab binding | Final full gates; 37 focused identity tests; cookie/origin proxy tests and real browser reload/revocation/outage/stale-tab scenarios. Owner confirms refresh preserves sign-in and logout followed by refresh remains logged out; manual role/browser coverage was not enumerated. |
| ACC-01 | Automated keyboard/focus, narrow viewport and short-desktop coverage in existing journeys | Supporting automated evidence is accepted. Targeted human reading/keyboard/zoom/error review is explicitly not performed. Full browser/assistive-technology compatibility and WCAG conformance remain P6. |
| GOV-01 / P3-005 | Transactional audit/outbox, safe histories, full local/new-CI provenance and bounded release limitations | Automated gates complete. Final consolidated milestone acceptance waits for the human worksheet and defect disposition. |

## Latest owner evidence

| Gate | Result and provenance |
| --- | --- |
| Frontend focused | 88 Vitest tests; typecheck/format and production build passed with frontend 0.19.0. |
| Focused identity | 37 real PostgreSQL identity/tenancy tests passed in 97.26s. |
| Focused P3 browser | Four Python wrappers passed in 175.87s; wrappers launch multiple Playwright scenarios, not four individual clicks. |
| Full Windows/live-media backend | **1236 passed**, 3258.01s (54m18s), VERIFICATION=PASS; dependencies/pins/lint/format passed. Test storage/ClamAV healthy. Owner-provided terminal output. |
| Full Windows browser | **Five wrappers passed**, 266.48s (4m26s), BROWSER_GATE=PASS. Initial run stopped at npm discovery before browser journeys; temporary npm.cmd wrapper around the existing npm.EXE allowed the successful rerun. No source assertions were weakened. |
| Actual CI for runtime source | Foundation gate **#33**, commit **9aef32b**, [run 47103925423](https://github.com/m8826825669/assessment-platform/actions/runs/47103925423), screenshot: all four jobs green, **17m08s**; PostgreSQL 17/Python 3.11, 3.12, 3.13 and partial Windows/Python 3.12. Individual remote logs were not independently inspected by this review. |
| Manual session behavior | Owner confirms refresh keeps sign-in; explicit logout followed by refresh remains logged out, with login-screen screenshot. This is a bounded manual result, not completion of the P3 worksheet. |

Earlier acceptance checkpoints remain historical: 9107b11 / CI #31 (run 46342535526, 18m20s) and 75a7c26 / CI #32 (run 47060754664, rerun success 19m15s). The first #32 Python 3.12 failure occurred at storage/scanner startup before tests; its root cause is unconfirmed. It is not a repaired application defect claim.

## External pilot and operational boundary

Owner selected Vexen SMTP on port 587 with STARTTLS, institution-owned sender and a fixed HTTPS application origin. Staff confirmation records an offline identity/exact-account-address check, not technical proof of mailbox control. The owner provisioned a separate mail-worker role locally; secrets were never provided in chat/source. For one approved registered pilot candidate, the owner recorded confirmation, explicitly queued one intent, and invoked --once --send --limit 1 with temporary enablement. Output showed processed=1 and accepted=1; an inbox screenshot shows the intended generic invitation. Its link leads to sign-in; it neither acknowledges nor starts an exam. Candidate invitation/acknowledgement UI was separately observed locally; the public exam origin is not claimed deployed or tested end-to-end.

Finally delivery enablement returned to 0 and the SMTP-password environment variable was removed. No recurring worker, bulk send, production deployment or continuous-delivery activation is approved. SMTP acceptance is not universal inbox delivery; the inbox screenshot proves only this pilot. Message-ID is not exactly-once protection. Unknown post-DATA outcomes/receipt-write loss remain uncertain and require reviewed evidence, never blind automatic resend. Automated tests cover local TLS classification, suppression, lease/concurrent reservation, rollback and uncertain outcomes; no real-provider fault-injection or provider reconciliation SLA is claimed. Operational monitoring, retention, bounce/webhook handling, load and recovery drills remain later production work.

## Human closure blocker and next action

The authoritative worksheet is UI-01 through UI-13 in P3_EXIT_CHECKLIST.md. Owner screenshots support normal publication, scheduling, CSV registration, invitation/acknowledgement/readiness and email-pilot paths. They do not prove untouched error, archive, terminal-state, keyboard, zoom or assistive-technology paths. The owner's explicit statement on 3 December is that the requested remaining checks are not checked.

Run targeted human review using disposable synthetic fixtures, record pass/fail/blocked, actual browser/version, viewport/zoom, input/assistive method, reviewer/date, observations and defect IDs. Preserve existing assertions and cleanup. Failed/blocked checks remain visible until resolved or explicitly dispositioned with rationale; do not silently defer P3 checks to P6. Missing assistive-technology evidence must be stated, never inferred from a green browser suite. Once this worksheet is dispositioned, make the final P3 acceptance decision and update BACKLOG.json completed_milestones. No further runtime change is prescribed by this documentation review.

P4 entry then needs its own bounded design/tasks for attempt creation/start, saved answers, deadlines, reconnect/conflicts, submission receipts and interruption recovery. P5 owns evaluation/results; P6 owns production readiness/release approval. Neither is implied by accepted P3 source.
