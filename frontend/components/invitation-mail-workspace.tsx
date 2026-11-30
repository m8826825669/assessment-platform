"use client";
import { FormEvent, useEffect, useRef, useState } from "react";
import { ApiError, request } from "../lib/api";
import { Sitting, requireId } from "../lib/exams";
import {
  Registration,
  RegistrationStatus,
  Cancellation,
} from "../lib/sittings";
import {
  MailFormError,
  RecipientDecision,
  RecipientState,
  Dispatch,
  MailEvent,
  MailPage,
  MailOperation,
  mailStatus,
  mailEvent,
  exactMailbox,
  bindingExists,
} from "../lib/invitation-mail";

export default function InvitationMailWorkspace({
  tenant,
  token,
  onDirtyChange,
  onSessionExpired,
}: {
  tenant: string;
  token: string;
  onDirtyChange: (value: boolean) => void;
  onSessionExpired: () => void;
}) {
  const [sittings, setSittings] = useState<Sitting[]>([]),
    [sittingOffset, setSittingOffset] = useState(0);
  const [sitting, setSitting] = useState<Sitting | null>(null),
    [registrations, setRegistrations] = useState<Registration[]>([]),
    [regOffset, setRegOffset] = useState(0);
  const [chosen, setChosen] = useState<Registration | null>(null),
    [registration, setRegistration] = useState<RegistrationStatus | null>(null),
    [cancelled, setCancelled] = useState(false);
  const [recipient, setRecipient] = useState<RecipientState | null>(null),
    [recipientHistory, setRecipientHistory] =
      useState<MailPage<RecipientDecision> | null>(null);
  const [dispatches, setDispatches] = useState<MailPage<Dispatch> | null>(null),
    [dispatch, setDispatch] = useState<Dispatch | null>(null),
    [history, setHistory] = useState<MailPage<MailEvent> | null>(null);
  const [email, setEmail] = useState(""),
    [offline, setOffline] = useState(false),
    [queueConsent, setQueueConsent] = useState(false);
  const [outcome, setOutcome] = useState("accepted"),
    [evidence, setEvidence] = useState(false),
    [recovery, setRecovery] = useState("");
  const [pending, setPending] = useState<MailOperation | null>(null),
    [saved, setSaved] = useState<{ kind: string; identity: string } | null>(
      null,
    );
  const [busy, setBusy] = useState(false),
    [fresh, setFresh] = useState(false),
    [error, setError] = useState<Error | null>(null);
  const active = useRef(true),
    mutex = useRef(false),
    errorRef = useRef<HTMLDivElement>(null);
  const expired = useRef(onSessionExpired);
  expired.current = onSessionExpired;
  const dirty = !!email || offline || queueConsent || evidence || !!pending;
  const base = `tenants/${tenant}`;
  useEffect(() => {
    onDirtyChange(dirty);
  }, [dirty, onDirtyChange]);
  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
      onDirtyChange(false);
    };
  }, [onDirtyChange]);
  useEffect(() => {
    if (error) errorRef.current?.focus();
  }, [error]);
  function clearCandidate() {
    setChosen(null);
    setRegistration(null);
    setRecipient(null);
    setRecipientHistory(null);
    setDispatches(null);
    setDispatch(null);
    setHistory(null);
    setEmail("");
    setOffline(false);
    setQueueConsent(false);
    setEvidence(false);
    setPending(null);
    setSaved(null);
    setRecovery("");
    setFresh(false);
  }
  function leave() {
    return (
      !dirty ||
      window.confirm(
        "Discard this local email form or retry proposal? Keep the recovery ID first. Saved server records will remain; this does not cancel a queued notice.",
      )
    );
  }
  async function run(work: () => Promise<void>) {
    if (mutex.current) return;
    mutex.current = true;
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (problem) {
      if (!active.current) return;
      if (!(problem instanceof MailFormError)) setFresh(false);
      if (problem instanceof ApiError && problem.status === 401) {
        expired.current();
        return;
      }
      if (problem instanceof ApiError && problem.status === 403) {
        clearCandidate();
        setSitting(null);
        setRegistrations([]);
        setSittings([]);
      }
      if (problem instanceof ApiError && problem.status === 404)
        clearCandidate();
      setError(
        problem instanceof ApiError || problem instanceof MailFormError
          ? problem
          : new Error(
              "Connection or response interrupted. Retain the recovery ID and retry the same request, or refresh server records. Displayed facts are unconfirmed.",
            ),
      );
    } finally {
      mutex.current = false;
      if (active.current) setBusy(false);
    }
  }
  async function optional<T>(path: string) {
    try {
      return await request<T>(path, token);
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) return null;
      throw e;
    }
  }
  async function loadSittings(offset = 0) {
    const values = await request<Sitting[]>(
      `${base}/exam-sittings?offset=${offset}&limit=10`,
      token,
    );
    if (active.current) {
      setSittings(values);
      setSittingOffset(offset);
    }
  }
  useEffect(() => {
    void run(() => loadSittings());
  }, []);
  function changeSittingsPage(offset: number) {
    if (!leave()) return;
    clearCandidate();
    setSitting(null);
    setRegistrations([]);
    void run(() => loadSittings(offset));
  }
  async function loadSitting(id: string, offset = 0) {
    const [value, rows] = await Promise.all([
      request<Sitting>(`${base}/exam-sittings/${id}`, token),
      request<Registration[]>(
        `${base}/exam-sittings/${id}/registrations?offset=${offset}&limit=10`,
        token,
      ),
    ]);
    if (active.current) {
      setSitting(value);
      setRegistrations(rows);
      setRegOffset(offset);
    }
  }
  async function loadCandidate(
    row: Registration,
    dispatchOffset = 0,
    recipientOffset = 0,
    identity: string | null = null,
    eventOffset = 0,
  ) {
    setFresh(false);
    const contact = `${base}/exam-email-recipients/${row.candidate_user_id}`;
    const [reg, confirmation, decisions, jobs, cancellation] =
      await Promise.all([
        request<RegistrationStatus>(
          `${base}/exam-sittings/${row.sitting_id}/registrations/${row.id}/status`,
          token,
        ),
        request<RecipientState>(contact, token),
        request<MailPage<RecipientDecision>>(
          `${contact}/history?offset=${recipientOffset}&limit=10`,
          token,
        ),
        request<MailPage<Dispatch>>(
          `${base}/invitation-dispatches?registration_id=${row.id}&offset=${dispatchOffset}&limit=10`,
          token,
        ),
        optional<Cancellation>(
          `${base}/exam-sittings/${row.sitting_id}/cancellation`,
        ),
      ]);
    let selected: Dispatch | null = null,
      events: MailPage<MailEvent> | null = null;
    if (identity) {
      [selected, events] = await Promise.all([
        request<Dispatch>(
          `${base}/invitation-dispatches/${requireId(identity)}`,
          token,
        ),
        request<MailPage<MailEvent>>(
          `${base}/invitation-dispatches/${identity}/history?offset=${eventOffset}&limit=10`,
          token,
        ),
      ]);
      if (selected.registration_id !== row.id)
        throw new MailFormError("Select the dispatch registration first.");
    }
    if (!active.current) return;
    setChosen(row);
    setRegistration(reg);
    setRecipient(confirmation);
    setRecipientHistory(decisions);
    setDispatches(jobs);
    setCancelled(!!cancellation);
    setDispatch(selected);
    setHistory(events);
    setEvidence(false);
    setQueueConsent(false);
    setFresh(true);
  }
  function refresh() {
    void run(async () => {
      if (chosen)
        await loadCandidate(
          chosen,
          dispatches?.offset ?? 0,
          recipientHistory?.offset ?? 0,
          dispatch?.id ?? null,
          history?.offset ?? 0,
        );
      else if (sitting) await loadSitting(sitting.id, regOffset);
      else await loadSittings(sittingOffset);
    });
  }
  async function execute(op: MailOperation) {
    setPending(op);
    let result: RecipientDecision | Dispatch;
    try {
      result = await request(op.path, token, {
        method: op.method,
        body: op.body,
      });
    } catch (problem) {
      if (active.current && problem instanceof ApiError && problem.status < 500)
        setPending(null);
      throw problem;
    }
    if (!active.current) return;
    setPending(null);
    setSaved({ kind: op.kind, identity: op.identity });
    setEmail("");
    setOffline(false);
    setEvidence(false);
    setQueueConsent(false);
    if (chosen)
      await loadCandidate(
        chosen,
        0,
        0,
        op.kind === "queue" || op.kind === "resolve"
          ? (result as Dispatch).id
          : (dispatch?.id ?? null),
      );
  }
  function decide(action: "confirm" | "revoke", event?: FormEvent) {
    event?.preventDefault();
    if (
      !chosen ||
      !recipient ||
      !fresh ||
      pending ||
      (action === "confirm" && !offline)
    )
      return;
    if (
      action === "revoke" &&
      !window.confirm(
        "Revoke this institution's confirmation? This preserves history and does not recall any email already sent.",
      )
    )
      return;
    void run(async () => {
      const identity = crypto.randomUUID();
      const body =
        action === "confirm"
          ? {
              action,
              expected_revision: recipient.revision,
              email: exactMailbox(email),
              confirmation_basis: "institution_offline_check",
            }
          : { action, expected_revision: recipient.revision };
      await execute({
        kind: action,
        identity,
        path: `${base}/exam-email-recipients/${chosen.candidate_user_id}/decisions/${identity}`,
        method: "PUT",
        body: JSON.stringify(body),
      });
    });
  }
  function queue(event: FormEvent) {
    event.preventDefault();
    if (
      !chosen ||
      !registration ||
      !recipient?.confirmation ||
      !fresh ||
      pending ||
      !queueConsent
    )
      return;
    const identity = crypto.randomUUID();
    void run(() =>
      execute({
        kind: "queue",
        identity,
        path: `${base}/invitation-dispatches/${identity}`,
        method: "PUT",
        body: JSON.stringify({
          registration_id: chosen.id,
          registration_revision: registration.revision,
          confirmation_id: recipient.confirmation!.id,
        }),
      }),
    );
  }
  function resolve(event: FormEvent) {
    event.preventDefault();
    if (!dispatch || !fresh || pending || !evidence) return;
    void run(() =>
      execute({
        kind: "resolve",
        identity: dispatch.id,
        path: `${base}/invitation-dispatches/${dispatch.id}/resolve`,
        method: "POST",
        body: JSON.stringify({
          expected_sequence: dispatch.sequence,
          outcome,
          basis: "provider_evidence_reviewed",
        }),
      }),
    );
  }
  const locked = busy || !!pending;
  return (
    <section className="mail-workspace" aria-busy={busy}>
      <div className="section-heading">
        <div>
          <p className="eyebrow">Coordinator · invitation notices</p>
          <h1>Invitation email</h1>
        </div>
        <button className="secondary" disabled={busy} onClick={refresh}>
          Refresh email records
        </button>
      </div>
      <p>
        Staff confirmation records an offline identity/address check, not proof
        of mailbox access. Queuing records an intent; a separately enabled
        worker may send it later. Email does not acknowledge an invitation or
        start an exam.
      </p>
      {error && (
        <div
          role="alert"
          aria-label="Invitation email error"
          tabIndex={-1}
          ref={errorRef}
          className="notice error"
        >
          <p>{error.message}</p>
          {error instanceof ApiError && error.requestId && (
            <p className="reference">Request ID: {error.requestId}</p>
          )}
        </div>
      )}
      {chosen && !fresh && (
        <p role="status" className="notice">
          Displayed email records are unconfirmed. Refresh successfully before a
          new confirmation, queue request or resolution.
        </p>
      )}
      {saved && (
        <div
          role="status"
          aria-label="Email request receipt"
          className="notice success"
        >
          <p>
            Server acknowledged the {saved.kind} request. Current confirmation
            and delivery status are checked separately.
          </p>
          <p className="reference">Recovery ID: {saved.identity}</p>
        </div>
      )}
      {pending && (
        <div
          className="notice"
          role="status"
          aria-label="Unconfirmed email request"
        >
          <p>
            The {pending.kind} response is unconfirmed. Retry the frozen
            request; do not create a new key to bypass it.
          </p>
          <p className="reference">Recovery ID: {pending.identity}</p>
          <button
            disabled={busy}
            onClick={() => void run(() => execute(pending))}
          >
            Retry same email request
          </button>
          <button
            className="quiet"
            disabled={busy}
            onClick={() => {
              if (leave()) {
                setPending(null);
                setEmail("");
                setOffline(false);
                setEvidence(false);
                setQueueConsent(false);
                setFresh(false);
              }
            }}
          >
            Discard local email proposal
          </button>
        </div>
      )}
      <section className="panel">
        <h2>Select a registration</h2>
        <fieldset disabled={locked}>
          <label htmlFor="mail-sitting">Email sitting</label>
          <select
            id="mail-sitting"
            value={sitting?.id ?? ""}
            onChange={(e) => {
              const id = e.target.value;
              if (id && leave()) {
                clearCandidate();
                setSitting(null);
                setRegistrations([]);
                void run(() => loadSitting(id));
              }
            }}
          >
            <option value="">Choose a sitting</option>
            {sittings.map((row) => (
              <option key={row.id} value={row.id}>
                {row.title}
              </option>
            ))}
          </select>
          <div className="inline">
            <button
              className="secondary"
              disabled={sittingOffset === 0}
              onClick={() =>
                changeSittingsPage(Math.max(0, sittingOffset - 10))
              }
            >
              Previous email sittings
            </button>
            <button
              className="secondary"
              disabled={sittings.length < 10}
              onClick={() => changeSittingsPage(sittingOffset + 10)}
            >
              Next email sittings
            </button>
          </div>
          {sitting && (
            <>
              <p className="reference">Sitting: {sitting.id}</p>
              <label htmlFor="mail-registration">Email registration</label>
              <select
                id="mail-registration"
                value={chosen?.id ?? ""}
                onChange={(e) => {
                  const row = registrations.find(
                    (x) => x.id === e.target.value,
                  );
                  if (row && leave()) {
                    clearCandidate();
                    void run(() => loadCandidate(row));
                  }
                }}
              >
                <option value="">Choose a registration</option>
                {registrations.map((row) => (
                  <option key={row.id} value={row.id}>
                    {row.id}
                  </option>
                ))}
              </select>
              <div className="inline">
                <button
                  className="secondary"
                  disabled={regOffset === 0}
                  onClick={() => {
                    if (leave()) {
                      clearCandidate();
                      void run(() =>
                        loadSitting(sitting.id, Math.max(0, regOffset - 10)),
                      );
                    }
                  }}
                >
                  Previous email registrations
                </button>
                <button
                  className="secondary"
                  disabled={registrations.length < 10}
                  onClick={() => {
                    if (leave()) {
                      clearCandidate();
                      void run(() => loadSitting(sitting.id, regOffset + 10));
                    }
                  }}
                >
                  Next email registrations
                </button>
              </div>
            </>
          )}
        </fieldset>
      </section>
      {chosen && recipient && registration && (
        <>
          <section className="panel">
            <h2>Institution confirmation</h2>
            <p className="reference">Candidate: {chosen.candidate_user_id}</p>
            <p>
              Registration revision {registration.revision} ·{" "}
              {registration.status}
              {cancelled ? " · sitting cancelled" : ""}. The server rechecks
              eligibility and the close time.
            </p>
            <p role="status" aria-label="Current email confirmation">
              {recipient.institution_confirmed
                ? "Institution confirmation applies at the last check."
                : "No applicable institution confirmation at the last check."}{" "}
              Decision revision {recipient.revision}.
            </p>
            <form onSubmit={(e) => decide("confirm", e)}>
              <fieldset disabled={locked || !fresh}>
                <label htmlFor="mail-address">
                  Exact account email checked offline
                </label>
                <input
                  id="mail-address"
                  type="email"
                  autoComplete="off"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                  maxLength={254}
                />
                <label className="mail-check">
                  <input
                    type="checkbox"
                    checked={offline}
                    onChange={(e) => setOffline(e.target.checked)}
                    required
                  />
                  I checked this candidate's identity and exact account address
                  offline.
                </label>
                <p>
                  The address is used for this request only and is not returned
                  in history. It does not change the account address.
                </p>
                <button disabled={!offline || !email}>
                  Record institution confirmation
                </button>
                <button
                  type="button"
                  className="secondary"
                  disabled={recipient.confirmation?.action !== "confirm"}
                  onClick={() => decide("revoke")}
                >
                  Revoke institution confirmation
                </button>
              </fieldset>
            </form>
            <h3>Confirmation history</h3>
            <ul className="mail-history">
              {recipientHistory?.items.map((row) => (
                <li key={row.id}>
                  <strong>
                    {row.action === "confirm"
                      ? "Offline check recorded"
                      : "Confirmation revoked"}
                  </strong>{" "}
                  · revision {row.revision}
                  <p className="reference">
                    Decision {row.id} · actor {row.created_by}
                  </p>
                  <time dateTime={row.created_at}>
                    {new Date(row.created_at).toLocaleString()}
                  </time>
                </li>
              ))}
            </ul>
            <div className="inline">
              <button
                className="secondary"
                disabled={
                  locked || !recipientHistory || recipientHistory.offset === 0
                }
                onClick={() =>
                  void run(() =>
                    loadCandidate(
                      chosen,
                      dispatches?.offset ?? 0,
                      Math.max(0, (recipientHistory?.offset ?? 0) - 10),
                      dispatch?.id ?? null,
                    ),
                  )
                }
              >
                Previous email decisions
              </button>
              <button
                className="secondary"
                disabled={locked || !recipientHistory?.has_more}
                onClick={() =>
                  void run(() =>
                    loadCandidate(
                      chosen,
                      dispatches?.offset ?? 0,
                      (recipientHistory?.offset ?? 0) + 10,
                      dispatch?.id ?? null,
                    ),
                  )
                }
              >
                Next email decisions
              </button>
            </div>
          </section>
          <section className="panel">
            <h2>Queue a generic invitation notice</h2>
            <p>
              Only a sign-in link is included. No exam questions, timing, title,
              private reasons or access tokens are included. A later notice may
              duplicate one already received; queuing is an explicit staff
              decision.
            </p>
            <form onSubmit={queue}>
              <fieldset
                disabled={
                  locked ||
                  !fresh ||
                  !recipient.institution_confirmed ||
                  registration.status !== "active" ||
                  cancelled ||
                  bindingExists(
                    dispatches?.items ?? [],
                    registration.revision,
                    recipient.confirmation?.id ?? "",
                  )
                }
              >
                <label className="mail-check">
                  <input
                    type="checkbox"
                    checked={queueConsent}
                    onChange={(e) => setQueueConsent(e.target.checked)}
                    required
                  />
                  Queue this notice for the exact current registration and
                  institution confirmation.
                </label>
                <button disabled={!queueConsent}>
                  Queue invitation notice
                </button>
              </fieldset>
            </form>
            <p>
              The server prevents duplicate bindings and new notices while
              earlier work is pending or uncertain. No send is performed by this
              screen.
            </p>
          </section>
          <section className="panel">
            <h2>Dispatch requests</h2>
            <p>
              Provider acceptance does not establish inbox delivery or candidate
              acknowledgement. Refresh to inspect changes; no automatic polling
              or resend runs here.
            </p>
            <ul className="mail-history">
              {dispatches?.items.map((row) => (
                <li key={row.id}>
                  <p>{mailStatus(row.status)}</p>
                  <button
                    className="secondary reference"
                    disabled={locked}
                    onClick={() => {
                      if (leave())
                        void run(() =>
                          loadCandidate(
                            chosen,
                            dispatches?.offset ?? 0,
                            recipientHistory?.offset ?? 0,
                            row.id,
                          ),
                        );
                    }}
                  >
                    Inspect dispatch {row.id}
                  </button>
                </li>
              ))}
            </ul>
            {dispatches?.items.length === 0 && (
              <p>No dispatch requests recorded for this registration.</p>
            )}
            <div className="inline">
              <button
                className="secondary"
                disabled={locked || !dispatches || dispatches.offset === 0}
                onClick={() =>
                  void run(() =>
                    loadCandidate(
                      chosen,
                      Math.max(0, (dispatches?.offset ?? 0) - 10),
                      recipientHistory?.offset ?? 0,
                      dispatch?.id ?? null,
                    ),
                  )
                }
              >
                Previous dispatch requests
              </button>
              <button
                className="secondary"
                disabled={locked || !dispatches?.has_more}
                onClick={() =>
                  void run(() =>
                    loadCandidate(
                      chosen,
                      (dispatches?.offset ?? 0) + 10,
                      recipientHistory?.offset ?? 0,
                      dispatch?.id ?? null,
                    ),
                  )
                }
              >
                Next dispatch requests
              </button>
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (chosen && leave())
                  void run(() =>
                    loadCandidate(
                      chosen,
                      dispatches?.offset ?? 0,
                      recipientHistory?.offset ?? 0,
                      requireId(recovery),
                    ),
                  );
              }}
            >
              <fieldset disabled={locked}>
                <label htmlFor="mail-recovery">Dispatch recovery ID</label>
                <input
                  id="mail-recovery"
                  value={recovery}
                  onChange={(e) => setRecovery(e.target.value)}
                  required
                />
                <button className="secondary">Inspect recovery ID</button>
              </fieldset>
            </form>
          </section>
          {dispatch && (
            <section className="panel" aria-label="Dispatch detail">
              <h2>Dispatch status and history</h2>
              <p className="reference">Dispatch: {dispatch.id}</p>
              <p role="status" aria-label="Current dispatch status">
                {mailStatus(dispatch.status)}
              </p>
              <p>
                Registration revision {dispatch.registration_revision} ·
                attempts {dispatch.attempts} · transition {dispatch.sequence}
              </p>
              <p className="reference">
                Confirmation: {dispatch.confirmation_id}
              </p>
              <ul className="mail-history">
                {history?.items.map((row) => (
                  <li key={row.sequence}>
                    {mailEvent(row.event)} · transition {row.sequence}
                    <p>
                      <time dateTime={row.created_at}>
                        {new Date(row.created_at).toLocaleString()}
                      </time>
                    </p>
                  </li>
                ))}
              </ul>
              <div className="inline">
                <button
                  className="secondary"
                  disabled={locked || !history || history.offset === 0}
                  onClick={() =>
                    void run(() =>
                      loadCandidate(
                        chosen,
                        dispatches?.offset ?? 0,
                        recipientHistory?.offset ?? 0,
                        dispatch.id,
                        Math.max(0, (history?.offset ?? 0) - 10),
                      ),
                    )
                  }
                >
                  Previous dispatch events
                </button>
                <button
                  className="secondary"
                  disabled={locked || !history?.has_more}
                  onClick={() =>
                    void run(() =>
                      loadCandidate(
                        chosen,
                        dispatches?.offset ?? 0,
                        recipientHistory?.offset ?? 0,
                        dispatch.id,
                        (history?.offset ?? 0) + 10,
                      ),
                    )
                  }
                >
                  Next dispatch events
                </button>
              </div>
              {dispatch.status === "uncertain" && (
                <form onSubmit={resolve}>
                  <h3>Record reviewed provider evidence</h3>
                  <p>
                    Leave this uncertain if evidence is inconclusive. An absent
                    provider log does not prove rejection. This records your
                    review; it never sends, retries or recalls email.
                  </p>
                  <fieldset disabled={locked || !fresh}>
                    <label htmlFor="mail-outcome">
                      Reviewed provider outcome
                    </label>
                    <select
                      id="mail-outcome"
                      value={outcome}
                      onChange={(e) => {
                        setOutcome(e.target.value);
                        setEvidence(false);
                      }}
                    >
                      <option value="accepted">
                        Evidence confirms provider acceptance
                      </option>
                      <option value="rejected">
                        Evidence confirms provider rejection
                      </option>
                    </select>
                    <label className="mail-check">
                      <input
                        type="checkbox"
                        checked={evidence}
                        onChange={(e) => setEvidence(e.target.checked)}
                        required
                      />
                      I reviewed provider evidence for this exact dispatch and
                      outcome.
                    </label>
                    <button disabled={!evidence}>
                      Record reviewed outcome
                    </button>
                  </fieldset>
                </form>
              )}
            </section>
          )}
        </>
      )}
    </section>
  );
}
