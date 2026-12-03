"use client";
import { useState } from "react";

export default function CandidateReadiness({ current }: { current: boolean }) {
  const [network, setNetwork] = useState<boolean | null>(null);
  return (
    <section className="panel" aria-label="Readiness and setup">
      <h3>Readiness and setup</h3>
      <p>
        These checks help you prepare. They do not start an exam, reserve a
        place or change the time allowed to complete your exam. Exam delivery is
        not available yet.
      </p>
      <p role="status">
        {current
          ? "Institution connection: invitation received from the server at the check time above."
          : "Institution connection: current invitation status is unconfirmed. Refresh invitations to check again."}
      </p>
      <p>
        A successful refresh confirms that request only. It does not guarantee a
        stable connection during an exam. The server checks eligibility again
        when delivery becomes available; your device clock does not decide it.
      </p>
      <button
        className="secondary"
        onClick={() => setNetwork(navigator.onLine)}
      >
        Check browser setup
      </button>
      <p role="status" aria-live="polite">
        {network === null
          ? "Browser check has not run."
          : `Interactive controls responded. Browser network hint: ${network ? "online" : "offline"}. This hint does not prove access to your institution. Run the check again after a network change.`}
      </p>
      <fieldset className="preparation-checklist">
        <legend>Your preparation checklist</legend>
        <p>Optional reminders for this view only; nothing is sent or saved.</p>
        <label>
          <input type="checkbox" /> I can read the page and use its controls
          comfortably, including with my usual assistive technology.
        </label>
        <label>
          <input type="checkbox" /> I have checked the opening time, timezone
          and time allowed to complete the exam with my institution.
        </label>
        <label>
          <input type="checkbox" /> I have arranged power, a reliable connection
          and my institution's support contact.
        </label>
      </fieldset>
      <p>
        If timing or accommodations look wrong, contact your institution before
        the sitting. This page does not test media playback, uploads, bandwidth
        or assistive technology compatibility. No camera or microphone check is
        required here.
      </p>
    </section>
  );
}
