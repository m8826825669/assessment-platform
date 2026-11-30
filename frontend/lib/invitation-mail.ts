export type RecipientDecision = {
  id: string;
  candidate_user_id: string;
  revision: number;
  action: "confirm" | "revoke";
  confirmation_basis: "institution_offline_check" | null;
  created_by: string;
  created_at: string;
};
export type RecipientState = {
  candidate_user_id: string;
  revision: number;
  institution_confirmed: boolean;
  confirmation: RecipientDecision | null;
};
export type Dispatch = {
  id: string;
  registration_id: string;
  registration_revision: number;
  confirmation_id: string;
  template_version: number;
  created_by: string;
  created_at: string;
  status: string;
  sequence: number;
  attempts: number;
};
export type MailEvent = { sequence: number; event: string; created_at: string };
export type MailPage<T> = {
  items: T[];
  offset: number;
  limit: number;
  has_more: boolean;
};
export type MailOperation = {
  kind: "confirm" | "revoke" | "queue" | "resolve";
  identity: string;
  path: string;
  method: string;
  body: string;
};
const statusLabels: Record<string, string> = {
  pending: "Queued · awaiting a worker or safe retry",
  processing: "Reserved · pre-send checks",
  sending: "Send started · outcome not yet confirmed",
  accepted: "Provider acceptance recorded · not inbox delivery",
  rejected: "Rejected or retry budget exhausted · see history",
  suppressed: "Suppressed · current eligibility changed",
  uncertain: "Uncertain · leave unchanged without provider evidence",
};
export function mailStatus(status: string) {
  return statusLabels[status] ?? "Unknown state · refresh and contact support";
}
const eventLabels: Record<string, string> = {
  queued: "Intent queued",
  claimed: "Worker reservation",
  sending: "Send barrier recorded",
  accepted: "Provider acceptance reported",
  retryable: "Safe retry scheduled or retry budget exhausted",
  rejected: "Permanent rejection reported",
  suppressed: "Current eligibility failed",
  uncertain: "Possible send · outcome unknown",
  resolved_accepted: "Staff reviewed evidence of acceptance",
  resolved_rejected: "Staff reviewed evidence of rejection",
};
export function mailEvent(event: string) {
  return eventLabels[event] ?? "Unknown event";
}
export class MailFormError extends Error {}
export function exactMailbox(value: string) {
  if (
    value !== value.trim().toLowerCase() ||
    !/^[\x21-\x7e]+$/.test(value) ||
    !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(value) ||
    value.length > 254
  )
    throw new MailFormError(
      "Enter the exact normalized account address checked offline. The server validates it against the account.",
    );
  return value;
}
export function bindingExists(
  rows: Dispatch[],
  revision: number,
  confirmation: string,
) {
  return rows.some(
    (row) =>
      ["pending", "processing", "sending", "uncertain"].includes(row.status) ||
      (row.registration_revision === revision &&
        row.confirmation_id === confirmation),
  );
}
