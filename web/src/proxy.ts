import { NextResponse, type NextRequest } from "next/server";

import { authRedirect, SESSION_COOKIE } from "@/lib/auth-routes";

/**
 * Sends visitors without a session cookie to /login before a private page renders.
 * Only the cookie's presence is checked here; the server decides whether it is valid.
 */
export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const target = authRedirect(pathname, search, request.cookies.has(SESSION_COOKIE));
  return target ? NextResponse.redirect(new URL(target, request.url)) : NextResponse.next();
}

export const config = {
  matcher: [
    // Everything except /api and /memory (the server checks its own session or token),
    // Next.js internals, and static asset files at the site root (icons, images, styles, scripts).
    // Only the root: a nested route such as /pages/topic/node.js stays protected.
    // /llms.txt is a page for signed-in visitors, not a static asset.
    "/((?!api(?:/|$)|memory(?:/|$)|_next/static|_next/image|(?!llms\\.txt$)[^/]+\\.(?:svg|png|jpg|jpeg|gif|webp|ico|css|js|map|txt|woff|woff2)$).*)",
  ],
};
