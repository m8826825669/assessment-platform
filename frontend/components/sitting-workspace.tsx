"use client";
import { FormEvent, useEffect, useRef, useState } from "react";
import { ApiError, request } from "../lib/api";
import { Sitting, requireId, scheduleInstant } from "../lib/exams";
import { Acceptance, invitationTime } from "../lib/invitations";
import {
  Cancellation,
  CsvPreview,
  Registration,
  RegistrationChange,
  RegistrationStatus,
  CSV_HEADER,
  MAX_CSV_BYTES,
  boundedCsv,
} from "../lib/sittings";
import { CsvDiagnostics, ImportReceipts } from "./registration-receipts";

type Replacement = {
  sitting_id: string;
  replacement_id: string;
  reason_code: string;
  rescheduled_at: string;
  replacement: Sitting;
};
type Operation = {
  kind: "csv" | "change" | "cancel" | "reschedule";
  identity: string;
  path: string;
  method: string;
  body: string;
};
export default function SittingWorkspace({
  tenant,
  token,
  onDirtyChange,
  onSessionExpired,
}: {
  tenant: string;
  token: string;
  onDirtyChange: (dirty: boolean) => void;
  onSessionExpired: () => void;
}) {
  const [sittings, setSittings] = useState<Sitting[] | null>(null),
    [offset, setOffset] = useState(0);
  const [sitting, setSitting] = useState<Sitting | null>(null),
    [reference, setReference] = useState("");
  const [cancellation, setCancellation] = useState<Cancellation | null>(null),
    [replacement, setReplacement] = useState<Replacement | null>(null);
  const [registrations, setRegistrations] = useState<Registration[] | null>(
      null,
    ),
    [registrationOffset, setRegistrationOffset] = useState(0);
  const [chosen, setChosen] = useState<Registration | null>(null),
    [status, setStatus] = useState<RegistrationStatus | null>(null);
  const [history, setHistory] = useState<RegistrationChange[]>([]),
    [historyOffset, setHistoryOffset] = useState(0);
  const [acceptance, setAcceptance] = useState<Acceptance | null>(null);
  const [csv, setCsv] = useState(""),
    [preview, setPreview] = useState<CsvPreview | null>(null),
    [importReceipt, setImportReceipt] = useState<Registration[] | null>(null);
  const [lastImport, setLastImport] = useState<Operation | null>(null),
    [pending, setPending] = useState<Operation | null>(null);
  const [action, setAction] = useState("amend_accommodation"),
    [minutes, setMinutes] = useState(0),
    [reason, setReason] = useState("");
  const [reasonCode, setReasonCode] = useState("administrative"),
    [opening, setOpening] = useState(""),
    [closing, setClosing] = useState(""),
    [zone, setZone] = useState("UTC");
  const [changeReceipt, setChangeReceipt] = useState<RegistrationChange | null>(
    null,
  );
  const [busy, setBusy] = useState(false),
    [error, setError] = useState<Error | null>(null),
    [notice, setNotice] = useState("");
  const active = useRef(true),
    mutex = useRef(false),
    errorRef = useRef<HTMLDivElement>(null);
  const expire = useRef(onSessionExpired);
  expire.current = onSessionExpired;
  const dirty =
    !!csv ||
    !!reason ||
    !!opening ||
    !!closing ||
    !!pending ||
    !!(status && minutes !== status.extra_minutes) ||
    !!(sitting && zone !== sitting.display_timezone);
  const base = `tenants/${tenant}/exam-sittings`;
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
  function clearRegistration() {
    setChosen(null);
    setStatus(null);
    setHistory([]);
    setAcceptance(null);
    setChangeReceipt(null);
  }
  function clearForms() {
    setCsv("");
    setPreview(null);
    setImportReceipt(null);
    setLastImport(null);
    setReason("");
    setOpening("");
    setClosing("");
    clearRegistration();
  }
  async function run(work: () => Promise<void>) {
    if (mutex.current) return;
    mutex.current = true;
    setBusy(true);
    setError(null);
    setNotice("");
    try {
      await work();
    } catch (problem) {
      if (!active.current) return;
      if (problem instanceof ApiError && problem.status === 401) {
        expire.current();
        return;
      }
      if (problem instanceof ApiError && problem.status === 403) {
        setSittings(null);
        setSitting(null);
        setRegistrations(null);
        setPending(null);
        clearForms();
      }
      const failure =
        problem instanceof Error ? problem : new Error("Request failed.");
      setError(
        failure.message.startsWith("Connection interrupted")
          ? new Error(
              "Connection interrupted. Keep your recovery IDs and retry the same request, or refresh to inspect the server record.",
            )
          : failure,
      );
    } finally {
      mutex.current = false;
      if (active.current) setBusy(false);
    }
  }
  async function optional<T>(path: string) {
    try {
      return await request<T>(path, token);
    } catch (problem) {
      if (problem instanceof ApiError && problem.status === 404) return null;
      throw problem;
    }
  }
  async function list(next: number) {
    setSittings(null);
    const rows = await request<Sitting[]>(
      `${base}?offset=${next}&limit=10`,
      token,
    );
    if (active.current) {
      setSittings(rows);
      setOffset(next);
    }
  }
  useEffect(() => {
    void run(() => list(0));
  }, []); // tenant/session-keyed instance
  function leave() {
    return (
      !dirty ||
      window.confirm(
        "Discard unsaved forms? Retain the original CSV and any unconfirmed request IDs first.",
      )
    );
  }
  async function loadSitting(id: string, next = 0, initial = false) {
    requireId(id);
    if (initial || sitting?.id !== id) {
      setSitting(null);
      setRegistrations(null);
      clearRegistration();
    }
    const [saved, cancelled, replaced, rows] = await Promise.all([
      request<Sitting>(`${base}/${id}`, token),
      optional<Cancellation>(`${base}/${id}/cancellation`),
      optional<Replacement>(`${base}/${id}/reschedule`),
      request<Registration[]>(
        `${base}/${id}/registrations?offset=${next}&limit=10`,
        token,
      ),
    ]);
    if (!active.current) return;
    setSitting(saved);
    setReference(saved.id);
    setCancellation(cancelled);
    setReplacement(replaced);
    setRegistrations(rows);
    setRegistrationOffset(next);
    if (initial) setZone(saved.display_timezone);
  }
  function open(id: string) {
    if (leave())
      void run(async () => {
        clearForms();
        await loadSitting(id, 0, true);
      });
  }
  async function loadRegistration(
    row: Registration,
    next = 0,
    preserveForm = false,
  ) {
    if (chosen?.id !== row.id) {
      setChosen(null);
      setStatus(null);
      setHistory([]);
      setAcceptance(null);
    }
    const path = `${base}/${row.sitting_id}/registrations/${row.id}`;
    const [current, changes, ack] = await Promise.all([
      request<RegistrationStatus>(path + "/status", token),
      request<RegistrationChange[]>(
        `${path}/changes?offset=${next}&limit=10`,
        token,
      ),
      optional<Acceptance>(path + "/acceptance"),
    ]);
    if (!active.current) return;
    setChosen(row);
    setStatus(current);
    setHistory(changes);
    setHistoryOffset(next);
    setAcceptance(ack);
    if (!preserveForm) setMinutes(current.extra_minutes);
  }
  async function refreshCurrent() {
    if (!sitting) {
      await list(offset);
      return;
    }
    const row = chosen;
    await loadSitting(sitting.id, registrationOffset);
    if (row && active.current) await loadRegistration(row, historyOffset, true);
  }
  async function execute(operation: Operation) {
    setPending(operation);
    let result:
      | Registration[]
      | RegistrationChange
      | Cancellation
      | Replacement;
    try {
      result = await request(operation.path, token, {
        method: operation.method,
        body: operation.body,
        headers: {
          "Content-Type":
            operation.kind === "csv"
              ? "text/csv; charset=utf-8"
              : "application/json",
        },
      });
    } catch (problem) {
      if (active.current && problem instanceof ApiError && problem.status < 500)
        setPending(null);
      throw problem;
    }
    if (!active.current) return;
    setPending(null);
    if (operation.kind === "csv") {
      setImportReceipt(result as Registration[]);
      setLastImport(operation);
      setCsv("");
      setPreview(null);
      setNotice(
        "Registration batch acknowledged. Receipts describe original registration values.",
      );
      if (sitting) await loadSitting(sitting.id, 0);
    } else if (operation.kind === "change") {
      setChangeReceipt(result as RegistrationChange);
      setReason("");
      setNotice(
        "Registration decision saved. Current status is reloaded separately.",
      );
      if (chosen) await loadRegistration(chosen);
    } else {
      if (operation.kind === "cancel") setCancellation(result as Cancellation);
      else setReplacement(result as Replacement);
      setOpening("");
      setClosing("");
      if (sitting) setZone(sitting.display_timezone);
      setNotice(
        operation.kind === "cancel"
          ? "Sitting cancellation saved."
          : "Replacement saved. Registrations have not been copied.",
      );
      if (sitting) await loadSitting(sitting.id, registrationOffset);
    }
  }
  async function previewCsv() {
    if (!sitting) return;
    const result = await request<CsvPreview>(
      `${base}/${sitting.id}/registrations/csv/preview`,
      token,
      {
        method: "POST",
        body: boundedCsv(csv),
        headers: { "Content-Type": "text/csv; charset=utf-8" },
      },
    );
    if (active.current) setPreview(result);
  }
  function commitCsv() {
    if (
      sitting &&
      preview?.valid &&
      window.confirm(
        "Commit this registration batch? Eligibility will be checked again and all rows commit together.",
      )
    )
      void run(() =>
        execute({
          kind: "csv",
          identity: sitting.id,
          path: `${base}/${sitting.id}/registrations/csv`,
          method: "POST",
          body: boundedCsv(csv),
        }),
      );
  }
  function decide(event: FormEvent) {
    event.preventDefault();
    if (!sitting || !chosen || !status) return;
    if (
      action === "withdraw" &&
      !window.confirm(
        "Withdraw this registration permanently? This does not delete its history.",
      )
    )
      return;
    const identity = crypto.randomUUID();
    const payload = {
      action,
      expected_revision: status.revision,
      reason,
      ...(action === "amend_accommodation" ? { extra_minutes: minutes } : {}),
    };
    void run(() =>
      execute({
        kind: "change",
        identity,
        path: `${base}/${sitting.id}/registrations/${chosen.id}/changes/${identity}`,
        method: "PUT",
        body: JSON.stringify(payload),
      }),
    );
  }
  function reschedule(event: FormEvent) {
    event.preventDefault();
    if (
      !sitting ||
      !window.confirm(
        "Create a replacement and cancel the original? Registrations and accommodations will NOT be copied.",
      )
    )
      return;
    void run(async () => {
      const identity = crypto.randomUUID();
      const payload = {
        replacement_id: identity,
        opens_at: scheduleInstant(opening, zone),
        closes_at: scheduleInstant(closing, zone),
        display_timezone: zone,
        reason_code: reasonCode,
      };
      await execute({
        kind: "reschedule",
        identity,
        path: `${base}/${sitting.id}/reschedule`,
        method: "POST",
        body: JSON.stringify(payload),
      });
    });
  }
  const locked = busy || !!pending;
  const isCancelled = !!cancellation || !!replacement;
  return (
    <section aria-label="Sitting management" aria-busy={busy}>
      <div className="page-heading">
        <div>
          <div className="eyebrow">Coordinator workspace</div>
          <h1>Manage sittings</h1>
          <p>
            Register existing candidates and record pre-opening decisions
            without rewriting history.
          </p>
        </div>
        <button
          className="secondary"
          disabled={locked}
          onClick={() => void run(refreshCurrent)}
        >
          Refresh sitting data
        </button>
      </div>
      {error && (
        <div
          role="alert"
          aria-label="Sitting request error"
          className="notice error"
          tabIndex={-1}
          ref={errorRef}
        >
          <strong>{error.message}</strong>
          {error instanceof ApiError && error.requestId && (
            <p>Support reference: {error.requestId}</p>
          )}
        </div>
      )}
      {notice && (
        <p role="status" className="notice success">
          {notice}
        </p>
      )}
      {busy && <p role="status">Checking with your institution…</p>}
      {pending && (
        <div role="status" className="notice">
          <p>
            Request outcome unconfirmed. Recovery reference:{" "}
            <span className="reference">{pending.identity}</span>. The original
            request is retained in memory; retry uses exactly the same IDs and
            values.
          </p>
          <button
            disabled={busy}
            onClick={() => void run(() => execute(pending))}
          >
            Retry same sitting request
          </button>
        </div>
      )}
      <section className="panel">
        <h2>Find a sitting</h2>
        <label>
          Sitting reference
          <input
            disabled={locked}
            value={reference}
            onChange={(e) => setReference(e.target.value)}
          />
        </label>
        <button
          className="secondary"
          disabled={locked || !reference}
          onClick={() => open(reference.trim())}
        >
          Open sitting reference
        </button>
        {!sittings ? (
          <p role="status">Loading sittings…</p>
        ) : sittings.length === 0 ? (
          <p>No sittings on this page.</p>
        ) : (
          <ul className="exam-selections">
            {sittings.map((row) => (
              <li key={row.id}>
                <strong>{row.title}</strong>
                <p>{invitationTime(row.opens_at, row.display_timezone)}</p>
                <p className="reference">{row.id}</p>
                <button
                  className="secondary"
                  disabled={locked}
                  aria-label={`Manage sitting: ${row.title}`}
                  onClick={() => open(row.id)}
                >
                  Manage sitting
                </button>
              </li>
            ))}
          </ul>
        )}
        <div className="inline">
          <button
            className="secondary"
            disabled={locked || offset === 0}
            onClick={() => void run(() => list(Math.max(0, offset - 10)))}
          >
            Previous sittings
          </button>
          <span>Page {Math.floor(offset / 10) + 1}</span>
          <button
            className="secondary"
            disabled={locked || !sittings || sittings.length < 10}
            onClick={() => void run(() => list(offset + 10))}
          >
            Next sittings
          </button>
        </div>
      </section>
      {importReceipt && <ImportReceipts rows={importReceipt} />}
      {changeReceipt && (
        <p role="status" className="notice success">
          Decision saved as revision {changeReceipt.revision}. Recovery ID:{" "}
          <span className="reference">{changeReceipt.id}</span>.
        </p>
      )}
      {sitting && (
        <>
          <section className="panel">
            <h2>{sitting.title}</h2>
            <p className="reference">Sitting ID: {sitting.id}</p>
            <p className="reference">Publication: {sitting.publication_id}</p>
            <p>
              {invitationTime(sitting.opens_at, sitting.display_timezone)} to{" "}
              {invitationTime(sitting.closes_at, sitting.display_timezone)} ·{" "}
              {sitting.duration_minutes} minutes base duration.
            </p>
            <p>
              {isCancelled
                ? "Sitting cancelled. Historical registrations remain."
                : "No cancellation recorded at the last check. Opening and permission limits are rechecked by the server on submission."}
            </p>
            {replacement && (
              <div className="notice">
                <h3>Replacement recorded</h3>
                <p className="reference">
                  Replacement ID: {replacement.replacement_id}
                </p>
                <p>
                  Registrations and allowances were not copied. Explicitly
                  register candidates in the replacement.
                </p>
                <button
                  className="secondary"
                  disabled={locked}
                  onClick={() => open(replacement.replacement_id)}
                >
                  Open replacement sitting
                </button>
              </div>
            )}
          </section>
          <section className="panel">
            <h2>CSV candidate registration</h2>
            <p>
              Staff only: CSV may contain private accommodation reasons. Use
              existing candidate user UUIDs and retain stable registration UUIDs
              for retries. UTF-8, at most 64 KiB and 50 rows.
            </p>
            <p className="reference">Required headers: {CSV_HEADER}</p>
            <fieldset disabled={locked || !!lastImport}>
              <label htmlFor="registration-csv-file">
                Choose registration CSV
              </label>
              <input
                id="registration-csv-file"
                type="file"
                accept=".csv,text/csv"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  e.target.value = "";
                  if (file)
                    void run(async () => {
                      if (file.size > MAX_CSV_BYTES)
                        throw new Error("CSV exceeds 64 KiB.");
                      let text: string;
                      try {
                        text = new TextDecoder("utf-8", { fatal: true }).decode(
                          await file.arrayBuffer(),
                        );
                      } catch {
                        throw new Error("Use a UTF-8 CSV file.");
                      }
                      if (active.current) {
                        setCsv(boundedCsv(text));
                        setPreview(null);
                      }
                    });
                }}
              />
              <label htmlFor="registration-csv-text">
                Staff only · Registration CSV
              </label>
              <textarea
                id="registration-csv-text"
                value={csv}
                onChange={(e) => {
                  setCsv(e.target.value);
                  setPreview(null);
                }}
              />
              <button disabled={!csv} onClick={() => void run(previewCsv)}>
                Preview registrations
              </button>
              <button
                className="secondary"
                disabled={!preview?.valid}
                onClick={commitCsv}
              >
                Commit registrations
              </button>
            </fieldset>
            {preview && <CsvDiagnostics preview={preview} />}
            {lastImport && (
              <button
                className="secondary"
                disabled={locked}
                onClick={() => void run(() => execute(lastImport))}
              >
                Retry acknowledged CSV
              </button>
            )}
            <button
              className="quiet"
              disabled={locked}
              onClick={() => {
                if (
                  (!csv && !lastImport) ||
                  window.confirm(
                    "Start a new batch? Retain the original CSV for any later replay.",
                  )
                ) {
                  setCsv("");
                  setPreview(null);
                  setLastImport(null);
                  setImportReceipt(null);
                }
              }}
            >
              New CSV batch
            </button>
          </section>
          <section className="panel">
            <h2>Registrations · original receipts</h2>
            <p>
              The list shows original allowances. Open detail for the current
              revision and status.
            </p>
            {registrations?.length ? (
              <ul className="exam-selections">
                {registrations.map((row) => (
                  <li key={row.id}>
                    <p className="reference">Registration: {row.id}</p>
                    <p className="reference">
                      Candidate: {row.candidate_user_id}
                    </p>
                    <p>Original allowance: {row.allowed_minutes} minutes.</p>
                    <button
                      className="secondary"
                      disabled={locked}
                      aria-label={`Inspect registration ${row.id}`}
                      onClick={() => {
                        if (
                          !reason ||
                          window.confirm("Discard the unsaved decision reason?")
                        )
                          void run(async () => {
                            setReason("");
                            setAction("amend_accommodation");
                            setChangeReceipt(null);
                            await loadRegistration(row);
                          });
                      }}
                    >
                      Inspect registration
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p>No registrations on this page.</p>
            )}
            <div className="inline">
              <button
                className="secondary"
                disabled={locked || registrationOffset === 0}
                onClick={() =>
                  void run(() =>
                    loadSitting(
                      sitting.id,
                      Math.max(0, registrationOffset - 10),
                    ),
                  )
                }
              >
                Previous registrations
              </button>
              <button
                className="secondary"
                disabled={locked || !registrations || registrations.length < 10}
                onClick={() =>
                  void run(() =>
                    loadSitting(sitting.id, registrationOffset + 10),
                  )
                }
              >
                Next registrations
              </button>
            </div>
          </section>
          {chosen && status && (
            <section className="panel" aria-label="Registration detail">
              <h2>Current registration</h2>
              <p className="reference">Registration ID: {chosen.id}</p>
              <p>
                Current revision {status.revision} · status {status.status} ·
                allowance {status.allowed_minutes} minutes.
              </p>
              <p>
                Original allowance: {chosen.allowed_minutes} minutes. Original
                staff reason: {chosen.accommodation_reason || "None"}.
              </p>
              <p>
                {acceptance
                  ? `Acknowledged for revision ${acceptance.registration_revision} at ${invitationTime(acceptance.accepted_at, sitting.display_timezone)}. This does not start an exam.`
                  : "No invitation acknowledgement recorded."}
              </p>
              <button
                className="secondary"
                disabled={locked}
                onClick={() =>
                  void run(() => loadRegistration(chosen, historyOffset, true))
                }
              >
                Refresh registration status
              </button>
              <form onSubmit={decide}>
                <fieldset
                  disabled={
                    locked || isCancelled || status.status === "withdrawn"
                  }
                >
                  <legend>Pre-opening registration decision</legend>
                  <label htmlFor="registration-decision-action">Decision</label>
                  <select
                    id="registration-decision-action"
                    value={action}
                    onChange={(e) => setAction(e.target.value)}
                  >
                    <option value="amend_accommodation">
                      Amend accommodation
                    </option>
                    <option value="withdraw">Withdraw registration</option>
                  </select>
                  {action === "amend_accommodation" && (
                    <label>
                      New extra minutes
                      <input
                        type="number"
                        min={0}
                        max={240}
                        required
                        value={minutes}
                        onChange={(e) => setMinutes(Number(e.target.value))}
                      />
                    </label>
                  )}
                  <label htmlFor="registration-decision-reason">
                    Staff only · Decision reason
                  </label>
                  <textarea
                    id="registration-decision-reason"
                    required
                    minLength={3}
                    maxLength={500}
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                  />
                  <p>
                    Current revision is sent as a precondition. A withdrawal is
                    terminal; an amendment replaces extra time and must fit the
                    sitting window.
                  </p>
                  <button>Save registration decision</button>
                </fieldset>
              </form>
              <h3>Staff decision history</h3>
              {history.length ? (
                <ol>
                  {history.map((row) => (
                    <li key={row.id}>
                      <p>
                        Revision {row.revision}:{" "}
                        {row.action.replaceAll("_", " ")} · allowance{" "}
                        {row.allowed_minutes} minutes.
                      </p>
                      <p>Staff only reason: {row.reason}</p>
                      <p className="reference">Decision ID: {row.id}</p>
                    </li>
                  ))}
                </ol>
              ) : (
                <p>No decisions on this page.</p>
              )}
              <div className="inline">
                <button
                  className="secondary"
                  disabled={locked || historyOffset === 0}
                  onClick={() =>
                    void run(() =>
                      loadRegistration(
                        chosen,
                        Math.max(0, historyOffset - 10),
                        true,
                      ),
                    )
                  }
                >
                  Previous decisions
                </button>
                <button
                  className="secondary"
                  disabled={locked || history.length < 10}
                  onClick={() =>
                    void run(() =>
                      loadRegistration(chosen, historyOffset + 10, true),
                    )
                  }
                >
                  Next decisions
                </button>
              </div>
            </section>
          )}
          <section className="panel">
            <h2>Sitting lifecycle</h2>
            <p>
              Cancellation and replacement require an unopened sitting. The
              server enforces the cutoff and current permissions.
            </p>
            <fieldset disabled={locked || isCancelled}>
              <legend>Pre-opening sitting decision</legend>
              <label htmlFor="sitting-lifecycle-reason">Lifecycle reason</label>
              <select
                id="sitting-lifecycle-reason"
                value={reasonCode}
                onChange={(e) => setReasonCode(e.target.value)}
              >
                <option value="administrative">Administrative</option>
                <option value="schedule_error">Schedule correction</option>
                <option value="operational">Operational</option>
              </select>
              <button
                className="secondary"
                onClick={() => {
                  if (
                    window.confirm(
                      "Cancel this sitting permanently? Registrations will remain as history and candidates will be ineligible.",
                    )
                  )
                    void run(() =>
                      execute({
                        kind: "cancel",
                        identity: sitting.id,
                        method: "PUT",
                        path: `${base}/${sitting.id}/cancellation`,
                        body: JSON.stringify({ reason_code: reasonCode }),
                      }),
                    );
                }}
              >
                Cancel sitting
              </button>
              <form onSubmit={reschedule}>
                <h3>Replace with a new sitting</h3>
                <label htmlFor="replacement-zone">
                  Replacement display timezone
                </label>
                <input
                  id="replacement-zone"
                  value={zone}
                  required
                  onChange={(e) => setZone(e.target.value)}
                />
                <p>
                  Use UTC or a fixed offset such as UTC+05:30. Enter both
                  replacement times in that offset.
                </p>
                <div className="two-fields">
                  <label>
                    Replacement opens at
                    <input
                      type="datetime-local"
                      required
                      value={opening}
                      onChange={(e) => setOpening(e.target.value)}
                    />
                  </label>
                  <label>
                    Replacement closes at
                    <input
                      type="datetime-local"
                      required
                      value={closing}
                      onChange={(e) => setClosing(e.target.value)}
                    />
                  </label>
                </div>
                <p>
                  Exact publication, title and policy are retained.
                  Registrations and accommodations are NOT copied.
                </p>
                <button>Create replacement sitting</button>
              </form>
            </fieldset>
          </section>
        </>
      )}
    </section>
  );
}
