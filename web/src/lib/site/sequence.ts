export type Sequence = {
  people: string[];
  /** `from` and `to` are places in `people`; a dashed arrow is an answer or a notice. */
  messages: { from: number; to: number; text: string; dashed: boolean }[];
};

/**
 * Reads the small part of mermaid's `sequenceDiagram` the docs use: participants and
 * plain arrows. Null for anything else, so the caller shows the source instead of a
 * picture with a piece missing.
 */
export function parseSequence(code: string): Sequence | null {
  const [head, ...lines] = code.split("\n").map((l) => l.trim()).filter(Boolean);
  if (head !== "sequenceDiagram") return null;
  const ids: string[] = [];
  const people: string[] = [];
  const messages: Sequence["messages"] = [];
  for (const line of lines) {
    const person = /^participant (\S+) as (.+)$/.exec(line);
    if (person) {
      ids.push(person[1]);
      people.push(person[2]);
      continue;
    }
    const arrow = /^(\w+)(--?)>>(\w+): (.+)$/.exec(line);
    const from = arrow ? ids.indexOf(arrow[1]) : -1;
    const to = arrow ? ids.indexOf(arrow[3]) : -1;
    if (!arrow || from < 0 || to < 0 || from === to) return null;
    messages.push({ from, to, text: arrow[4], dashed: arrow[2] === "--" });
  }
  return messages.length ? { people, messages } : null;
}
