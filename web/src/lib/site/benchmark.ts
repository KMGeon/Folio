export type Benchmark = {
  title: string;
  rows: { system: string; accuracy: number; tokens: number; seconds: number }[];
};

const isRow = (row: Benchmark["rows"][number]) =>
  typeof row?.system === "string" && [row.accuracy, row.tokens, row.seconds].every(Number.isFinite);

/** Reads the ```benchmark block that scripts/sync_site_docs.py writes. Null for anything else, so the caller shows the source. */
export function parseBenchmark(code: string): Benchmark | null {
  try {
    const { title, rows } = JSON.parse(code) as Benchmark;
    return typeof title === "string" && Array.isArray(rows) && rows.length > 0 && rows.every(isRow) ? { title, rows } : null;
  } catch {
    return null;
  }
}
