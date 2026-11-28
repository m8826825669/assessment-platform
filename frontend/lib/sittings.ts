export type Registration = {
  id: string;
  sitting_id: string;
  candidate_user_id: string;
  extra_minutes: number;
  allowed_minutes: number;
  accommodation_reason: string | null;
};
export type RegistrationStatus = {
  registration_id: string;
  revision: number;
  status: string;
  extra_minutes: number;
  allowed_minutes: number;
};
export type RegistrationChange = {
  id: string;
  registration_id: string;
  revision: number;
  action: string;
  extra_minutes: number;
  allowed_minutes: number;
  reason: string;
  created_at: string;
};
export type Cancellation = {
  sitting_id: string;
  reason_code: string;
  cancelled_at: string;
};
export type CsvPreview = {
  valid: boolean;
  row_count: number | null;
  new_count: number;
  replayed_count: number;
  rows: {
    row: number;
    status: string;
    allowed_minutes: number;
    registration_status: string;
    registration_revision: number;
    effective_allowed_minutes: number;
  }[];
  diagnostics: { row: number | null; column: string | null; code: string }[];
};
export const CSV_HEADER =
  "id,candidate_user_id,extra_minutes,accommodation_reason";
export const MAX_CSV_BYTES = 65536;
export function boundedCsv(value: string) {
  if (new TextEncoder().encode(value).length > MAX_CSV_BYTES)
    throw new Error(
      "CSV exceeds 64 KiB. Use a smaller batch of at most 50 candidates.",
    );
  return value;
}
export function csvDiagnostic(code: string) {
  const messages: Record<string, string> = {
    csv_header: "Use the four required column headers in order.",
    csv_uuid: "Use a complete UUID in each identity column.",
    csv_duplicate:
      "Candidate and registration IDs must be unique within the batch.",
    csv_extra_minutes: "Extra minutes must be a whole number from 0 to 240.",
    csv_reason:
      "Extra time requires a reason of 3–500 characters; zero extra time must have no reason.",
    csv_empty: "Add at least one candidate row.",
    csv_row_limit: "Use at most 50 candidate rows.",
    csv_too_large: "Use at most 64 KiB of UTF-8 CSV.",
    csv_encoding: "Use a UTF-8 CSV file.",
    csv_nul: "Remove null characters.",
    csv_column_count: "Every row must have four columns.",
    csv_syntax: "Check CSV quoting and separators.",
    registration_conflict:
      "This registration conflicts with an existing receipt.",
    candidate_unavailable: "The candidate is unavailable for this sitting.",
    accommodation_window_too_short:
      "The sitting window does not fit the allowed time.",
    sitting_cancelled: "The sitting is cancelled.",
    registration_closed: "New registrations close when the sitting opens.",
  };
  return messages[code] ?? "Review this row and the registration policy.";
}
