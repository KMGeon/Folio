import type { LibraryDoc, LibraryKind, ReadingStatus } from "@/lib/api/library";

import { readingStatus } from "./books";

export interface LibraryFilter {
  q: string;
  kind: LibraryKind | "";
  tag: string;
  /** 책 only: where the reading stands. */
  status?: ReadingStatus | "";
}

/** Lowercased words of the query; a doc matches when every word appears somewhere in it. */
function words(q: string): string[] {
  return q.toLowerCase().split(/\s+/).filter(Boolean);
}

function haystack(doc: LibraryDoc): string {
  return [
    doc.title,
    doc.summary,
    doc.author ?? "",
    doc.source_note ?? "",
    doc.tags.join(" "),
    ...doc.files.flatMap((f) => [f.name, f.body]),
  ]
    .join("\n")
    .toLowerCase();
}

export function filterDocs(docs: LibraryDoc[], f: LibraryFilter): LibraryDoc[] {
  const ws = words(f.q);
  return docs.filter((d) => {
    if (f.kind && d.kind !== f.kind) return false;
    if (f.status && readingStatus(d) !== f.status) return false;
    if (f.tag && !d.tags.some((t) => t.toLowerCase() === f.tag.toLowerCase())) return false;
    if (!ws.length) return true;
    const text = haystack(d);
    return ws.every((w) => text.includes(w));
  });
}

/** Every tag with how many docs carry it, most used first, then by name. */
export function tagCounts(docs: LibraryDoc[]): { tag: string; count: number }[] {
  const counts = new Map<string, { tag: string; count: number }>();
  for (const d of docs) {
    for (const t of d.tags) {
      const key = t.toLowerCase();
      const hit = counts.get(key);
      if (hit) hit.count += 1;
      else counts.set(key, { tag: t, count: 1 });
    }
  }
  return [...counts.values()].sort((a, b) => b.count - a.count || a.tag.localeCompare(b.tag, "ko"));
}

/** Plain text of markdown, good enough for a one-line preview. */
function plain(md: string): string {
  return md
    .replace(/^---\n[\s\S]*?\n---\n?/, "")
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/^#+\s*/gm, "")
    .replace(/[`*_>#[\]()-]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

/**
 * The line under a title in the list: the summary, else where the query was
 * found in the body, else the start of the body.
 */
export function previewLine(doc: LibraryDoc, q: string, max = 120): string {
  if (doc.summary && !words(q).length) return doc.summary;
  const body = plain(doc.files.map((f) => f.body).join("\n"));
  const first = words(q)[0];
  if (first && !doc.summary.toLowerCase().includes(first)) {
    const at = body.toLowerCase().indexOf(first);
    if (at >= 0) {
      const start = Math.max(0, at - 30);
      const cut = body.slice(start, start + max);
      return `${start > 0 ? "…" : ""}${cut}${start + max < body.length ? "…" : ""}`;
    }
  }
  if (doc.summary) return doc.summary;
  return body.length > max ? `${body.slice(0, max)}…` : body;
}

/** Splits text around the query words so the caller can mark them. */
export function highlightParts(text: string, q: string): { text: string; hit: boolean }[] {
  const ws = words(q).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  if (!ws.length || !text) return [{ text, hit: false }];
  const re = new RegExp(`(${ws.join("|")})`, "gi");
  return text
    .split(re)
    .filter((part) => part !== "")
    .map((part) => ({ text: part, hit: ws.some((w) => new RegExp(`^${w}$`, "i").test(part)) }));
}
