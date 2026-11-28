import { expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import {
  CsvDiagnostics,
  ImportReceipts,
} from "../components/registration-receipts";
import {
  CsvPreview,
  Registration,
  boundedCsv,
  csvDiagnostic,
  MAX_CSV_BYTES,
} from "../lib/sittings";
it("bounds UTF-8 bytes rather than UTF-16 characters", () => {
  expect(boundedCsv("x".repeat(MAX_CSV_BYTES))).toHaveLength(MAX_CSV_BYTES);
  expect(() => boundedCsv("x".repeat(MAX_CSV_BYTES + 1))).toThrow();
  expect(() => boundedCsv("é".repeat(MAX_CSV_BYTES / 2 + 1))).toThrow();
});
it.each([
  "csv_header",
  "csv_uuid",
  "csv_duplicate",
  "csv_extra_minutes",
  "csv_reason",
  "candidate_unavailable",
  "registration_closed",
  "sitting_cancelled",
])("explains safe diagnostic %s", (code) =>
  expect(csvDiagnostic(code)).not.toBe(
    "Review this row and the registration policy.",
  ),
);
it("never echoes an unknown diagnostic or raw private cells", () => {
  const preview = {
    valid: false,
    row_count: null,
    new_count: 0,
    replayed_count: 0,
    rows: [],
    diagnostics: [{ row: 2, column: "PRIVATE_COLUMN", code: "PRIVATE_CELL" }],
    raw: "PRIVATE_RAW",
  } as unknown as CsvPreview;
  const html = renderToStaticMarkup(<CsvDiagnostics preview={preview} />);
  expect(html).toContain("Row 2");
  expect(html).not.toContain("PRIVATE_");
});
it("distinguishes immutable replayed receipts from effective withdrawal/allowance", () => {
  const preview: CsvPreview = {
    valid: true,
    row_count: 1,
    new_count: 0,
    replayed_count: 1,
    rows: [
      {
        row: 2,
        status: "replayed",
        allowed_minutes: 40,
        registration_status: "withdrawn",
        registration_revision: 3,
        effective_allowed_minutes: 60,
      },
    ],
    diagnostics: [],
  };
  const html = renderToStaticMarkup(<CsvDiagnostics preview={preview} />);
  expect(html).toContain("original allowance 40");
  expect(html).toContain("withdrawn");
  expect(html).toContain("allowance 60");
});
it("receipt summary excludes candidate identifiers and private reason fields", () => {
  const row = {
    id: "registration",
    sitting_id: "sitting",
    candidate_user_id: "PRIVATE_CANDIDATE",
    extra_minutes: 10,
    allowed_minutes: 40,
    accommodation_reason: "PRIVATE_REASON",
    extra: "PRIVATE_EXTRA",
  } as Registration;
  const html = renderToStaticMarkup(<ImportReceipts rows={[row]} />);
  expect(html).toContain("registration");
  expect(html).toContain("40");
  expect(html).not.toContain("PRIVATE_");
  expect(html).toContain("do not restore");
});
