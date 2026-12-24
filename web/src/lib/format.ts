import { timeZone } from "./time-zone";

export const DOMAIN_LABELS = {
  company: "회사",
  "personal-dev": "개인 개발",
  study: "공부",
  life: "생활",
} as const;

/** Korean name of a memory domain; `unknown` is memories with no domain yet. */
export function domainLabel(domain: string): string {
  if (Object.hasOwn(DOMAIN_LABELS, domain)) {
    return DOMAIN_LABELS[domain as keyof typeof DOMAIN_LABELS];
  }
  return domain === "unknown" ? "미분류" : domain;
}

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

/** `2026-11-18 12:45` in the server's time zone; "-" when empty or invalid. */
export function formatDateTime(iso: string | null | undefined): string {
  const date = parse(iso);
  if (!date) return "-";
  const p = Object.fromEntries(
    partsFormat(timeZone()).formatToParts(date).map((part) => [part.type, part.value]),
  );
  return `${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute}`;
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

const BYTE_UNITS = ["KB", "MB", "GB", "TB"];

/** `512 B`, `1.2 KB`, `34 MB` (1 KB = 1024 B); one decimal under 10; "-" for null or undefined. */
export function formatBytes(bytes: number | null | undefined): string {
  if (bytes == null || !Number.isFinite(bytes) || bytes < 0) return "-";
  if (bytes < 1024) return `${Math.round(bytes)} B`;
  let value = bytes / 1024;
  let unit = 0;
  // On the rounded value, so 1023.7 MB reads "1.0 GB" and not "1,024 MB".
  while (Math.round(value) >= 1024 && unit < BYTE_UNITS.length - 1) {
    value /= 1024;
    unit += 1;
  }
  // Rounded first, so 9.96 reads "10 KB" and not "10.0 KB".
  const text = value < 9.95 ? value.toFixed(1) : NUMBER.format(Math.round(value));
  return `${text} ${BYTE_UNITS[unit]}`;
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
