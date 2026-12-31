/** A run of text that is the same in both lines, or that only this one has. */
export type Piece = { text: string; changed: boolean };

/** The two versions of one line, cut into what stayed and what changed, word by word. */
export function wordDiff(before: string, after: string): { before: Piece[]; after: Piece[] } {
  const a = before.split(/(\s+)/);
  const b = after.split(/(\s+)/);
  // common[i][j]: how many pieces a[i…] and b[j…] share, in order.
  const common = Array.from({ length: a.length + 1 }, () => new Uint16Array(b.length + 1));
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      common[i][j] = a[i] === b[j] ? common[i + 1][j + 1] + 1 : Math.max(common[i + 1][j], common[i][j + 1]);
    }
  }
  const out = { before: [] as Piece[], after: [] as Piece[] };
  let i = 0;
  let j = 0;
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && a[i] === b[j]) {
      put(out.before, a[i++], false);
      put(out.after, b[j++], false);
    } else if (j >= b.length || (i < a.length && common[i + 1][j] >= common[i][j + 1])) {
      put(out.before, a[i++], true);
    } else {
      put(out.after, b[j++], true);
    }
  }
  return out;
}

function put(pieces: Piece[], text: string, changed: boolean) {
  if (!text) return;
  // A gap alone is not a change anyone can see.
  const marked = changed && text.trim() !== "";
  const last = pieces.at(-1);
  if (last?.changed === marked) last.text += text;
  else pieces.push({ text, changed: marked });
}
