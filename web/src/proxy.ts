import { NextResponse, type NextRequest } from "next/server";

import { authRedirect, SESSION_COOKIE } from "@/lib/auth-routes";
import { chooseLocale, LOCALE_COOKIE, localizedPath } from "@/lib/i18n/locale";

/**
 * Sends visitors without a session cookie to /login before a private page renders.
 * Only the cookie's presence is checked here; the server decides whether it is valid.
 * The landing page and the sign-in screen are answered with the copy in the visitor's language.
 */
export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const target = authRedirect(pathname, search, request.cookies.has(SESSION_COOKIE));
  if (target) return NextResponse.redirect(new URL(target, request.url));

  const locale = chooseLocale(request.cookies.get(LOCALE_COOKIE)?.value, request.headers.get("accept-language"));
  const copy = localizedPath(pathname, locale);
  if (!copy) return NextResponse.next();
  const response = NextResponse.rewrite(new URL(copy + search, request.url));
  // One address, two languages: a shared cache must not hand one visitor's copy to another.
  // (Next.js writes its own Vary over ours, so the page is kept out of shared caches altogether.)
  response.headers.set("Cache-Control", "private, no-cache");
  return response;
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
