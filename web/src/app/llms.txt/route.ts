import { connection } from "next/server";

import { buildLlmsTxt } from "@/lib/api-docs";
import { siteOrigin } from "@/lib/request-origin";

/**
 * Agent-readable API guide. The proxy only lets signed-in visitors reach it
 * (see the matcher in src/proxy.ts), so it is never cached in a shared cache.
 */
export async function GET(request: Request) {
  // Answer at request time, so the private no-store header is what the browser gets.
  await connection();
  // Addresses in the guide are this site's own, whatever domain it runs on.
  return new Response(buildLlmsTxt(siteOrigin(request)), {
    headers: {
      "Content-Type": "text/plain; charset=utf-8",
      "Cache-Control": "private, no-store",
      "X-Robots-Tag": "noindex",
    },
  });
}
