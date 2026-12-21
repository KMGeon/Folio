import { describe, expect, test } from "vitest";

import { LIBRARY_KINDS } from "@/lib/api/library";

import { ROOMS, SHELF_LIST, SHELVES, docPath, editPath, listPath, newPath, shelfForPath } from "./shelves";

describe("shelves", () => {
  test("every kind is one shelf, in menu order, with its own top-level address", () => {
    expect(SHELF_LIST.map((s) => s.kind)).toEqual(["skill", "guide", "note"]);
    expect([...LIBRARY_KINDS].sort()).toEqual(SHELF_LIST.map((s) => s.kind).sort());
    expect(SHELF_LIST.map((s) => s.label)).toEqual(["스킬", "지침", "메모"]);
    expect(SHELF_LIST.map((s) => s.path)).toEqual(["/skills", "/guides", "/notes"]);
  });

  test("every shelf sits in the 자료 room", () => {
    expect(ROOMS.docs).toMatchObject({ label: "자료", kinds: ["skill", "guide", "note"] });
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
    expect(listPath("guide")).toBe("/guides");
    expect(docPath({ id: "abc", kind: "skill" })).toBe("/skills/abc");
    expect(editPath({ id: "abc", kind: "note" })).toBe("/notes/abc/edit");
    expect(newPath("note")).toBe("/notes/new");
  });

  test("an address names its shelf, at any depth, and nothing else does", () => {
    expect(shelfForPath("/notes")).toBe(SHELVES.note);
    expect(shelfForPath("/notes/abc/edit")).toBe(SHELVES.note);
    expect(shelfForPath("/skills/new")).toBe(SHELVES.skill);
    expect(shelfForPath("/notesheet")).toBeNull();
    expect(shelfForPath("/books")).toBeNull();
    expect(shelfForPath("/library")).toBeNull();
    expect(shelfForPath("/memories")).toBeNull();
  });
});
