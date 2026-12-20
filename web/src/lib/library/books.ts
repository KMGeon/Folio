import type { LibraryDoc, ReadingStatus } from "@/lib/api/library";

/** Where the reading of a book stands. A book that does not say is one still to read. */
export function readingStatus(doc: LibraryDoc): ReadingStatus {
  return doc.reading_status ?? "todo";
}

/**
 * The book a principle came from. Null when it names none, when the book is gone,
 * or when what it names is not a book (any more).
 */
export function sourceBook(doc: LibraryDoc, docs: LibraryDoc[]): LibraryDoc | null {
  if (!doc.source_id) return null;
  return docs.find((d) => d.id === doc.source_id && d.kind === "book") ?? null;
}

/** The principles that name this book as their source, in the order of `docs`. */
export function principlesFrom(bookId: string, docs: LibraryDoc[]): LibraryDoc[] {
  return docs.filter((d) => d.kind === "principle" && d.source_id === bookId);
}
