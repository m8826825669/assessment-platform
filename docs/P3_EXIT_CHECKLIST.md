# Current P3 exit status — 3 December 2026

Runtime source **9aef32b** has passed owner full backend/live-media, all five browser wrappers and actual CI #33. The controlled external email pilot was accepted and the intended inbox receipt observed; delivery was disabled afterward. See **P3_ACCEPTANCE.md** for the consolidated requirement/evidence matrix and operational limits. This supersedes the historical implementation/email pending statements below. It does not supersede the human-review closure rule.

**Human worksheet remains open.** Owner confirms sign-in survives refresh and explicit logout survives refresh, but explicitly reports that the requested remaining recovery/warning/keyboard/narrow-screen/200% zoom checks are not checked. None of UI-01..UI-13 is automatically marked passed by the latest automated suite. Screenshots support normal publish/schedule/register/invitation/acknowledgement/readiness paths; complete the observation fields for each row, including unobserved portions. Manual coverage by role/browser/version/zoom/assistive technology has not been enumerated. P3 remains in progress and P4 entry remains blocked.

Use the synthetic-fixture review procedure below. For this Windows NVM installation npm.EXE exists while npm.cmd does not; run these review commands inside the same temporary npm.cmd compatibility wrapper used for the successful browser gate. Keep the normal frontend stopped and the dedicated media/scanner services available when reviewing the authoring wrapper. Add scripts/verify_invitation_mail_browser.py for the coordinator confirmation/queue/status UI; actual sending is not part of the human UI review. No account passwords, raw CSV or mail credentials should be included in observations. The wrapper is temporary shell setup, not a committed source/dependency change.

## Historical worksheet and procedure — 29 November 2026

# P3 exit checkpoint and manual review worksheet

29 November 2026. Requirements ASM-01, PUB-01, SCH-01, TEN-01, ACC-01, GOV-01.
Reviewed baseline: 00df91e. Decision: accepted readiness increment; P3 remains in progress. P4 entry and production release are not approved by this document.

## Accepted evidence

| Evidence | Source and result |
| --- | --- |
| Owner full Windows/live-media gate | 1072 passed, 1947.09s; dependencies/pins/lint/format passed |
| Owner full browser gate | Four Python suite wrappers passed, 201.73s |
| Owner focused readiness | 54 frontend, 498 portable, 62 PostgreSQL tests and three P3 browser wrappers; type/format/build/audit passed |
| Actual new CI | Owner screenshot Foundation gate #26, 00df91e, all four jobs successful in 14m 52s; no run ID or individual logs supplied |
| Schema/frontend | 0020_publication_archives / 0.17.0; readiness changed no migrations or runtime grants |

This documentation checkpoint executes no new application, PostgreSQL, browser or manual accessibility test. Earlier test results remain attributed to their actual source. Browser wrappers launch multiple scenarios; four wrappers does not mean four individual browser actions. Green automated checks do not complete the manual worksheet below.

## Requirement status

| Requirement | Accepted implementation/evidence | Exit treatment |
| --- | --- | --- |
| ASM-01 | Exact ordered selections, coverage diagnostics, immutable revisions, stale-edit/retry/recovery; coordinator browser journey | Carry into final sign-off; no automatic/random assembly claim |
| PUB-01 | Frozen public snapshots and private exact-source provenance, SQL mutation/truncate guards, transaction/concurrency tests; permanent exact-publication archive | Accepted increments acfe457/cc331be; archived publications preserve existing sittings, registrations and original receipts |
| SCH-01 | Publication-bound sittings, allowances, registration JSON/CSV, withdrawal/amendment, cancellation/replacement; candidate inbox/acknowledgement and setup/readiness | External email delivery design/implementation and acceptance remain open |
| TEN-01 / IAM-01 | Restricted runtime/worker, scoped role/tenant checks, candidate-only projection and late-response cleanup | Retain accepted security evidence; no new permission grants in this review |
| ACC-01 | Automated keyboard/focus, 390px layout, short desktop sidebar, server-refresh error recovery | Targeted human P3 review pending; full compatibility/WCAG conformance remains P6 |
| GOV-01 | Full local/new-CI evidence through #26, source and limitations recorded | Final P3 decision pending manual review and email-delivery treatment |

## Human review procedure

Use only the existing disposable browser fixtures with their synthetic accounts, never application candidates. The existing helpers create random test databases/restricted roles and remove them after completion; they do not migrate the configured application database. Do not start the development API against real business data for this worksheet. Keep the previously verified frontend dependencies/browser installed and port 14173 free.

From backend in the Windows desktop PowerShell session, review one suite at a time with the Playwright Inspector. PWDEBUG opens interactive inspection; step/pause around the screens in the worksheet, then resume and let the wrapper finish cleanup. Do not edit tests, locators, retries or assertions to make a result pass. Debug runs are separate from the strict verification gate. Inspector/background windows and local desktop availability must be recorded; a timed-out or interrupted review is blocked, not passed.

```powershell
$env:ASSESSMENT_ALLOW_TEST_DATABASE_CREATION = "1"
$previousPwdebug = $env:PWDEBUG
try {
    $env:PWDEBUG = "1"
    python ..\scripts\verify_coordinator_browser.py
    if ($LASTEXITCODE -ne 0) { throw "Coordinator review run failed" }
    python ..\scripts\verify_sitting_browser.py
    if ($LASTEXITCODE -ne 0) { throw "Sitting review run failed" }
    python ..\scripts\verify_candidate_browser.py
    if ($LASTEXITCODE -ne 0) { throw "Candidate review run failed" }
} finally {
    if ($null -eq $previousPwdebug) {
        Remove-Item Env:PWDEBUG -ErrorAction SilentlyContinue
    } else {
        $env:PWDEBUG = $previousPwdebug
    }
}
```

Playwright reference: https://playwright.dev/docs/debug and https://playwright.dev/docs/test-cli . The wrappers preserve PWDEBUG for their Node subprocess. This procedure has been source-reviewed, not interactively executed by this documentation increment. Review sessions should retain only synthetic data; do not share tokens/passwords, raw CSV contents or private marking material.

For each row record pass/fail/blocked, actual browser/version, viewport/zoom, keyboard or assistive technology used, date/reviewer, observed result and defect reference. Every row starts pending. Inspect reading/interaction quality yourself; an automated assertion is supporting evidence, not the human observation.

| ID | Screen/task | Human observation required | Result |
| --- | --- | --- | --- |
| UI-01 | Coordinator assembly and validation | Labels and correction messages understandable; section/order and exact revision visible; keyboard reaches controls | Pending |
| UI-02 | Stale draft and uncertain save/publication | Unsaved proposal retained, error focus visible, original retry clear, no false success | Pending |
| UI-03 | Publication/archive | Frozen state distinct from draft; permanent archive warning explains existing candidates remain unaffected | Pending |
| UI-04 | Scheduling | Opening/close/offset and allowance understandable; archived source cannot schedule; old sitting can be recovered | Pending |
| UI-05 | CSV registration | Preview diagnostics avoid private cells; commit distinct from preview; original receipt distinct from effective state | Pending |
| UI-06 | Accommodation/withdrawal | Current revision/allowance and terminal decision clear; stale proposal preserved for refresh | Pending |
| UI-07 | Cancellation/replacement | Permanent decision clear; replacement requires explicit registration; no implied transfer of allowances | Pending |
| UI-08 | Candidate invitation | Candidate sees own timing/allowance, fixed timezone and server check; no keys, private staff reasons or start control | Pending |
| UI-09 | Optional acknowledgement | Receipt is historical; uncertain-response retry clear; acknowledgement never described as start | Pending |
| UI-10 | Candidate readiness | Network hint limits and optional reminders understandable; no misleading aggregate ready badge | Pending |
| UI-11 | Offline/refresh/access loss | Old facts explicitly unconfirmed, new acknowledgement disabled until refresh; role/session/tenant loss clears protected state | Pending |
| UI-12 | Narrow/short desktop and zoom | 390px and short desktop controls remain readable/reachable; at 200% browser zoom no hidden critical actions or overlapping labels | Pending |
| UI-13 | Keyboard/focus | Visible focus and sensible tab order; no trap; errors/receipts read in sensible order with available assistive technology | Pending |

Screen-reader coverage not performed must be recorded as pending/blocked; no full accessibility conformance claim follows from this worksheet. Additional manual actions may change disposable fixture counts; record the deviation and rerun the unchanged strict suite for regression evidence. Resume normal completion so cleanup runs; if interrupted, report the wrapper error and identify any leftover randomly generated fixture resources before targeted cleanup. Do not drop databases manually or run cleanup against the application database. Report human observations in chat or separate review notes so the next evidence update can record them without overwriting unrelated edits.

## Closure rule

P3 remains open until human-review results/defects are recorded, external email delivery is implemented and accepted or its requirement treatment is explicitly approved and recorded, and the consolidated requirement checklist receives a final decision. Provider/channel selection alone is not external-delivery acceptance. Do not silently move email delivery to P7. P4 attempts, autosave/deadline enforcement and P5 scoring remain future implementation; P6 controls production release.
