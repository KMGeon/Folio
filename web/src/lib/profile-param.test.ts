import { describe, expect, test } from "vitest";

import { carryProfile, hasProfileParam, searchWithProfile } from "./profile-param";

describe("the profile in the address", () => {
  test("only the screens about one profile have it", () => {
    expect(["/home", "/done", "/memories", "/pages"].every(hasProfileParam)).toBe(true);
    expect(["/pages/topic/deploy", "/brief", "/usage"].some(hasProfileParam)).toBe(false);
  });

  test("moving between those screens keeps it, and other links stay as they are", () => {
    expect(carryProfile("/pages", "/home", "?profile=work")).toBe("/pages?profile=work");
    expect(carryProfile("/pages", "/home", "?profile=a%26b&q=x")).toBe("/pages?profile=a%26b");
    expect(carryProfile("/pages", "/home", "")).toBe("/pages");
    expect(carryProfile("/usage", "/home", "?profile=work")).toBe("/usage");
    // A page's own address names the page's profile; it is not a choice.
    expect(carryProfile("/pages", "/pages/topic/deploy", "?profile=work")).toBe("/pages");
  });

  test("picking another one keeps the filters and closes what was opened", () => {
    expect(searchWithProfile("?q=배포&id=7", "work")).toBe(`?q=${encodeURIComponent("배포")}&profile=work`);
    expect(searchWithProfile("?day=2026-12-30&open=personal-7", "work")).toBe("?day=2026-12-30&profile=work");
    expect(searchWithProfile("?profile=work", "")).toBe("");
  });
});
