/** One place a search can land: a page's opening, or one heading in it. */
export type SearchEntry = {
  href: string;
  /** The page's name. */
  page: string;
  /** The heading, or null for the page's opening. */
  heading: string | null;
  /** Plain text under it, for matching and for the preview line. */
  text: string;
};

/** Drops the markdown marks a reader never sees, so they neither match nor show in a preview. */
export function plainText(markdown: string): string {
  return markdown
    .replace(/^```.*$/gm, " ")
    .replace(/!\[[^\]]*\]\([^)]*\)/g, " ")
    .replace(/\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/^\s*\|?[\s:|-]+\|?\s*$/gm, " ")
    .replace(/^\s*(?:#{1,6}|>|[-*]|\d+\.)\s+/gm, "")
    .replace(/`|\*\*/g, "")
    .replace(/\|/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

/**
 * Entries holding every word of the query, best first: a page's name counts most, then a
 * heading, then the text. Plain substring matching, so Korean words match with any ending.
 */
export function searchDocs(entries: SearchEntry[], query: string, limit = 20): SearchEntry[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (words.length === 0) return [];
  const scored: { entry: SearchEntry; score: number }[] = [];
  for (const entry of entries) {
    const page = entry.page.toLowerCase();
    const heading = entry.heading?.toLowerCase() ?? "";
    const text = entry.text.toLowerCase();
    let score = 0;
    for (const word of words) {
      // A page's name lifts its opening; its headings must earn their own place.
      const hit =
        (page.includes(word) ? (entry.heading ? 1 : 8) : 0) +
        (heading.includes(word) ? 5 : 0) +
        (text.includes(word) ? 2 : 0);
      if (hit === 0) {
        score = 0;
        break;
      }
      score += hit;
    }
    if (score > 0) scored.push({ entry, score });
  }
  // The sort is stable: equal scores keep the docs' reading order.
  return scored
    .sort((a, b) => b.score - a.score)
    .slice(0, limit)
    .map((s) => s.entry);
}

/** The bit of an entry's text around the first matching word. */
export function preview(entry: SearchEntry, query: string, length = 90): string {
  const lower = entry.text.toLowerCase();
  const at = query
    .toLowerCase()
    .split(/\s+/)
    .filter(Boolean)
    .map((w) => lower.indexOf(w))
    .filter((i) => i >= 0)
    .sort((a, b) => a - b)[0];
  const start = Math.max(0, (at ?? 0) - 20);
  const cut = entry.text.slice(start, start + length);
  return `${start > 0 ? "…" : ""}${cut}${start + length < entry.text.length ? "…" : ""}`;
}
