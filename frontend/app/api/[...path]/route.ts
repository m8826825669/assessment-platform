import { NextRequest } from "next/server";
import {
  browserProfile,
  cookieValue,
  sessionCookie,
  sessionMarker,
  trustedBrowserRequest,
} from "../../../lib/browser-session";
export const dynamic = "force-dynamic";
// Fixed operator-configured upstream; never accept a browser-provided destination.
async function proxy(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  const { path } = await context.params;
  if (path[0] !== "v1" || path.some((p) => !/^[a-zA-Z0-9_-]+$/.test(p)))
    return new Response(null, { status: 404 });
  let profile;
  try {
    profile = browserProfile(request);
  } catch {
    return Response.json(
      { code: "browser_configuration" },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }
  if (!trustedBrowserRequest(request, profile.origin))
    return Response.json(
      { code: "browser_origin_denied" },
      { status: 403, headers: { "Cache-Control": "no-store" } },
    );
  const login = path.join("/") === "v1/auth/login" && request.method === "POST";
  const restore = path.join("/") === "v1/auth/me" && request.method === "GET";
  const logout =
    path.join("/") === "v1/auth/logout" && request.method === "POST";
  const token = cookieValue(request, profile.cookie);
  if (
    !login &&
    (!token ||
      (!restore &&
        request.headers.get("x-assessment-session") !== sessionMarker(token)))
  )
    return Response.json(
      { code: "browser_session_ended" },
      { status: 401, headers: { "Cache-Control": "no-store" } },
    );
  let base: URL;
  try {
    base = new URL(
      process.env.ASSESSMENT_API_ORIGIN ?? "http://127.0.0.1:8000",
    );
  } catch {
    return new Response(null, {
      status: 503,
      headers: { "Cache-Control": "no-store" },
    });
  }
  if (
    !["http:", "https:"].includes(base.protocol) ||
    base.username ||
    base.password ||
    base.pathname !== "/" ||
    base.search ||
    base.hash
  )
    return new Response(null, {
      status: 503,
      headers: { "Cache-Control": "no-store" },
    });
  const headers = new Headers();
  for (const name of ["content-type", "idempotency-key"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  if (!login) headers.set("Authorization", `Bearer ${token}`);
  const isBody = !["GET", "HEAD"].includes(request.method);
  const limit = path.includes("media") ? 8 * 1024 * 1024 : 2 * 1024 * 1024;
  const reader = isBody ? request.body?.getReader() : null;
  const chunks: Uint8Array[] = [];
  let size = 0;
  if (reader) {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.length;
      if (size > limit) {
        await reader.cancel();
        return Response.json(
          { code: "body_too_large" },
          { status: 413, headers: { "Cache-Control": "no-store" } },
        );
      }
      chunks.push(value);
    }
  }
  const body = isBody ? new Uint8Array(size) : undefined;
  let offset = 0;
  for (const chunk of chunks) {
    body!.set(chunk, offset);
    offset += chunk.length;
  }
  try {
    const upstream = await fetch(
      new URL("api/" + path.join("/") + request.nextUrl.search, base),
      {
        method: request.method,
        headers,
        body,
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.timeout(120000),
      },
    );
    const outgoing = new Headers({
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
    });
    for (const name of [
      "content-type",
      "content-disposition",
      "x-request-id",
    ]) {
      const value = upstream.headers.get(name);
      if (value) outgoing.set(name, value);
    }
    if (login && upstream.ok) {
      const result = await upstream.json();
      if (
        !/^[A-Za-z0-9_-]{43}$/.test(result.access_token) ||
        !Number.isInteger(result.expires_in) ||
        result.expires_in < 1 ||
        result.expires_in > 86400
      )
        throw new Error("Invalid session response");
      outgoing.set(
        "Set-Cookie",
        sessionCookie(
          profile.cookie,
          result.access_token,
          profile.secure,
          result.expires_in,
        ),
      );
      return Response.json(
        {
          browser_session: sessionMarker(result.access_token),
          expires_in: result.expires_in,
        },
        { headers: outgoing },
      );
    }
    if (!login && (upstream.status === 401 || logout))
      outgoing.set(
        "Set-Cookie",
        sessionCookie(profile.cookie, "", profile.secure, 0),
      );
    if (restore && upstream.ok) {
      return Response.json(
        { browser_session: sessionMarker(token) },
        { headers: outgoing },
      );
    }
    return new Response(upstream.body, {
      status: upstream.status,
      headers: outgoing,
    });
  } catch {
    const failureHeaders = new Headers({ "Cache-Control": "no-store" });
    if (logout)
      failureHeaders.set(
        "Set-Cookie",
        sessionCookie(profile.cookie, "", profile.secure, 0),
      );
    return Response.json(
      { code: "upstream_unavailable" },
      { status: 503, headers: failureHeaders },
    );
  }
}
export { proxy as GET, proxy as POST, proxy as PUT, proxy as PATCH };
