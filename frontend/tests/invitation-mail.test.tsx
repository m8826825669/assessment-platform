import { expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import InvitationMailWorkspace from "../components/invitation-mail-workspace";
import {
  bindingExists,
  exactMailbox,
  mailEvent,
  mailStatus,
  Dispatch,
} from "../lib/invitation-mail";
it.each([
  "pending",
  "processing",
  "sending",
  "accepted",
  "rejected",
  "suppressed",
  "uncertain",
])("explains %s without a delivery claim", (state) => {
  expect(mailStatus(state)).not.toContain("Unknown state");
  expect(mailStatus(state)).not.toContain("delivered");
});
it("distinguishes acceptance from delivery and acknowledgement", () => {
  expect(mailStatus("accepted")).toContain("not inbox delivery");
  expect(mailEvent("resolved_accepted")).toContain("Staff reviewed evidence");
  expect(mailEvent("uncertain")).toContain("outcome unknown");
});
it("unknown server labels cannot render arbitrary text", () => {
  expect(mailStatus("PRIVATE_SERVER_DETAIL")).not.toContain("PRIVATE");
  expect(mailEvent("PRIVATE_SERVER_DETAIL")).toBe("Unknown event");
});
it.each([
  "PRIVATE_SENTINEL\r\nBcc: leak@example.test",
  "UPPER@example.test",
  " candidate@example.test",
  "a@b@c.test",
  "ü@example.test",
])("refuses malformed address without echoing input", (value) => {
  expect(() => exactMailbox(value)).toThrow(
    "Enter the exact normalized account address",
  );
  try {
    exactMailbox(value);
  } catch (error) {
    expect((error as Error).message).not.toContain(value);
  }
});
it("keeps exact normalized addresses and blocks known conflicting jobs", () => {
  expect(exactMailbox("candidate@example.test")).toBe("candidate@example.test");
  const row = {
    registration_revision: 1,
    confirmation_id: "c",
    status: "accepted",
  } as Dispatch;
  expect(bindingExists([row], 1, "c")).toBe(true);
  expect(bindingExists([row], 2, "new")).toBe(false);
  for (const status of ["pending", "processing", "sending", "uncertain"])
    expect(bindingExists([{ ...row, status }], 2, "new")).toBe(true);
});
it("SSR has no protected candidate records and states the offline/queue boundary", () => {
  const html = renderToStaticMarkup(
    <InvitationMailWorkspace
      tenant="PRIVATE_TENANT"
      token="PRIVATE_TOKEN"
      onDirtyChange={() => {}}
      onSessionExpired={() => {}}
    />,
  );
  expect(html).not.toContain("PRIVATE_");
  expect(html).toContain("not proof of mailbox access");
  expect(html).toContain("does not acknowledge");
  expect(html).not.toContain("Record institution confirmation");
});
