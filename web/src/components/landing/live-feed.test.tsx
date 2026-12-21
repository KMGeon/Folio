import { act, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { FEED_MEMORIES } from "@/lib/landing/samples";

import { LiveFeed } from "./live-feed";

beforeEach(() => {
  vi.useFakeTimers();
  // Motion allowed: no query matches.
  vi.stubGlobal("matchMedia", (media: string) => ({
    media,
    matches: false,
    addEventListener() {},
    removeEventListener() {},
  }));
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

test("starts empty, then types made-up memories one after another", () => {
  render(<LiveFeed start={1000} />);
  const list = screen.getByRole("list", { name: "실시간 기억 (예시)" });
  expect(within(list).getByText("에이전트를 기다리는 중")).toBeInTheDocument();

  act(() => vi.advanceTimersByTime(1000 + 32 * 3));
  const first = FEED_MEMORIES[0].text;
  expect(list).toHaveTextContent(first.slice(0, 3));
  expect(list).not.toHaveTextContent(first);
  expect(within(list).getByText("쓰는 중")).toBeInTheDocument();

  act(() => vi.advanceTimersByTime(32 * first.length));
  expect(list).toHaveTextContent(first);
  expect(within(list).getByText("저장")).toBeInTheDocument();

  // After the pause the next one arrives on top.
  act(() => vi.advanceTimersByTime(1500 + 32 * FEED_MEMORIES[1].text.length));
  const rows = within(list).getAllByRole("listitem");
  expect(rows).toHaveLength(2);
  expect(rows[0]).toHaveTextContent(FEED_MEMORIES[1].text);
});
