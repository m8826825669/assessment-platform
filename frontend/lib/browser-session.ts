import { createHash } from "node:crypto";
import { NextRequest } from "next/server";

// This marker binds in-memory work to one cookie session. It is not a credential.
export function sessionMarker(token: string) {
  return createHash("sha256").update(token).digest("hex");
}
export function browserProfile(request: NextRequest) {
  const configured = process.env.ASSESSMENT_WEB_ORIGIN;
  // Next normalizes loopback URLs to localhost. Retain the original Host only
  // for the loopback-only fallback; public origins always need configuration.
  const origin = new URL(
    configured ??
      `${request.nextUrl.protocol}//${request.headers.get("host") ?? request.nextUrl.host}`,
  );
  const loopback = ["localhost", "127.0.0.1", "[::1]"].includes(
    origin.hostname,
  );
  if (
    origin.username ||
    origin.password ||
    origin.pathname !== "/" ||
    origin.search ||
    origin.hash ||
    (origin.protocol !== "https:" &&
      !(origin.protocol === "http:" && loopback)) ||
    (!configured && !loopback)
  )
    throw new Error("Configure the public HTTPS web origin");
  return {
    origin: origin.origin,
    secure: origin.protocol === "https:",
    cookie:
      origin.protocol === "https:"
        ? "__Host-assessment_session"
        : "assessment_session_dev",
  };
}
export function trustedBrowserRequest(request: NextRequest, origin: string) {
  const supplied = request.headers.get("origin");
  return (
    request.headers.get("x-assessment-request") === "1" &&
    request.headers.get("sec-fetch-site") !== "cross-site" &&
    (supplied === origin ||
      (!supplied && ["GET", "HEAD"].includes(request.method)))
  );
}
export function cookieValue(request: NextRequest, name: string) {
  const values = request.cookies.getAll(name);
  return values.length === 1 && /^[A-Za-z0-9_-]{43}$/.test(values[0].value)
    ? values[0].value
    : "";
}
export function sessionCookie(
  name: string,
  token: string,
  secure: boolean,
  maxAge: number,
) {
  return `${name}=${token}; Path=/; HttpOnly; SameSite=Strict; Max-Age=${maxAge}${secure ? "; Secure" : ""}`;
}
