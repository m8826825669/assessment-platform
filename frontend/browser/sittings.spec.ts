import { expect, test, Page } from "@playwright/test";
const password = process.env.ASSESSMENT_BROWSER_PASSWORD;
const tenant = process.env.ASSESSMENT_BROWSER_TENANT;
const one = process.env.ASSESSMENT_BROWSER_IMPORT_ONE!;
const two = process.env.ASSESSMENT_BROWSER_IMPORT_TWO!;
const candidate = process.env.ASSESSMENT_BROWSER_CANDIDATE_ID!;
const otherCandidate = process.env.ASSESSMENT_BROWSER_SECOND_CANDIDATE_ID!;
const header = "id,candidate_user_id,extra_minutes,accommodation_reason";
test.beforeAll(() => {
  if (
    process.env.ASSESSMENT_SITTING_BROWSER_GATE !== "1" ||
    !password ||
    !tenant ||
    !one ||
    !two ||
    !candidate
  )
    throw new Error(
      "Run scripts/verify_sitting_browser.py with disposable PostgreSQL.",
    );
});
async function login(page: Page, email = "candidate@example.test") {
  await page.goto("/");
  await expect(
    page
      .getByRole("heading", { name: "Welcome back" })
      .or(page.getByRole("button", { name: "Sign out" })),
  ).toBeVisible();
  if (await page.getByRole("heading", { name: "Welcome back" }).isVisible()) {
    await page.getByLabel("Email address").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(password!);
    await page.getByRole("button", { name: "Sign in to workspace" }).click();
    await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  }
  if (email === "candidate@example.test") {
    await page.getByLabel("Institution", { exact: true }).selectOption(tenant!);
    await page
      .getByRole("button", { name: "Manage sittings", exact: true })
      .click();
    await expect(
      page.getByRole("heading", { name: "Manage sittings", exact: true }),
    ).toBeVisible();
  }
}
async function manage(page: Page, title: string) {
  await page
    .getByRole("button", { name: `Manage sitting: ${title}`, exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: title, exact: true }),
  ).toBeVisible();
}
async function inspect(page: Page, id: string) {
  await page
    .getByRole("button", { name: `Inspect registration ${id}`, exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Current registration", exact: true }),
  ).toBeVisible();
}
async function loseOnce(page: Page, pattern: string, method: string) {
  let lost = false;
  await page.route(pattern, async (route) => {
    if (!lost && route.request().method() === method) {
      lost = true;
      expect((await route.fetch()).status()).toBe(200);
      await route.abort("connectionfailed");
    } else await route.continue();
  });
}
async function retry(page: Page) {
  await expect(
    page.getByRole("alert", { name: "Sitting request error" }),
  ).toBeFocused();
  await page
    .getByRole("button", { name: "Retry same sitting request", exact: true })
    .click();
  await expect(
    page.getByRole("button", {
      name: "Retry same sitting request",
      exact: true,
    }),
  ).toHaveCount(0);
}
test("CSV preview recovery, exact commit retry, accommodation and withdrawal", async ({
  page,
}) => {
  await login(page);
  await manage(page, "Registration workshop");
  await page
    .getByLabel("Staff only · Registration CSV", { exact: true })
    .fill("bad_header\nPRIVATE_INVALID_ROW");
  await page
    .getByRole("button", { name: "Preview registrations", exact: true })
    .click();
  const preview = page.getByRole("status", {
    name: "Registration CSV preview",
  });
  await expect(
    page.getByRole("heading", { name: "CSV needs correction", exact: true }),
  ).toBeVisible();
  await expect(preview).not.toContainText("PRIVATE_INVALID_ROW");
  await expect(
    page.getByRole("button", { name: "Commit registrations", exact: true }),
  ).toBeDisabled();
  const csv = `${header}\n${one},${candidate},10,PRIVATE_CSV_REASON\n${two},${otherCandidate},0,\n`;
  await page
    .getByLabel("Choose registration CSV", { exact: true })
    .setInputFiles({
      name: "registrations.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(csv),
    });
  await page
    .getByRole("button", { name: "Preview registrations", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "CSV ready to commit", exact: true }),
  ).toBeVisible();
  await loseOnce(page, "**/registrations/csv", "POST");
  page.once("dialog", (d) => d.accept());
  await page
    .getByRole("button", { name: "Commit registrations", exact: true })
    .click();
  await retry(page);
  await expect(
    page.getByRole("heading", {
      name: "Registration batch acknowledged",
      exact: true,
    }),
  ).toBeVisible();
  await inspect(page, one);
  await expect(
    page.getByText(/Current revision 1 · status active · allowance 40 minutes/),
  ).toBeVisible();
  await page.getByLabel("New extra minutes", { exact: true }).fill("20");
  await page
    .getByLabel("Staff only · Decision reason", { exact: true })
    .fill("PRIVATE_AMENDMENT_REASON");
  await loseOnce(page, "**/changes/*", "PUT");
  await page
    .getByRole("button", { name: "Save registration decision", exact: true })
    .click();
  await retry(page);
  await expect(
    page.getByText(/Current revision 2 · status active · allowance 50 minutes/),
  ).toBeVisible();
  await inspect(page, two);
  await page.getByLabel("Decision", { exact: true }).selectOption("withdraw");
  await page
    .getByLabel("Staff only · Decision reason", { exact: true })
    .fill("PRIVATE_WITHDRAWAL_REASON");
  page.once("dialog", (d) => d.accept());
  await page
    .getByRole("button", { name: "Save registration decision", exact: true })
    .click();
  await expect(
    page.getByText(/Current revision 2 · status withdrawn/),
  ).toBeVisible();
  await expect(
    page.getByRole("button", {
      name: "Save registration decision",
      exact: true,
    }),
  ).toBeDisabled();
  await page
    .getByRole("button", { name: "Retry acknowledged CSV", exact: true })
    .click();
  await inspect(page, two);
  await expect(
    page.getByText(/Current revision 2 · status withdrawn/),
  ).toBeVisible();
});
test("stale accommodation decision retains form until an explicit status refresh", async ({
  page,
  context,
}) => {
  await login(page);
  await manage(page, "Registration workshop");
  await inspect(page, one);
  const other = await context.newPage();
  await login(other);
  await manage(other, "Registration workshop");
  await inspect(other, one);
  await page.getByLabel("New extra minutes", { exact: true }).fill("30");
  await page
    .getByLabel("Staff only · Decision reason", { exact: true })
    .fill("Current decision reason");
  await page
    .getByRole("button", { name: "Save registration decision", exact: true })
    .click();
  await expect(
    page.getByText(/Current revision 3 · status active · allowance 60 minutes/),
  ).toBeVisible();
  await other.getByLabel("New extra minutes", { exact: true }).fill("40");
  await other
    .getByLabel("Staff only · Decision reason", { exact: true })
    .fill("Retained stale decision reason");
  await other
    .getByRole("button", { name: "Save registration decision", exact: true })
    .click();
  await expect(
    other.getByRole("alert", { name: "Sitting request error" }),
  ).toBeFocused();
  await expect(
    other.getByLabel("New extra minutes", { exact: true }),
  ).toHaveValue("40");
  await expect(
    other.getByLabel("Staff only · Decision reason", { exact: true }),
  ).toHaveValue("Retained stale decision reason");
  await other
    .getByRole("button", { name: "Refresh registration status", exact: true })
    .click();
  await expect(
    other.getByText(
      /Current revision 3 · status active · allowance 60 minutes/,
    ),
  ).toBeVisible();
  await expect(
    other.getByLabel("New extra minutes", { exact: true }),
  ).toHaveValue("40");
  await other.close();
});
test("permanent cancellation survives an uncertain response and narrow keyboard use", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await login(page);
  await manage(page, "Cancellation workshop");
  await expect(
    page.getByRole("button", { name: "Cancel sitting", exact: true }),
  ).toBeEnabled();
  await loseOnce(page, "**/cancellation", "PUT");
  await page
    .getByRole("button", { name: "Cancel sitting", exact: true })
    .focus();
  page.once("dialog", (d) => d.accept());
  await page.keyboard.press("Enter");
  await retry(page);
  await expect(
    page.getByText("Sitting cancelled. Historical registrations remain.", {
      exact: true,
    }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Cancel sitting", exact: true }),
  ).toBeDisabled();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
});
test("replacement retains publication but never copies registrations or allowances", async ({
  page,
}) => {
  await login(page);
  await manage(page, "Replacement workshop");
  await expect(
    page.getByRole("button", { name: /Inspect registration/ }),
  ).toHaveCount(1);
  const opening = new Date(Date.now() + 6 * 86400000)
      .toISOString()
      .slice(0, 16),
    closing = new Date(Date.now() + 6 * 86400000 + 7200000)
      .toISOString()
      .slice(0, 16);
  await page
    .getByLabel("Replacement display timezone", { exact: true })
    .fill("UTC");
  await page.getByLabel("Replacement opens at", { exact: true }).fill(opening);
  await page.getByLabel("Replacement closes at", { exact: true }).fill(closing);
  await loseOnce(page, "**/reschedule", "POST");
  page.once("dialog", (d) => d.accept());
  await page
    .getByRole("button", { name: "Create replacement sitting", exact: true })
    .click();
  await retry(page);
  await expect(
    page.getByRole("heading", { name: "Replacement recorded", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Open replacement sitting", exact: true })
    .click();
  await expect(
    page.getByText("No registrations on this page.", { exact: true }),
  ).toBeVisible();
  await page
    .getByLabel("Staff only · Registration CSV", { exact: true })
    .fill(
      `${header}\n${process.env.ASSESSMENT_BROWSER_REPLACEMENT_REG},${candidate},0,\n`,
    );
  await page
    .getByRole("button", { name: "Preview registrations", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "CSV ready to commit", exact: true }),
  ).toBeVisible();
  page.once("dialog", (d) => d.accept());
  await page
    .getByRole("button", { name: "Commit registrations", exact: true })
    .click();
  await expect(
    page.getByRole("heading", {
      name: "Registration batch acknowledged",
      exact: true,
    }),
  ).toBeVisible();
  await inspect(page, process.env.ASSESSMENT_BROWSER_REPLACEMENT_REG!);
  await expect(
    page.getByText(/Current revision 1 · status active · allowance 30 minutes/),
  ).toBeVisible();
});
test("tenant and candidate views cannot expose private staff reasons or controls", async ({
  page,
}) => {
  await login(page);
  await page
    .getByLabel("Institution", { exact: true })
    .selectOption(process.env.ASSESSMENT_BROWSER_OTHER_TENANT!);
  await page
    .getByRole("button", { name: "Manage sittings", exact: true })
    .click();
  await expect(
    page.getByText("No sittings on this page.", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await login(page, process.env.ASSESSMENT_BROWSER_CANDIDATE_EMAIL!);
  await expect(
    page.getByRole("heading", { name: "My invitations", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Manage sittings", exact: true }),
  ).toHaveCount(0);
  await expect(page.locator("body")).not.toContainText("PRIVATE_");
  await page
    .getByRole("button", {
      name: "View invitation: Registration workshop",
      exact: true,
    })
    .click();
  await expect(page.getByText("60 minutes", { exact: true })).toBeVisible();
  await expect(page.locator("body")).not.toContainText("PRIVATE_");
});

test("read interruptions preserve a staff decision proposal for explicit refresh", async ({
  page,
}) => {
  await login(page);
  await manage(page, "Registration workshop");
  await inspect(page, one);
  await page.getByLabel("New extra minutes", { exact: true }).fill("35");
  await page
    .getByLabel("Staff only · Decision reason", { exact: true })
    .fill("Retain this unsubmitted proposal");
  await loseOnce(page, "**/registrations/*/status", "GET");
  await page
    .getByRole("button", { name: "Refresh registration status", exact: true })
    .click();
  await expect(
    page.getByRole("alert", { name: "Sitting request error" }),
  ).toBeFocused();
  await expect(
    page.getByLabel("New extra minutes", { exact: true }),
  ).toHaveValue("35");
  await expect(
    page.getByLabel("Staff only · Decision reason", { exact: true }),
  ).toHaveValue("Retain this unsubmitted proposal");
  await page
    .getByRole("button", { name: "Refresh registration status", exact: true })
    .click();
  await expect(
    page.getByText(/Current revision 3 · status active · allowance 60 minutes/),
  ).toBeVisible();
  await expect(
    page.getByLabel("New extra minutes", { exact: true }),
  ).toHaveValue("35");
  let lost = false;
  await page.route("**/exam-sittings/*", async (route) => {
    if (!lost && route.request().method() === "GET") {
      lost = true;
      expect((await route.fetch()).status()).toBe(200);
      await route.abort("connectionfailed");
    } else await route.continue();
  });
  await page
    .getByRole("button", { name: "Refresh sitting data", exact: true })
    .click();
  await expect(
    page.getByRole("alert", { name: "Sitting request error" }),
  ).toBeFocused();
  await expect(
    page.getByLabel("Staff only · Decision reason", { exact: true }),
  ).toHaveValue("Retain this unsubmitted proposal");
  await page
    .getByRole("button", { name: "Refresh sitting data", exact: true })
    .click();
  await expect(
    page.getByRole("region", { name: "Sitting management" }),
  ).toHaveAttribute("aria-busy", "false");
  await expect(
    page.getByLabel("New extra minutes", { exact: true }),
  ).toHaveValue("35");
});
