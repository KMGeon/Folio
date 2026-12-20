import { describe, expect, test } from "vitest";

import { LIBRARY_KINDS } from "@/lib/api/library";

import { ROOMS, SHELF_LIST, SHELVES, docPath, editPath, listPath, newPath, shelfForPath } from "./shelves";

describe("shelves", () => {
  test("every kind is one shelf, in menu order, with its own top-level address", () => {
    expect(SHELF_LIST.map((s) => s.kind)).toEqual(["skill", "guide", "note", "book", "principle"]);
    expect([...LIBRARY_KINDS].sort()).toEqual(SHELF_LIST.map((s) => s.kind).sort());
    expect(SHELF_LIST.map((s) => s.label)).toEqual(["스킬", "지침", "메모", "책", "원칙"]);
    expect(SHELF_LIST.map((s) => s.path)).toEqual(["/skills", "/guides", "/notes", "/books", "/principles"]);
  });

  test("the two rooms split the shelves by who the writing is for", () => {
    expect(ROOMS.docs).toMatchObject({ label: "자료", kinds: ["skill", "guide", "note"] });
    expect(ROOMS.study).toMatchObject({ label: "배움", kinds: ["book", "principle"] });
    for (const shelf of SHELF_LIST) {
      expect(ROOMS[shelf.room].kinds).toContain(shelf.kind);
    }
  });

  test("every shelf says what it holds and how to add to it", () => {
    for (const shelf of SHELF_LIST) {
      expect(shelf.description.length).toBeGreaterThan(10);
      expect(shelf.newLabel).toBe(`새 ${shelf.label}`);
      expect(shelf.saved).toContain(shelf.label);
      expect(shelf.emptyTitle).toContain(shelf.label);
    }
  });
});

describe("addresses", () => {
  test("a doc lives under its shelf", () => {
    expect(listPath("book")).toBe("/books");
    expect(docPath({ id: "abc", kind: "book" })).toBe("/books/abc");
    expect(docPath({ id: "abc", kind: "skill" })).toBe("/skills/abc");
    expect(editPath({ id: "abc", kind: "principle" })).toBe("/principles/abc/edit");
    expect(newPath("note")).toBe("/notes/new");
  });

  test("a new principle can start from the book it came from", () => {
    expect(newPath("principle", { source: "b-1" })).toBe("/principles/new?source=b-1");
    expect(newPath("principle", { source: "a b" })).toBe("/principles/new?source=a%20b");
  });

  test("an address names its shelf, at any depth, and nothing else does", () => {
    expect(shelfForPath("/books")).toBe(SHELVES.book);
    expect(shelfForPath("/books/abc/edit")).toBe(SHELVES.book);
    expect(shelfForPath("/skills/new")).toBe(SHELVES.skill);
    expect(shelfForPath("/bookshelf")).toBeNull();
    expect(shelfForPath("/library")).toBeNull();
    expect(shelfForPath("/memories")).toBeNull();
  });
});
