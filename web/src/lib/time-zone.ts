/**
 * The time zone every time on screen is shown in: the server's (FOLIO_TIMEZONE), not the browser's,
 * because the day the standup and the activity belong to is cut there too. It arrives with
 * `/api/me`; the app shell then draws the screen again when it differs from the default.
 */
export const DEFAULT_TIMEZONE = "Asia/Seoul";

let zone = DEFAULT_TIMEZONE;

export function timeZone(): string {
  return zone;
}

export function setTimeZone(next: string | null | undefined): void {
  if (!next) return; // Intl would quietly take the browser's own zone.
  try {
    new Intl.DateTimeFormat("en-US", { timeZone: next });
    zone = next;
  } catch {
    // A zone this browser does not know: keep the one in use rather than break every screen.
  }
}
