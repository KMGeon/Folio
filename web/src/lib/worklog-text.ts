import type { WorkEntry, WorklogDay } from "@/lib/api/memory";

import { dateLabel } from "./format";

/**
 * How the days, times and lengths of the 한 일 screen are written, and the whole day as plain text.
 * Days are the server's `YYYY-MM-DD`; times are told in the zone of the answer, which is where its days are cut.
 */

const weekdays = {
  long: new Intl.DateTimeFormat("ko-KR", { weekday: "long", timeZone: "UTC" }),
  short: new Intl.DateTimeFormat("ko-KR", { weekday: "short", timeZone: "UTC" }),
};

/** "수요일", or "수". */
export function weekday(day: string, length: keyof typeof weekdays = "long"): string {
  return weekdays[length].format(Date.parse(`${day}T00:00:00Z`));
}

/** The day `n` days later (earlier when negative). */
export function shiftDay(day: string, n: number): string {
  return new Date(Date.parse(`${day}T00:00:00Z`) + n * 86_400_000).toISOString().slice(0, 10);
}

/** The Monday of the week that holds `day`. */
export function mondayOf(day: string): string {
  return shiftDay(day, -((new Date(`${day}T00:00:00Z`).getUTCDay() + 6) % 7));
}

/** The year is left out by the calendar of the answer, not of this computer. Ten o'clock UTC is that same day from Hawaii to New Zealand. */
const dateOf = (day: string, today: string) => dateLabel(day, new Date(`${today}T10:00:00Z`));

/** "12월 30일 수요일" (with the year when it is not this year). */
export function dayTitle(day: string, today: string): string {
  return `${dateOf(day, today)} ${weekday(day)}`;
}

/** "12월 28일 – 1월 3일", from its Monday. */
export function weekTitle(monday: string, today: string): string {
  const sunday = shiftDay(monday, 6);
  return `${dateOf(monday, today)} – ${dateOf(sunday, sunday)}`;
}

/** "1시간 20분". */
export function spell(minutes: number): string {
  const [h, m] = [Math.floor(minutes / 60), minutes % 60];
  return [h ? `${h}시간` : "", m || !h ? `${m}분` : ""].filter(Boolean).join(" ");
}

/** "14:20" in the zone `zone`. */
export function timeIn(at: string | number, zone: string): string {
  return new Date(at).toLocaleTimeString("en-GB", { timeZone: zone, hour: "2-digit", minute: "2-digit" });
}

/** "10:02–11:20", or "10:02" for a moment. */
export function timeSpan({ start, end }: Pick<WorkEntry, "start" | "end">, zone: string): string {
  const [from, to] = [timeIn(start, zone), timeIn(end, zone)];
  return from === to ? from : `${from}–${to}`;
}

export const NOT_FINISHED = "안 끝남";

/** The whole day as plain text, ready to paste into a chat or a report. */
export function dayText(day: WorklogDay): string {
  const work = day.entries.map((e) => {
    const came = [...e.outputs, ...(e.is_done ? [] : [NOT_FINISHED])].join(", ");
    return `${timeSpan(e, day.timezone)} ${e.repo ? `[${e.repo}] ` : ""}${e.title}${came ? ` (${came})` : ""}`;
  });
  const part = (title: string, lines: string[]) => (lines.length ? ["", title, ...lines.map((line) => `- ${line}`)] : []);
  return [
    dayTitle(day.day, day.today),
    ...day.summary,
    ...part("한 일", work),
    ...part("남은 일", day.todos.map((p) => p.text)),
    ...part("정한 것", day.decisions.map((p) => p.text)),
  ].join("\n");
}
