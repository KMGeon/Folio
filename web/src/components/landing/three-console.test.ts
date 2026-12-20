import { Clock, warn } from "three";
import { afterEach, expect, test, vi } from "vitest";

import "./three-console";

afterEach(() => {
  vi.restoreAllMocks();
});

test("drops only three's Clock deprecation warning", () => {
  const spy = vi.spyOn(console, "warn").mockImplementation(() => {});
  new Clock();
  expect(spy).not.toHaveBeenCalled();

  warn("WebGLRenderer: something else.");
  expect(spy).toHaveBeenCalledWith("THREE.WebGLRenderer: something else.");
});
