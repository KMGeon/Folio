import type { LibraryDocInput } from "@/lib/api/library";

import { readFrontmatter } from "./frontmatter";

/** A file the browser read from a picked folder; `path` starts with the folder's own name. */
export interface PickedFile {
  path: string;
  text: string;
}

export interface ImportDraft {
  /** Where it came from, shown in the list (`skills/f-review`). */
  source: string;
  doc: LibraryDocInput;
}

const TEXT_FILE = /\.(md|mdx|markdown|txt)$/i;
/** Folders that are never worth keeping (claude.ai synced copies, VCS, deps). */
const SKIP_DIR = /^(\.|node_modules$|synced$|__pycache__$)/;
const MAX_SUMMARY = 300;

function clip(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, max - 1)}…` : text;
}

/** Main file first: SKILL.md, then README.md, then by path. */
function order(a: string, b: string): number {
  const rank = (p: string) => (/^skill\.md$/i.test(p) ? 0 : /^readme\.md$/i.test(p) ? 1 : 2);
  return rank(a) - rank(b) || a.localeCompare(b);
}

/**
 * Turns a picked folder into library drafts:
 * - each subfolder directly inside it is one skill made of its text files;
 * - each text file directly inside it is one note (commands, agents, CLAUDE.md).
 * Frontmatter `name`/`description` become the title and summary.
 */
export function draftsFromFolder(files: PickedFile[]): ImportDraft[] {
  const groups = new Map<string, { root: string; files: { name: string; body: string }[] }>();
  const singles: ImportDraft[] = [];

  for (const f of files) {
    const parts = f.path.split("/").filter(Boolean);
    if (parts.length < 2 || !TEXT_FILE.test(parts.at(-1)!)) continue;
    const [root, ...rest] = parts;
    if (rest.slice(0, -1).some((d) => SKIP_DIR.test(d))) continue;
    if (rest.length === 1) {
      const fm = readFrontmatter(f.text);
      const base = rest[0].replace(TEXT_FILE, "");
      singles.push({
        source: `${root}/${rest[0]}`,
        doc: {
          title: clip(fm.name ?? base, 120),
          kind: "note",
          summary: clip(fm.description ?? "", MAX_SUMMARY),
          tags: [root],
          files: [{ name: rest[0], body: f.text }],
        },
      });
      continue;
    }
    const key = rest[0];
    const group = groups.get(key) ?? { root, files: [] };
    group.files.push({ name: rest.slice(1).join("/"), body: f.text });
    groups.set(key, group);
  }

  const skills: ImportDraft[] = [...groups.entries()].map(([dir, g]) => {
    const docFiles = g.files.sort((a, b) => order(a.name, b.name)).slice(0, 40);
    const fm = readFrontmatter(docFiles[0].body);
    return {
      source: `${g.root}/${dir}`,
      doc: {
        title: clip(fm.name ?? dir, 120),
        kind: "skill",
        summary: clip(fm.description ?? "", MAX_SUMMARY),
        tags: [g.root],
        files: docFiles.map((f) => ({ name: clip(f.name, 120), body: f.body })),
      },
    };
  });

  return [...skills, ...singles].sort((a, b) => a.source.localeCompare(b.source));
}
