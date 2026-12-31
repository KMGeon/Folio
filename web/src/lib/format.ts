import { timeZone } from "./time-zone";

const formats = new Map<string, Intl.DateTimeFormat>();

function partsFormat(zone: string): Intl.DateTimeFormat {
  let format = formats.get(zone);
  if (!format) {
    format = new Intl.DateTimeFormat("en-CA", {
      timeZone: zone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
    });
    formats.set(zone, format);
  }
  return format;
}

function parse(iso: string | null | undefined): Date | null {
  if (!iso) return null;
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? null : date;
}

/**
 * What the server's clock shows at `at`, as if that clock were UTC: whole days and hours of it are
 * plain arithmetic, and `getUTC…` of a Date reads its parts.
 */
export function wallClock(at: number): number {
  const p = Object.fromEntries(partsFormat(timeZone()).formatToParts(at).map((part) => [part.type, Number(part.value)]));
  return Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute) + (((at % 60_000) + 60_000) % 60_000);
}

/** `2026-11-18 12:45` in the server's time zone; "-" when empty or invalid. */
export function formatDateTime(iso: string | null | undefined): string {
  const date = parse(iso);
  if (!date) return "-";
  const p = Object.fromEntries(
    partsFormat(timeZone()).formatToParts(date).map((part) => [part.type, part.value]),
  );
  return `${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute}`;
}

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
  return dateLabel(day, now);
}

/** "12월 5일" (with the year when it is not this year). */
export function dateLabel(day: string, now: Date): string {
  const [y, m, d] = day.split("-").map(Number);
  const label = `${m}월 ${d}일`;
  return String(y) === calendarDay(now).slice(0, 4) ? label : `${y}년 ${label}`;
}

/** "방금", "3분 전", "2시간 전", "5일 전"; "-" when empty or invalid. */
export function formatRelative(
  iso: string | null | undefined,
  now: Date | number = Date.now(),
): string {
  const date = parse(iso);
  if (!date) return "-";
  const seconds = Math.floor((new Date(now).getTime() - date.getTime()) / 1000);
  if (seconds < 60) return "방금";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}분 전`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}시간 전`;
  return `${Math.floor(hours / 24)}일 전`;
}

const NUMBER = new Intl.NumberFormat("en-US");

/** Thousands separators; "-" for null or undefined. */
export function formatNumber(n: number | null | undefined): string {
  return n == null ? "-" : NUMBER.format(n);
}

const [ROUNDED, ROUGH] = [0, 1].map((digits) => new Intl.NumberFormat("ko-KR", { notation: "compact", maximumFractionDigits: digits, useGrouping: true }));

/** "1.5억", "2,484만", "8,120": a number too long to read, where its size matters more than its last digits. */
export function formatCompact(n: number): string {
  if (n < 10_000) return formatNumber(Math.round(n));
  // 만, 억 and 조 are four digits apart. From 100 of them on, a decimal says nothing.
  return (n / 10_000 ** Math.floor(Math.log10(n) / 4) >= 100 ? ROUNDED : ROUGH).format(n);
}

/** "$73.65", "$1,204", "$0.01 미만"; "-" when the price is not known. */
export function formatUsd(n: number | null | undefined): string {
  if (n == null) return "-";
  if (n > 0 && n < 0.01) return "$0.01 미만";
  return `$${n === 0 || n >= 100 ? NUMBER.format(Math.round(n)) : n.toFixed(2)}`;
}

/** "320ms", "1.8초"; "-" when nothing was timed. */
export function formatMs(ms: number | null | undefined): string {
  if (ms == null) return "-";
  return ms < 1000 ? `${Math.round(ms)}ms` : `${(ms / 1000).toFixed(1)}초`;
}

/** "12%", and "1% 미만" for a part that is there but rounds to nothing. */
export function formatShare(part: number, whole: number): string {
  const share = whole ? (100 * part) / whole : 0;
  return share > 0 && share < 1 ? "1% 미만" : `${Math.round(share)}%`;
}

/** "곧", "12분 뒤", "3시간 뒤", "2일 뒤"; "-" when empty or invalid. */
export function formatUntil(iso: string | null | undefined, now: Date | number = Date.now()): string {
  const at = iso ? Date.parse(iso) : Number.NaN;
  if (Number.isNaN(at)) return "-";
  const minutes = Math.floor((at - new Date(now).getTime()) / 60_000);
  if (minutes < 1) return "곧";
  if (minutes < 60) return `${minutes}분 뒤`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}시간 뒤`;
  return `${Math.floor(hours / 24)}일 뒤`;
}
