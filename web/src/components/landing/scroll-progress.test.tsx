import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import { readProgress, ScrollRoot, useScrollProgress } from "./scroll-progress";

function setPage({ scrollY, scrollHeight, innerHeight }: { scrollY: number; scrollHeight: number; innerHeight: number }) {
  Object.defineProperty(window, "scrollY", { configurable: true, value: scrollY });
  Object.defineProperty(window, "innerHeight", { configurable: true, value: innerHeight });
  Object.defineProperty(document.documentElement, "scrollHeight", { configurable: true, value: scrollHeight });
}

describe("scroll progress", () => {
  beforeEach(() => {
    vi.stubGlobal("requestAnimationFrame", (cb: FrameRequestCallback) => {
      cb(0);
      return 0;
    });
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  test("is the scrolled share of the scrollable height, clamped to 0..1", () => {
    setPage({ scrollY: 250, scrollHeight: 1500, innerHeight: 500 });
    expect(readProgress()).toBe(0.25);
    setPage({ scrollY: 5000, scrollHeight: 1500, innerHeight: 500 });
    expect(readProgress()).toBe(1);
    setPage({ scrollY: 0, scrollHeight: 500, innerHeight: 800 });
    expect(readProgress()).toBe(0);
  });

  test("ScrollRoot writes --p on <main> and shares it with children on scroll", () => {
    let shared: { current: number } = { current: -1 };
    function Probe() {
      shared = useScrollProgress();
      return null;
    }
    setPage({ scrollY: 0, scrollHeight: 2000, innerHeight: 1000 });
    render(
      <ScrollRoot>
        <Probe />
      </ScrollRoot>,
    );
    const main = screen.getByRole("main");
    expect(main.style.getPropertyValue("--p")).toBe("0.0000");

    setPage({ scrollY: 500, scrollHeight: 2000, innerHeight: 1000 });
    act(() => {
      window.dispatchEvent(new Event("scroll"));
    });
    expect(main.style.getPropertyValue("--p")).toBe("0.5000");
    expect(shared.current).toBe(0.5);
  });
});
