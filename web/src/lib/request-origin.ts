/**
 * The address the visitor used. Behind the reverse proxy `request.url` is the container's own
 * (`http://0.0.0.0:3000`), so the proxy's headers decide. The answer only goes back to the same
 * visitor, uncached, so a made-up header misleads nobody else.
 */
export function siteOrigin(request: Request): string {
  const url = new URL(request.url);
  const first = (name: string) => request.headers.get(name)?.split(",")[0].trim();
  const host = first("x-forwarded-host") || first("host") || url.host;
  const proto = first("x-forwarded-proto") === "https" || (!first("x-forwarded-proto") && url.protocol === "https:") ? "https" : "http";
  try {
    return new URL(`${proto}://${host}`).origin;
  } catch {
    return url.origin;
  }
}
