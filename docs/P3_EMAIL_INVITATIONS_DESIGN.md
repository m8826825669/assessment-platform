# External email invitations — design for review

29 November 2026. Requirements SCH-01, TEN-01, IAM-01, SEC-01, GOV-01.
Current accepted source: c64b20a, durable dispatch and isolated delivery worker, Foundation gate #30 (18m 41s), owner 1227 full tests/four browsers, schema 0022/runtime grants. Owner selected Vexen Mail SMTP mail.vexenlabs.com:587 STARTTLS, sender support@vexenlabs.com and https://exam.vexenlabs.com; institution staff attest offline identity/address checks. This is not technical mailbox verification. P3_INVITATION_EMAIL_BROWSER.md defines the prepared coordinator UI and safe collection, pending local/browser/new-CI acceptance. Actual Vexen connection, sandbox recipient/send authorization and operational activation remain separate; SMTP stays disabled during source acceptance.

## Current boundary

The existing audit_receipt_v1 worker records a local database receipt. Its delivered status means that local handler completed, not that any candidate email was sent. Existing worker grants do not authorize reading account emails or exam content. Do not repurpose historical audit events as email jobs, replay all historical registrations into mail, or broaden the generic audit consumer's effect. In-app invitation and optional acknowledgement remain the authoritative candidate workflow.

User.email currently records a normalized unique address; there is no verified-email field in the current identity model. Existing addresses must not be described as verified or automatically treated as confirmed notification destinations. The selected institution-attestation policy has its own immutable record/API; existing addresses are not automatically confirmed. Its accepted evidence is required before dispatch integration. No passwordless login/account-creation link is implied.

## First delivery increment (prepared; acceptance pending)

An authorized coordinator/admin may explicitly request one invitation notice for a current active registration, before sitting close. Recheck current tenant/actor/session, candidate membership/account, registration status and cancellation under the institution lock. Use explicit request identity with unchanged-payload replay and conflict on changed reuse. A queued intent, safe audit action and versioned dispatch event must commit atomically; never send while holding that business transaction. Automatic bulk backfill, reminders, provider failover and unrestricted resend are out of scope for the first delivery increment.

Use a separate email delivery path and narrowly scoped delivery principal, with tenant-bound authorization and allowlisted destination lookup only. Do not grant the current generic worker broad user-table or private question/provenance access. Destination and provider secrets stay outside safe audit snapshots, generic outbox payloads and diagnostics. Store only necessary protected dispatch metadata; define retention and operator access before implementation. The same dispatch ID must bind tenant, registration/revision, approved recipient identity and template version; changing recipient or template requires a new explicitly authorized intent.

## Content and destination

Use a fixed generic subject and plain-text body inviting the candidate to sign in and review their current invitations. Include only a configured HTTPS application origin/path, never a request Host/forwarded header or user-supplied redirect. Do not include exam questions, titles/times likely to become stale, scoring keys, provenance hashes, accommodations/private reasons, bearer/session tokens or credentials. Signing in still requires the normal identity flow; no email action acknowledges a registration, starts an attempt or grants access.

One recipient per message; no CC/BCC candidate lists. Provider/sender-domain ownership, authenticated transport and sandbox test destination must be resolved before a transport adapter is enabled. Address changes must not silently retarget an existing intent: suppress and require a new authorized request. Recheck current membership/account/registration/cancellation/close before each dispatch attempt; suppress stale or ineligible work. Archiving the publication alone does not cancel an existing sitting's invitation. A change after the final eligibility check can race a network send; generic mail must direct users to current server state, and no claim of atomic email cancellation is made.

## Retry and uncertainty

Keep provider acceptance, actual delivery, bounce and candidate acknowledgement separate. Record provider acceptance only after the adapter's confirmed response; it is not inbox delivery or acknowledgement. Use an immutable dispatch key supported by the chosen provider where available, with the same key/content/recipient on retry. Provider webhook authentication and replay controls require their own tests if webhooks are later added.

Ordinary SMTP has no universal idempotency receipt: a disconnect after DATA acceptance can leave an unknown outcome. A stable Message-ID is useful correlation, not a duplicate-prevention guarantee. For an adapter without a reliable reconciliation/idempotency mechanism, park unknown outcomes for reviewed reconciliation rather than blindly sending again. Do not claim exactly-once mail delivery. Provider idempotency retention/expiry must bound automatic retries; an expired key is not permission for a new send.

Use durable fenced leases and bounded backoff for classified retryable failures, terminal failures for confirmed permanent rejection, and an explicit uncertain state. Handle acceptance followed by local receipt-write failure as uncertain until reconciled, not as unsent. Define retry count/lease bounds with the chosen adapter, not by copying audit receipt defaults. Requeue/resend requires current authority, safe audit, immutable attempt history and documented duplicate risk. Acknowledgement remains optional and cannot be inferred from provider delivery.

## Acceptance before enabling real delivery

- Real PostgreSQL tenant/role/grant separation; unverified/unapproved destination denial; wrong-recipient and changed-address handling.
- Atomic intent/audit/outbox rollback, duplicate requests, payload conflict and concurrent authority/registration changes.
- Adapter sandbox: rejection before acceptance, confirmed acceptance, disconnect after acceptance, duplicate/retried dispatch key, key expiry and reconciliation; exactly defined status labels.
- Worker crash after provider acceptance and before DB receipt; lease expiry and competing workers; no automatic duplicate on unknown outcome.
- Suppression for cancelled/withdrawn/closed/inactive membership; preservation of existing-sitting behavior after publication archive.
- Candidate-safe content, trusted-origin link, no secrets/addresses/private reasons in audit/logs, no cross-tenant message or arbitrary redirect.
- Coordinator UI for pending/accepted/failed/uncertain/suppressed states and an explicit distinction from candidate acknowledgement.
- Owner full local/browser gates and actual new CI; real-send sandbox authorization and approved test recipient before any external message.

## Decisions needed next

1. Transport selected by owner: Vexen Mail SMTP, mail.vexenlabs.com:587 STARTTLS. Define its concrete reconciliation/operator policy; SMTP Message-ID alone cannot prevent duplicates.
2. Institution-owned sender/domain and fixed HTTPS application origin; no production deployment is implied.
3. How recipients are confirmed before first send, and how changes/revocation are governed.
4. Provider-specific retry/reconciliation contract, retention and narrowly scoped operator recovery.

Implement only after these choices produce a concrete adapter and recipient policy. External email remains open in P3; this design and the channel choice do not close it.


Protocol reference for the SMTP duplicate/uncertain-outcome risk: RFC 5321 sections 4.5.3.2.6 and 6.1, https://www.rfc-editor.org/rfc/rfc5321.html . Parking/reconciliation is the proposed application policy, not a claim that SMTP itself provides dispatch idempotency.
