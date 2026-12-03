# Reload-safe browser sessions

Requirements: IAM-01, SEC-01, TEN-01; bounded frontend 0.19.0 over 75a7c26. Schema remains 0022.

Reload restores sign-in by revalidating the existing backend session, institutions and access. It selects the default permitted workspace; the current tab/view, tenant choice, unsaved forms and uncertain request IDs are not restored. Retain recovery IDs before reloading. Sign out revokes the current backend session. Backend expiry/revocation/user-active checks remain authoritative on every request. Default session lifetime remains one hour; reload does not extend it.

## Security and configuration

The browser receives no bearer token in login JSON or JavaScript storage. Next sets an HttpOnly SameSite=Strict cookie; HTTPS uses Secure, Path=/, no Domain and the __Host-assessment_session name. Loopback HTTP uses assessment_session_dev without Secure for local development only. Backend integrations may continue using the existing direct bearer API.

For public HTTPS access, set server-only ASSESSMENT_WEB_ORIGIN to the exact browser origin (for example https://exam.example.com), then restart Next. ASSESSMENT_API_ORIGIN stays the fixed private upstream. Missing/invalid public origin fails closed. Forwarded headers never establish origin trust. No configuration change is needed for localhost/127.0.0.1 development.

All proxy reads/writes require the custom request header; writes also require an exact Origin, and cross-site requests are denied. No browser Authorization/Cookie or upstream Set-Cookie is forwarded. A SHA-256 session marker binds in-memory requests to the current cookie; it is not accepted without the HttpOnly secret. Replaced-session tabs fail closed before backend access, preventing old forms from acting under a new account. Bootstrap omits the marker only for auth/me and returns a marker only after backend validation.

A session-check outage offers retry without deleting the cookie or silently signing in another account. Backend 401 clears the cookie. Explicit logout clears local state/cookie even if revocation is unavailable; an already copied credential could remain valid until backend expiry in that failure case. Other tabs clear private state on their next protected request; logout is not an instant cross-tab broadcast. Concurrent late logout/401 responses can require a fresh sign-in. No rolling refresh, persistent unsaved-form cache, SSO, production deployment or new credential provisioning is included.

## Verification and owner workflow

Installer --check validates all baseline/payload hashes before writing. Apply makes backups; --verify runs pinned frontend installation, typecheck, formatting, unit tests, build, existing identity integration tests and the four P3 real-browser wrappers using disposable PostgreSQL. On Windows npm.cmd is explicitly resolved and invoked through cmd.exe; no installer/Python PATH inference of a bare npm executable is required.

Owner: restart frontend, sign in, reload, verify sign-in remains, then sign out and reload to verify login is required. Repeat as candidate and staff. Review expiry/revocation and institution access with the full gate. Keep the existing full live-media/browser gate and actual new-commit CI; focused checks alone do not close P3. No application migration or runtime grants are required. SMTP remains disabled.

## Authoring evidence — 3 December 2026

Linux, Node 24.22.3, Python 3.12, disposable PostgreSQL 16.2 and Chromium headless shell 150 (Playwright 1.58.2): 88 Vitest tests, typecheck, formatting and production build passed. Existing identity/tenancy integration suite: 37 passed (43.64s), including session expiry, logout/revocation, disabled users and tenant permissions. Four restricted-API P3 browser wrappers: 4 passed (128.89s), running 25 Playwright scenarios (candidate 10, assembly 4, sitting management 6, invitation email 5). Browser evidence includes HttpOnly visibility, no returned bearer token, no browser storage, reload without another login, persisted acknowledgement, real backend revocation/logout, missing-header CSRF denial, session-check outage retry and stale-tab account replacement. A regression test covers Next's loopback URL normalization while retaining exact origin matching.

Installer checks on a clean accepted baseline: read-only preflight, drift rejection before mutation, exact installed bytes, repeat-install idempotence and rollback after a simulated write failure passed. Windows execution, PostgreSQL 17, the authoring live-media browser wrapper and actual new CI were not run here; owner full verification remains required. The initial environment lacked a working browser binary; these successful runs used the separately provisioned test browser, without altering project dependencies or application configuration.
