import { Registration, CsvPreview, csvDiagnostic } from "../lib/sittings";
export function CsvDiagnostics({ preview }: { preview: CsvPreview }) {
  return (
    <section
      className="notice"
      role="status"
      aria-label="Registration CSV preview"
    >
      <h3>{preview.valid ? "CSV ready to commit" : "CSV needs correction"}</h3>
      <p>
        {preview.row_count ?? 0} rows · {preview.new_count} new ·{" "}
        {preview.replayed_count} replayed. Preview does not reserve eligibility.
      </p>
      <ul>
        {preview.diagnostics.map((item, index) => (
          <li key={index}>
            {item.row != null ? `Row ${item.row}: ` : ""}
            {csvDiagnostic(item.code)}
          </li>
        ))}
      </ul>
      <ul>
        {preview.rows.map((row) => (
          <li key={row.row}>
            Row {row.row}: {row.status} · original allowance{" "}
            {row.allowed_minutes} minutes · current {row.registration_status},
            revision {row.registration_revision}, allowance{" "}
            {row.effective_allowed_minutes} minutes.
          </li>
        ))}
      </ul>
    </section>
  );
}
export function ImportReceipts({ rows }: { rows: Registration[] }) {
  return (
    <section
      className="notice success"
      role="status"
      aria-label="Registration import receipts"
    >
      <h3>Registration batch acknowledged</h3>
      <p>
        These original receipts do not restore withdrawn or cancelled
        eligibility. Open registration detail for current status.
      </p>
      <ul>
        {rows.map((row) => (
          <li key={row.id}>
            <span className="reference">Registration {row.id}</span> · original
            allowance {row.allowed_minutes} minutes.
          </li>
        ))}
      </ul>
    </section>
  );
}
