import { expect, test, Page } from "@playwright/test";
const env = process.env,
  tenant = env.ASSESSMENT_BROWSER_TENANT!,
  other = env.ASSESSMENT_BROWSER_OTHER_TENANT!;
const sitting = env.ASSESSMENT_BROWSER_MAIL_SITTING!,
  registration = env.ASSESSMENT_BROWSER_MAIL_REG!,
  uncertainReg = env.ASSESSMENT_BROWSER_MAIL_UNCERTAIN_REG!,
  email = env.ASSESSMENT_BROWSER_MAIL_EMAIL!;
test.beforeAll(() => {
  if (
    env.ASSESSMENT_MAIL_BROWSER_GATE !== "1" ||
    !tenant ||
    !registration ||
    !email
  )
    throw new Error(
      "Run scripts/verify_invitation_mail_browser.py with disposable PostgreSQL.",
    );
});
async function login(page: Page, account = "candidate@example.test") {
  await page.goto("/");
  await page.getByLabel("Email address", { exact: true }).fill(account);
  await page
    .getByLabel("Password", { exact: true })
    .fill(env.ASSESSMENT_BROWSER_PASSWORD!);
  await page.getByRole("button", { name: /^Sign in to workspace/ }).click();
  await expect(
    page.getByRole("button", { name: "Sign out", exact: true }),
  ).toBeVisible();
  if (account === "candidate@example.test") {
    await page.getByLabel("Institution", { exact: true }).selectOption(tenant);
    await page
      .getByRole("button", { name: "Invitation email", exact: true })
      .click();
    await expect(
      page.getByRole("heading", { name: "Invitation email", exact: true }),
    ).toBeVisible();
  }
}
async function select(page: Page, id = registration) {
  await page.getByLabel("Email sitting", { exact: true }).selectOption(sitting);
  await page.getByLabel("Email registration", { exact: true }).selectOption(id);
  await expect(
    page.getByRole("heading", {
      name: "Institution confirmation",
      exact: true,
    }),
  ).toBeVisible();
}
async function loseOnce(page: Page, pattern: string, method: string) {
  let lost = false;
  const bodies: string[] = [];
  await page.route(pattern, async (route) => {
    if (route.request().method() === method) {
      bodies.push(route.request().postData()!);
      if (!lost) {
        lost = true;
        expect((await route.fetch()).status()).toBe(200);
        await route.abort("connectionfailed");
        return;
      }
    }
    await route.continue();
  });
  return bodies;
}
async function retry(page: Page) {
  await expect(
    page.getByRole("alert", { name: "Invitation email error" }),
  ).toBeFocused();
  await page
    .getByRole("button", { name: "Retry same email request", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Retry same email request", exact: true }),
  ).toHaveCount(0);
}
test("offline check, exact lost-response retries, queue discovery and revocation", async ({
  page,
}) => {
  await login(page);
  await select(page);
  await expect(
    page.getByRole("status", { name: "Current email confirmation" }),
  ).toContainText("No applicable");
  const confirmations = await loseOnce(
    page,
    "**/exam-email-recipients/*/decisions/*",
    "PUT",
  );
  await page
    .getByLabel("Exact account email checked offline", { exact: true })
    .fill(email);
  await page
    .getByLabel(
      "I checked this candidate's identity and exact account address offline.",
      { exact: true },
    )
    .check();
  await page
    .getByRole("button", {
      name: "Record institution confirmation",
      exact: true,
    })
    .click();
  await retry(page);
  expect(confirmations).toHaveLength(2);
  expect(confirmations[0]).toBe(confirmations[1]);
  await expect(
    page.getByRole("status", { name: "Current email confirmation" }),
  ).toContainText("confirmation applies");
  const requests = await loseOnce(page, "**/invitation-dispatches/*", "PUT");
  await page
    .getByLabel(
      "Queue this notice for the exact current registration and institution confirmation.",
      { exact: true },
    )
    .check();
  await page
    .getByRole("button", { name: "Queue invitation notice", exact: true })
    .click();
  await retry(page);
  expect(requests).toHaveLength(2);
  expect(requests[0]).toBe(requests[1]);
  await expect(
    page.getByRole("status", { name: "Current dispatch status" }),
  ).toContainText("Queued");
  await expect(
    page.getByRole("button", { name: "Queue invitation notice", exact: true }),
  ).toBeDisabled();
  page.once("dialog", (dialog) => dialog.accept());
  await page
    .getByRole("button", {
      name: "Revoke institution confirmation",
      exact: true,
    })
    .click();
  await expect(
    page.getByRole("status", { name: "Current email confirmation" }),
  ).toContainText("No applicable");
  await page.reload();
  await expect(
    page.getByRole("button", { name: "Sign out", exact: true }),
  ).toBeVisible();
  await page.getByLabel("Institution", { exact: true }).selectOption(tenant);
  await page
    .getByRole("button", { name: "Invitation email", exact: true })
    .click();
  await select(page);
  await expect(
    page.getByRole("button", { name: /^Inspect dispatch / }),
  ).toHaveCount(1);
  await page.getByRole("button", { name: /^Inspect dispatch / }).click();
  await expect(
    page.getByRole("status", { name: "Current dispatch status" }),
  ).toContainText("Queued");
  expect(await page.evaluate(() => localStorage.length)).toBe(0);
});
test("reviewed uncertain outcome has a fenced retry and never becomes an acknowledgement", async ({
  page,
}) => {
  await login(page);
  await select(page, uncertainReg);
  await page
    .getByRole("button", {
      name: `Inspect dispatch ${env.ASSESSMENT_BROWSER_MAIL_DISPATCH}`,
      exact: true,
    })
    .click();
  await expect(
    page.getByRole("status", { name: "Current dispatch status" }),
  ).toContainText("Uncertain");
  await expect(
    page.getByRole("button", { name: "Record reviewed outcome", exact: true }),
  ).toBeDisabled();
  await expect(
    page.getByText("An absent provider log does not prove rejection.", {
      exact: false,
    }),
  ).toBeVisible();
  const resolutions = await loseOnce(
    page,
    "**/invitation-dispatches/*/resolve",
    "POST",
  );
  await page
    .getByLabel(
      "I reviewed provider evidence for this exact dispatch and outcome.",
      { exact: true },
    )
    .check();
  await page
    .getByRole("button", { name: "Record reviewed outcome", exact: true })
    .click();
  await retry(page);
  expect(resolutions).toHaveLength(2);
  expect(resolutions[0]).toBe(resolutions[1]);
  await expect(
    page.getByRole("status", { name: "Current dispatch status" }),
  ).toContainText("not inbox delivery");
  await expect(
    page.getByText("Staff reviewed evidence of acceptance", { exact: false }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Record reviewed outcome", exact: true }),
  ).toHaveCount(0);
});
test("failed refresh disables mutations; denied access clears private forms", async ({
  page,
}) => {
  await login(page);
  await select(page);
  await page
    .getByLabel("Exact account email checked offline", { exact: true })
    .fill("private-sentinel@example.test");
  let fail = true;
  await page.route("**/exam-email-recipients/*/history?*", async (route) =>
    fail
      ? route.fulfill({
          status: 503,
          contentType: "application/problem+json",
          body: JSON.stringify({ code: "service_unavailable" }),
        })
      : route.continue(),
  );
  await page
    .getByRole("button", { name: "Refresh email records", exact: true })
    .click();
  await expect(
    page.getByRole("alert", { name: "Invitation email error" }),
  ).toBeFocused();
  await expect(
    page.getByRole("button", {
      name: "Record institution confirmation",
      exact: true,
    }),
  ).toBeDisabled();
  await expect(
    page.getByLabel("Exact account email checked offline", { exact: true }),
  ).toHaveValue("private-sentinel@example.test");
  fail = false;
  await page
    .getByRole("button", { name: "Refresh email records", exact: true })
    .click();
  await expect(
    page.getByRole("alert", { name: "Invitation email error" }),
  ).toHaveCount(0);
  await page.route("**/invitation-dispatches?*", (route) =>
    route.fulfill({
      status: 403,
      contentType: "application/problem+json",
      body: JSON.stringify({ code: "permission_denied" }),
    }),
  );
  await page
    .getByRole("button", { name: "Refresh email records", exact: true })
    .click();
  await expect(
    page.getByLabel("Exact account email checked offline", { exact: true }),
  ).toHaveCount(0);
  await expect(page.locator("body")).not.toContainText("private-sentinel");
});
test("tenant switch discards local proposals and late protected responses", async ({
  page,
}) => {
  await login(page);
  await select(page);
  await page
    .getByLabel("Exact account email checked offline", { exact: true })
    .fill("tenant-private@example.test");
  page.once("dialog", (dialog) => dialog.dismiss());
  await page.getByLabel("Institution", { exact: true }).selectOption(other);
  await expect(page.getByLabel("Institution", { exact: true })).toHaveValue(
    tenant,
  );
  let release!: () => void;
  const held = new Promise<void>((resolve) => (release = resolve));
  let seen!: () => void;
  const intercepted = new Promise<void>((resolve) => (seen = resolve));
  let delivered!: () => void;
  const completed = new Promise<void>((resolve) => (delivered = resolve));
  await page.route("**/exam-email-recipients/*/history?*", async (route) => {
    const response = await route.fetch();
    seen();
    await held;
    await route.fulfill({ response });
    delivered();
  });
  await page
    .getByRole("button", { name: "Refresh email records", exact: true })
    .click();
  await intercepted;
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByLabel("Institution", { exact: true }).selectOption(other);
  await expect(page.getByLabel("Institution", { exact: true })).toHaveValue(
    other,
  );
  release();
  await completed;
  await page
    .getByRole("button", { name: "Invitation email", exact: true })
    .click();
  await expect(
    page.getByLabel("Email sitting", { exact: true }).locator("option"),
  ).toHaveCount(1);
  await expect(
    page.getByLabel("Exact account email checked offline", { exact: true }),
  ).toHaveCount(0);
  await expect(page.locator("body")).not.toContainText("tenant-private");
});
test("narrow keyboard error recovery and candidate role visibility", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 740 });
  await login(page);
  await select(page);
  await page
    .getByLabel("Exact account email checked offline", { exact: true })
    .fill("UPPER@example.test");
  await page
    .getByLabel(
      "I checked this candidate's identity and exact account address offline.",
      { exact: true },
    )
    .check();
  await page
    .getByRole("button", {
      name: "Record institution confirmation",
      exact: true,
    })
    .click();
  await expect(
    page.getByRole("alert", { name: "Invitation email error" }),
  ).toContainText("exact normalized account address");
  await expect(
    page.getByLabel("Exact account email checked offline", { exact: true }),
  ).toBeEnabled();
  await page
    .getByLabel(
      "I checked this candidate's identity and exact account address offline.",
      { exact: true },
    )
    .uncheck();
  await page
    .getByLabel("Exact account email checked offline", { exact: true })
    .fill("wrong-address@example.test");
  await page
    .getByLabel(
      "I checked this candidate's identity and exact account address offline.",
      { exact: true },
    )
    .focus();
  await page.keyboard.press("Space");
  await page
    .getByRole("button", {
      name: "Record institution confirmation",
      exact: true,
    })
    .focus();
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("alert", { name: "Invitation email error" }),
  ).toBeFocused();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  await expect(page.locator("main")).not.toContainText(
    "wrong-address@example.test",
  );
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await login(page, email);
  await expect(
    page.getByRole("heading", { name: "My invitations", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Invitation email", exact: true }),
  ).toHaveCount(0);
});
