import { ME, type InboxMessage } from "@/lib/api/inbox";
import { formatDateTime } from "@/lib/format";

/** Calendar day (`YYYY-MM-DD`) of a time. */
export function calendarDay(iso: string | Date): string {
  return formatDateTime(typeof iso === "string" ? iso : iso.toISOString()).slice(0, 10);
}

/** `HH:mm` in the server's time zone. */
export function clockTime(iso: string): string {
  return formatDateTime(iso).slice(11, 16);
}

/** "오늘", "어제", or "12월 5일" (with the year when it is not this year). */
export function dayLabel(day: string, now: Date): string {
  const today = calendarDay(now);
  if (day === today) return "오늘";
  if (day === calendarDay(new Date(now.getTime() - 86_400_000))) return "어제";
  const [y, m, d] = day.split("-").map(Number);
  const label = `${m}월 ${d}일`;
  return String(y) === today.slice(0, 4) ? label : `${y}년 ${label}`;
}

export type Day = { day: string; letters: InboxMessage[] };

/**
 * A conversation: letters oldest first (the newest at the bottom, next to the box to
 * write in), split by day. `onlyUnread` keeps the letters nobody has read yet.
 */
export function threadDays(newestFirst: InboxMessage[], onlyUnread = false): Day[] {
  const letters = newestFirst.filter((m) => !onlyUnread || !m.read_at).sort((a, b) => a.id - b.id);
  const days: Day[] = [];
  for (const m of letters) {
    const day = calendarDay(m.created_at);
    const last = days[days.length - 1];
    if (last && last.day === day) last.letters.push(m);
    else days.push({ day, letters: [m] });
  }
  return days;
}

/** Letters the user wrote sit on the right, like one's own messages in a chat. */
export function isMine(m: Pick<InboxMessage, "from_agent">): boolean {
  return m.from_agent === ME;
}

/** Lines and characters past which a letter is folded to its start until opened. */
export const FOLD_LINES = 8;
export const FOLD_CHARS = 600;

export function isLong(body: string): boolean {
  return body.split(/\r?\n/).length > FOLD_LINES || [...body].length > FOLD_CHARS;
}
