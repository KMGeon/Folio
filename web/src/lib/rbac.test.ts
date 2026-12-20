import { expect, test } from "vitest";
import { permits } from "./rbac";
import { visibleAreas } from "@/components/app/nav-items";

test("master inherits administration and alone manages roles", () => {
  expect(permits("master", "accounts:manage")).toBe(true);
  expect(permits("admin", "accounts:manage")).toBe(false);
  expect(permits("member", "memory:all")).toBe(false);
  expect(permits(undefined, "system:manage")).toBe(false);
  expect(visibleAreas("master")).toEqual(visibleAreas("admin"));
});
