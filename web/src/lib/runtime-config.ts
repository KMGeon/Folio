/**
 * Deployment settings the web reads at request time (never at build time, so one image
 * runs anywhere). Call only after `connection()` so the value is not baked into a
 * prerendered page.
 */

/**
 * `FOLIO_INBOX_SIGNAL_URL`: the inbox signal on the server's Tailscale address, e.g.
 * `http://100.64.0.1:8788/mcp/inbox/signal`. Unset means this deployment has no signal.
 * A value that is not an http(s) URL is a configuration error and throws.
 */
export function inboxSignalUrl(env: Record<string, string | undefined> = process.env): string | null {
  const raw = env.FOLIO_INBOX_SIGNAL_URL?.trim();
  if (!raw) return null;
  let url: URL;
  try {
    url = new URL(raw);
  } catch {
    throw new Error("FOLIO_INBOX_SIGNAL_URL is not a URL");
  }
  if (url.protocol !== "http:" && url.protocol !== "https:") {
    throw new Error("FOLIO_INBOX_SIGNAL_URL must be http or https");
  }
  return url.toString();
}
