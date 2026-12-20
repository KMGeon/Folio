import { describe, expect, test } from "vitest";

import { SHELF_LIST } from "@/lib/library/shelves";

import { NAV_AREAS, areaFor, areaHref, areaItems, hasPanel, isActivePath, locate, visibleAreas } from "./nav-items";

type Role = Parameters<typeof visibleAreas>[0];

const area = (role: Role, key: string) => visibleAreas(role).find((a) => a.key === key);
/** The panel of an area as [group heading, row names] pairs. */
const panel = (role: Role, key: string) => area(role, key)?.groups.map((g) => [g.title ?? null, g.items.map((i) => i.label)]);

describe("visibleAreas", () => {
  test("the rail is 홈, 에이전트, 우편함, 배움, then 관리 at the foot", () => {
    expect(visibleAreas("admin").map((a) => a.label)).toEqual(["홈", "에이전트", "우편함", "배움", "관리"]);
    expect(NAV_AREAS.filter((a) => a.foot).map((a) => a.key)).toEqual(["manage"]);
  });

  test("each area says whose it is", () => {
    const blurb = (key: string) => NAV_AREAS.find((a) => a.key === key)?.blurb;
    expect(blurb("agent")).toBe("에이전트가 읽고 쓰는 것");
    expect(blurb("inbox")).toBe("에이전트끼리 주고받는 편지");
    expect(blurb("learn")).toBe("내가 배운 것");
  });

  test("a member sees 기억 and 자료 in 에이전트, and only the connecting screens of 관리", () => {
    expect(panel("member", "home")).toEqual([[null, ["홈"]]]);
    expect(panel("member", "agent")).toEqual([
      ["기억", ["기억", "페이지", "브리프"]],
      ["자료", ["스킬", "지침", "메모"]],
    ]);
    expect(panel("member", "inbox")).toEqual([[null, ["우편함"]]]);
    expect(panel("member", "learn")).toEqual([[null, ["책", "원칙"]]]);
    // The 운영 group is empty for a member, so 연결 is the only group and loses its heading.
    expect(panel("member", "manage")).toEqual([[null, ["시작하기", "토큰", "API 문서"]]]);
  });

  test("an admin also sees the memory tools and the running screens", () => {
    expect(panel("admin", "agent")).toEqual([
      ["기억", ["기억", "페이지", "브리프", "드림"]],
      ["자료", ["스킬", "지침", "메모"]],
    ]);
    expect(panel("admin", "manage")).toEqual([
      ["연결", ["시작하기", "토큰", "API 문서"]],
      ["운영", ["사용량", "예약 작업", "설정"]],
    ]);
  });

  test("an unknown role hides admin items", () => {
    expect(visibleAreas(undefined).flatMap(areaItems).some((i) => i.adminOnly)).toBe(false);
  });

  test("every item has an icon and a unique address", () => {
    const items = NAV_AREAS.flatMap(areaItems);
    expect(items.every((i) => typeof i.icon === "object" || typeof i.icon === "function")).toBe(true);
    expect(new Set(items.map((i) => i.href)).size).toBe(items.length);
  });

  test("the shelf rows come from the shelf list, with a count each", () => {
    const rows = NAV_AREAS.flatMap(areaItems).filter((i) => SHELF_LIST.some((s) => s.path === i.href));
    expect(rows.map((i) => [i.label, i.href, i.count])).toEqual(SHELF_LIST.map((s) => [s.label, s.path, s.kind]));
    expect(NAV_AREAS.flatMap(areaItems).find((i) => i.href === "/memories")?.count).toBe("memories");
  });
});

describe("areas", () => {
  test("a rail button goes to the first screen of its area", () => {
    expect(visibleAreas("member").map((a) => [a.key, areaHref(a)])).toEqual([
      ["home", "/home"],
      ["agent", "/memories"],
      ["inbox", "/inbox"],
      ["learn", "/books"],
      ["manage", "/start"],
    ]);
  });

  test("only an area with more than one screen opens a panel", () => {
    expect(visibleAreas("member").filter(hasPanel).map((a) => a.key)).toEqual(["agent", "learn", "manage"]);
  });

  test("an address belongs to the area of its screen, at any depth", () => {
    expect(areaFor("/home")?.key).toBe("home");
    expect(areaFor("/skills/abc/edit")?.key).toBe("agent");
    expect(areaFor("/dream")?.key).toBe("agent");
    expect(areaFor("/inbox")?.key).toBe("inbox");
    expect(areaFor("/principles/new")?.key).toBe("learn");
    expect(areaFor("/pages/topic/deploy")?.key).toBe("agent");
    expect(areaFor("/settings")?.key).toBe("manage");
    expect(areaFor("/nope")).toBeNull();
  });
});

describe("isActivePath", () => {
  test("a screen and the screens below it, but not a neighbour with a longer name", () => {
    expect(isActivePath("/books", "/books")).toBe(true);
    expect(isActivePath("/books/abc/edit", "/books")).toBe(true);
    expect(isActivePath("/bookshelf", "/books")).toBe(false);
  });
});

describe("locate", () => {
  test("names the area and the screen for the top bar", () => {
    expect(locate("/dream")).toEqual({ section: "에이전트", title: "드림" });
    expect(locate("/memories")).toEqual({ section: "에이전트", title: "기억" });
    expect(locate("/skills")).toEqual({ section: "에이전트", title: "스킬" });
    expect(locate("/books/abc/edit")).toEqual({ section: "배움", title: "책" });
    expect(locate("/principles/new")).toEqual({ section: "배움", title: "원칙" });
    expect(locate("/tokens")).toEqual({ section: "관리", title: "토큰" });
    expect(locate("/pages/topic/deploy")).toEqual({ section: "에이전트", title: "페이지" });
    expect(locate("/usage")).toEqual({ section: "관리", title: "사용량" });
  });

  test("an area is not repeated when the screen has the same name", () => {
    expect(locate("/home")).toEqual({ section: null, title: "홈" });
    expect(locate("/inbox")).toEqual({ section: null, title: "우편함" });
  });

  test("an address outside the menu is just folio", () => {
    expect(locate("/nope")).toEqual({ section: null, title: "folio" });
    // The old 서재 addresses only pass visitors on to a shelf.
    expect(locate("/library")).toEqual({ section: null, title: "folio" });
  });
});
