export interface Frontmatter {
  name?: string;
  description?: string;
}

/** Reads `name` and `description` from a leading `---` block (one-line values only). */
export function readFrontmatter(md: string): Frontmatter {
  const m = /^---\r?\n([\s\S]*?)\r?\n---/.exec(md);
  if (!m) return {};
  const out: Frontmatter = {};
  for (const line of m[1].split(/\r?\n/)) {
    const kv = /^(name|description):\s*(.*)$/.exec(line);
    if (!kv) continue;
    const value = kv[2].trim().replace(/^(['"])(.*)\1$/, "$2");
    if (value && !/^[|>]-?$/.test(value)) out[kv[1] as keyof Frontmatter] = value;
  }
  return out;
}
