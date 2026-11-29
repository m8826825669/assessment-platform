# Candidate readiness and setup — bounded P3 increment

Requirements: SCH-01, ACC-01, TEN-01, GOV-01. Baseline cc331be; frontend 0.17.0. Schema stays 0020_publication_archives. No API, migration, runtime-grant, dependency-pin or external messaging change.

## Behavior

The candidate invitation detail includes the existing server-derived registration revision, opening/closing times with explicit fixed timezone, current allowance, last server check time and hypothetical start deadline where applicable. The existing GET remains the only source of eligibility facts. Device time, optional acknowledgement and local reminders cannot grant eligibility or reserve a start. Even an open invitation exposes no attempt/start action; delivery remains P4.

Readiness and setup separates three things:

- Institution response: the invitation GET succeeded at the server time shown above. This proves that request only, not continuous connectivity, future eligibility or bandwidth.
- Browser observation: an explicit button demonstrates interactive controls and reads navigator.onLine as a limited network hint. The observation is not a supported-browser certification and requires rechecking after a network change. It makes no HTTP request and reads no device identifier.
- Optional preparation reminders: readable controls/usual assistive technology, institution timing/allowance, power/connection/support contact. Reminders are local to the open view, never submitted or stored. They survive a same-registration/same-revision refresh, but reset on leaving/reopening, revision change, session/tenant switch or reload. There is no aggregate “passed” or “ready” badge.

A failed detail refresh retains the previous facts and marks them unconfirmed. A new acknowledgement is disabled until refresh succeeds; an original uncertain acknowledgement still uses its existing safe retry path. Access loss removes protected detail/setup state, and keyed session/tenant unmount discards late responses. Refresh may update allowance/state without starting a timer. Setup controls remain usable for cancelled, withdrawn or closed invitations, with the terminal status still shown.

No camera/microphone permissions, media playback/upload test, performance measurement or automatic assistive-technology compatibility claim is introduced. Candidates are directed to their institution for incorrect accommodations or timing. Full browser/device matrix, targeted manual UI review and WCAG conformance remain separate acceptance work.

## Verification and next gates

Authoring evidence: 498 portable backend tests passed (8.94s), 62 real PostgreSQL invitation/sitting cases passed (113.99s), all 54 frontend tests passed, and TypeScript, Prettier, the production build, Ruff and dependency-pin checks passed. npm audit reported zero vulnerabilities. All 16 P3 browser scenarios passed across the candidate, coordinator and sitting wrappers. The candidate scenario verifies keyboard interaction, 390px layout, offline hint and actual failed-GET recovery, stale acknowledgement disabling, a device clock set to 2040 while server timing stays authoritative, no setup writes/storage, reminder reset and 403 cleanup. Existing tenant/late-response and lost committed acknowledgement journeys remain covered. SQL confirms exactly the original three acknowledgement receipts/events; setup adds none. Authoring used PostgreSQL 16.2 and Chromium 143.0.7499.0 via the existing optional executable override because the pinned Playwright download returned HTTP 403. No browser retry, timeout or assertion was weakened. Owner pinned-browser, full live-media/all-browser and actual new CI remain required; no complete WCAG or device-compatibility claim is made. Guarded-installer baseline, apply, idempotence, verify-before-install refusal, exact-LF payload and atomic drift-refusal smoke checks passed. Database/browser execution uses random disposable fixtures and restricted API credentials; no configured application data, migration or runtime grant changes are performed.

Owner sequence: guarded installer --check, install, --verify; then the full live-media backend gate and full browser gate; inspect/stage the intended files; commit/push and require actual new CI. Do not apply another migration or refresh grants for this source-only increment. P3 remains in progress; external invitation transport/privacy/idempotency decisions and final P3 acceptance are still open.
