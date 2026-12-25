import { describe, expect, test } from "vitest";

import { chooseLocale, localizedPath } from "./locale";

describe("chooseLocale", () => {
  test.each([
    ["a Korean browser", "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7", "ko"],
    ["an English browser that also reads Korean", "en-US,en;q=0.9,ko;q=0.8", "en"],
    ["weights out of order", "en;q=0.5, ko;q=0.9", "ko"],
    ["a language we do not have, then Korean", "ja-JP,ja;q=0.9,ko;q=0.5", "ko"],
    ["only languages we do not have", "fr-FR,fr;q=0.9", "en"],
    ["Korean refused outright", "ko;q=0, fr", "en"],
    ["any language", "*", "en"],
    ["no header", null, "en"],
  ])("%s", (_name, header, expected) => {
    expect(chooseLocale(undefined, header)).toBe(expected);
  });

  test("a choice made by hand wins; a broken one is ignored", () => {
    expect(chooseLocale("en", "ko-KR,ko")).toBe("en");
    expect(chooseLocale("ko", "en-US")).toBe("ko");
    expect(chooseLocale("../x", "ko-KR")).toBe("ko");
  });
});

test("only the landing page and the sign-in screen have a copy per language", () => {
  expect(localizedPath("/", "en")).toBe("/intro/en");
  expect(localizedPath("/login", "ko")).toBe("/intro/ko/login");
  expect(localizedPath("/docs", "en")).toBeNull();
  expect(localizedPath("constructor", "en")).toBeNull();
});
