import { afterEach, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";
import { GET, POST } from "../app/api/[...path]/route";
import { sessionMarker } from "../lib/browser-session";
const token = "a".repeat(43),
  marker = sessionMarker(token);
afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});
async function call(
  path = "auth/me",
  method = "GET",
  extra: Record<string, string | undefined> = {},
  origin = "http://localhost",
) {
  const headers = {
    "X-Assessment-Request": "1",
    "X-Assessment-Session": marker,
    Cookie: `assessment_session_dev=${token}`,
    ...(method === "POST" ? { Origin: origin } : {}),
    ...Object.fromEntries(
      Object.entries(extra).filter(
        (entry): entry is [string, string] => entry[1] !== undefined,
      ),
    ),
  };
  return (method === "POST" ? POST : GET)(
    new NextRequest(`${origin}/api/v1/${path}`, {
      method,
      headers,
      ...(method === "POST" ? { body: "{}" } : {}),
    }),
    { params: Promise.resolve({ path: ["v1", ...path.split("/")] }) },
  );
}
it("rejects traversal before upstream access", async () => {
  const upstream = vi.fn();
  vi.stubGlobal("fetch", upstream);
  expect((await call("../secret")).status).toBe(404);
  expect(upstream).not.toHaveBeenCalled();
});
it("exchanges the backend secret for an HttpOnly expiring secure host cookie", async () => {
  vi.stubEnv("ASSESSMENT_WEB_ORIGIN", "https://exam.example.test");
  const upstream = vi
    .fn()
    .mockResolvedValue(
      Response.json(
        { access_token: token, expires_in: 3600 },
        { headers: { "Set-Cookie": "injected=bad" } },
      ),
    );
  vi.stubGlobal("fetch", upstream);
  const response = await call(
    "auth/login",
    "POST",
    { Authorization: "Bearer attacker", "X-Forwarded-Host": "evil.test" },
    "https://exam.example.test",
  );
  expect(await response.json()).toEqual({
    browser_session: marker,
    expires_in: 3600,
  });
  expect(response.headers.get("set-cookie")).toBe(
    `__Host-assessment_session=${token}; Path=/; HttpOnly; SameSite=Strict; Max-Age=3600; Secure`,
  );
  expect(response.headers.get("cache-control")).toBe("no-store");
  const [url, options] = upstream.mock.calls[0];
  expect(url.href).toBe("http://127.0.0.1:8000/api/v1/auth/login");
  for (const name of ["authorization", "cookie", "x-forwarded-host"])
    expect(options.headers.get(name)).toBeNull();
});
it("restores only after backend validation and never renews cookie age", async () => {
  const upstream = vi
    .fn()
    .mockResolvedValue(Response.json({ user_id: "test-user" }));
  vi.stubGlobal("fetch", upstream);
  const response = await call("auth/me", "GET", { "X-Assessment-Session": "" });
  expect(await response.json()).toEqual({ browser_session: marker });
  expect(response.headers.get("set-cookie")).toBeNull();
  expect(upstream.mock.calls[0][1].headers.get("authorization")).toBe(
    `Bearer ${token}`,
  );
});
it.each([
  { Origin: "https://evil.test" },
  { Origin: "null" },
  { Origin: "" },
  { "X-Assessment-Request": "" },
  { "Sec-Fetch-Site": "cross-site" },
])("blocks CSRF before backend access: %j", async (extra) => {
  const upstream = vi.fn();
  vi.stubGlobal("fetch", upstream);
  expect((await call("auth/logout", "POST", extra)).status).toBe(403);
  expect(upstream).not.toHaveBeenCalled();
});
it.each([
  { "X-Assessment-Request": "" },
  { "Sec-Fetch-Site": "cross-site" },
  { Origin: "https://evil.test" },
])("blocks cross-origin reads: %j", async (extra) => {
  const upstream = vi.fn();
  vi.stubGlobal("fetch", upstream);
  expect((await call("auth/me", "GET", extra)).status).toBe(403);
  expect(upstream).not.toHaveBeenCalled();
});
it.each(["", "assessment_session_dev=bad"])(
  "rejects absent/malformed cookie",
  async (cookie) => {
    const upstream = vi.fn();
    vi.stubGlobal("fetch", upstream);
    expect(
      (
        await call("auth/me", "GET", {
          Cookie: cookie,
          Authorization: `Bearer ${token}`,
        })
      ).status,
    ).toBe(401);
    expect(upstream).not.toHaveBeenCalled();
  },
);
it("fences stale tab writes without clearing a replacement session", async () => {
  const upstream = vi.fn();
  vi.stubGlobal("fetch", upstream);
  const response = await call("auth/logout", "POST", {
    "X-Assessment-Session": "old-session",
  });
  expect(response.status).toBe(401);
  expect(response.headers.get("set-cookie")).toBeNull();
  expect(upstream).not.toHaveBeenCalled();
});
it("clears expired/revoked backend sessions", async () => {
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValue(
        Response.json({ code: "invalid_session" }, { status: 401 }),
      ),
  );
  const response = await call();
  expect(response.status).toBe(401);
  expect(response.headers.get("set-cookie")).toContain("Max-Age=0");
});
it.each([false, true])(
  "logout clears cookie including upstream failure %s",
  async (failure) => {
    const upstream = failure
      ? vi.fn().mockRejectedValue(new Error("private DSN"))
      : vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", upstream);
    const response = await call("auth/logout", "POST");
    expect(response.status).toBe(failure ? 503 : 204);
    expect(response.headers.get("set-cookie")).toContain("Max-Age=0");
    expect(await response.text()).not.toContain("private DSN");
  },
);
it("rejects invalid backend login payload without exposing it", async () => {
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValue(
        Response.json({ access_token: "private", expires_in: 999999 }),
      ),
  );
  const response = await call("auth/login", "POST");
  expect(response.status).toBe(503);
  expect(await response.text()).not.toContain("private");
  expect(response.headers.get("set-cookie")).toBeNull();
});
it("requires explicit public HTTPS origin", async () => {
  expect(
    (await call("auth/me", "GET", {}, "http://public.example.test")).status,
  ).toBe(503);
});
it("contains invalid upstream configuration", async () => {
  vi.stubEnv("ASSESSMENT_API_ORIGIN", "invalid");
  expect((await call()).status).toBe(503);
});

it("retains the original loopback Host when Next normalizes nextUrl", async () => {
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValue(
        Response.json({ access_token: token, expires_in: 3600 }),
      ),
  );
  const response = await call(
    "auth/login",
    "POST",
    { Host: "127.0.0.1:3000", Origin: "http://127.0.0.1:3000" },
    "http://localhost:3000",
  );
  expect(response.status).toBe(200);
});
