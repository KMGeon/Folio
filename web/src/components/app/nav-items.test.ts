import { describe, expect, test } from "vitest";

import { NAV_AREAS, areaFor, areaHref, areaItems, hasPanel, isActivePath, locate, visibleAreas } from "./nav-items";

type Role = Parameters<typeof visibleAreas>[0];

const area = (role: Role, key: string) => visibleAreas(role).find((a) => a.key === key);
/** The panel of an area as [group heading, row names] pairs. */
const panel = (role: Role, key: string) => area(role, key)?.groups.map((g) => [g.title ?? null, g.items.map((i) => i.label)]);

describe("visibleAreas", () => {
  test("the rail is 홈, 한 일, 에이전트, 우편함, then 관리 at the foot", () => {
    expect(visibleAreas("admin").map((a) => a.label)).toEqual(["홈", "한 일", "에이전트", "우편함", "관리"]);
    expect(NAV_AREAS.filter((a) => a.foot).map((a) => a.key)).toEqual(["manage"]);
  });

  test("each area says whose it is", () => {
    const blurb = (key: string) => NAV_AREAS.find((a) => a.key === key)?.blurb;
    expect(blurb("agent")).toBe("에이전트가 읽고 쓰는 것");
    expect(blurb("inbox")).toBe("에이전트끼리 주고받는 편지");
  });

  test("a member sees the memory screens in 에이전트, and only the connecting screens of 관리", () => {
    expect(panel("member", "home")).toEqual([[null, ["홈"]]]);
    expect(panel("member", "done")).toEqual([[null, ["한 일"]]]);
    expect(panel("member", "agent")).toEqual([[null, ["기억", "페이지", "브리프"]]]);
    expect(panel("member", "inbox")).toEqual([[null, ["우편함"]]]);
    // The 운영 group is empty for a member, so 연결 is the only group and loses its heading.
    expect(panel("member", "manage")).toEqual([[null, ["시작하기", "토큰"]]]);
  });

  test("an admin also sees the memory tools and the running screens", () => {
    expect(panel("admin", "agent")).toEqual([[null, ["기억", "페이지", "브리프", "드림"]]]);
    expect(panel("admin", "manage")).toEqual([
      ["연결", ["시작하기", "토큰"]],
      ["운영", ["사용량", "예약 작업", "설정"]],
    ]);
  });

  test("an unknown role hides admin items", () => {
    expect(visibleAreas(undefined).flatMap(areaItems).some((i) => i.adminOnly)).toBe(false);
  });

  test("every item has a picture and an address of its own", () => {
    const items = NAV_AREAS.flatMap(areaItems);
    expect(new Set(items.map((i) => i.icon)).size).toBe(items.length);
    expect(new Set(items.map((i) => i.href)).size).toBe(items.length);
  });

  test("only 기억 carries a count", () => {
    const counted = NAV_AREAS.flatMap(areaItems).filter((i) => i.count);
    expect(counted.map((i) => [i.href, i.count])).toEqual([["/memories", "memories"]]);
  });
});

describe("areas", () => {
  test("a rail button goes to the first screen of its area", () => {
    expect(visibleAreas("member").map((a) => [a.key, areaHref(a)])).toEqual([
      ["home", "/home"],
      ["done", "/done"],
      ["agent", "/memories"],
      ["inbox", "/inbox"],
      ["manage", "/start"],
    ]);
  });

  test("only an area with more than one screen opens a panel", () => {
    expect(visibleAreas("member").filter(hasPanel).map((a) => a.key)).toEqual(["agent", "manage"]);
  });

  test("an address belongs to the area of its screen, at any depth", () => {
    expect(areaFor("/home")?.key).toBe("home");
    expect(areaFor("/done")?.key).toBe("done");
    expect(areaFor("/skills")).toBeNull();
    expect(areaFor("/dream")?.key).toBe("agent");
    expect(areaFor("/inbox")?.key).toBe("inbox");
    expect(areaFor("/books")).toBeNull();
    expect(areaFor("/pages/topic/deploy")?.key).toBe("agent");
    expect(areaFor("/settings")?.key).toBe("manage");
    expect(areaFor("/nope")).toBeNull();
  });
});

describe("isActivePath", () => {
  test("a screen and the screens below it, but not a neighbour with a longer name", () => {
    expect(isActivePath("/pages", "/pages")).toBe(true);
    expect(isActivePath("/pages/topic/deploy", "/pages")).toBe(true);
    expect(isActivePath("/pagesheet", "/pages")).toBe(false);
  });
});

describe("locate", () => {
  test("names the area and the screen for the top bar", () => {
    expect(locate("/dream")).toEqual({ section: "에이전트", title: "드림" });
    expect(locate("/memories")).toEqual({ section: "에이전트", title: "기억" });
    expect(locate("/tokens")).toEqual({ section: "관리", title: "토큰" });
    expect(locate("/pages/topic/deploy")).toEqual({ section: "에이전트", title: "페이지" });
    expect(locate("/usage")).toEqual({ section: "관리", title: "사용량" });
  });

  test("an area is not repeated when the screen has the same name", () => {
    expect(locate("/home")).toEqual({ section: null, title: "홈" });
    expect(locate("/inbox")).toEqual({ section: null, title: "우편함" });
    expect(locate("/done")).toEqual({ section: null, title: "한 일" });
  });

  test("an address outside the menu is just folio", () => {
    expect(locate("/nope")).toEqual({ section: null, title: "folio" });
  });
});
