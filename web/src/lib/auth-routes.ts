/** Where a signed-in visitor lands when there is no usable `next`: the home screen. */
export const HOME_PATH = "/home";

/** The session cookie the server sets after Google sign-in (httpOnly, so only its presence is visible). */
export const SESSION_COOKIE = "folio_session";

/** Pages a visitor may open without a session: both show the same sign-in screen. */
const PUBLIC_PATHS = new Set(["/", "/login"]);

/** The public site (app/(site)): these pages and everything under them, pictures included. */
const PUBLIC_SECTIONS = ["/docs", "/use-cases", "/pricing", "/status"];

function isPublic(pathname: string): boolean {
  return PUBLIC_PATHS.has(pathname) || PUBLIC_SECTIONS.some((s) => pathname === s || pathname.startsWith(`${s}/`));
}

/**
 * Returns `raw` only when it is a path on this site (other than /login and the
 * server's own /api and /memory addresses), otherwise HOME_PATH. Guards the
 * `next` query against open redirects.
 */
export function safeNextPath(raw: string | null | undefined): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//") || raw.startsWith("/\\")) {
    return HOME_PATH;
  }
  const base = "http://folio.invalid";
  let url: URL;
  try {
    url = new URL(raw, base);
  } catch {
    return HOME_PATH;
  }
  const p = url.pathname;
  if (url.origin !== base || p === "/login" || /^\/(api|memory)(\/|$)/.test(p)) {
    return HOME_PATH;
  }
  return url.pathname + url.search + url.hash;
}

export function loginPath(nextPath: string): string {
  return `/login?next=${encodeURIComponent(nextPath)}`;
}

/** The server address that starts Google sign-in and comes back to `next` afterwards. */
export function googleStartPath(next: string | null | undefined): string {
  return `/api/auth/google/start?next=${encodeURIComponent(safeNextPath(next))}`;
}

/**
 * The redirect the proxy applies before a page renders, or null to let the
 * request through. `hasSession` is only whether the cookie is there: an expired
 * cookie still passes, and the app shell shows the sign-in screen when the
 * server answers 401.
 */
export function authRedirect(pathname: string, search: string, hasSession: boolean): string | null {
  if (hasSession) {
    return pathname === "/" ? HOME_PATH : null;
  }
  if (isPublic(pathname)) {
    return null;
  }
  return loginPath(pathname + search);
}
