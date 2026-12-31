import { expect, test } from "vitest";

import type { UsageRow } from "@/lib/api/memory";

import { dayLabels, dayRange, daysAfter, drawnDays, hasPrices, pace, searchesPerDay, totalsByModel, unpricedModels, waitPerDay, workSeries, type Measure } from "./usage-stats";

const row = (over: Partial<UsageRow>): UsageRow => ({
  day: "2026-12-20", provider: "voyage", model: "voyage-3", purpose: "embed", calls: 1, input_tokens: 0, output_tokens: null, rate_limited: 0, avg_latency_ms: null, input_usd: null, output_usd: null, ...over,
});
const ROWS = [
  row({ day: "2026-12-19", calls: 10, input_tokens: 1000, avg_latency_ms: 80, input_usd: 0.1 }),
  row({ calls: 5, input_tokens: 500, rate_limited: 1, avg_latency_ms: 90, input_usd: 0.05 }),
  row({ provider: "anthropic", model: "claude", purpose: "dream", calls: 2, input_tokens: 300, output_tokens: 100, avg_latency_ms: 900, input_usd: 3, output_usd: 1 }),
  row({ provider: "anthropic", model: "claude-small", purpose: "extract", calls: 4, input_tokens: 40, output_tokens: 4, input_usd: 0.2, output_usd: 0.1 }),
];

test("sums by model, the most expensive first", () => {
  expect(totalsByModel(ROWS).map((t) => [t.model, t.calls, t.input, t.limited, t.usd])).toEqual([
    ["claude", 2, 300, 0, 4],
    ["claude-small", 4, 40, 0, expect.closeTo(0.3)],
    ["voyage-3", 15, 1500, 1, expect.closeTo(0.15)],
  ]);
  // Weighted by calls: (10×80 + 5×90) / 15.
  expect(totalsByModel(ROWS)[2].latency).toBeCloseTo(83.3, 1);
});

test("every day of the span is a bar, also the days without calls and across a month", () => {
  expect(dayRange("2026-03-01", 3)).toEqual(["2026-02-27", "2026-02-28", "2026-03-01"]);
  const values = (measure: Measure) => workSeries(ROWS, dayRange("2026-12-21", 4), measure).map((s) => [s.name, s.values]);
  expect(values("tokens")).toEqual([["색인", [0, 1000, 500, 0]], ["드림", [0, 0, 400, 0]], ["노트 뽑기", [0, 0, 44, 0]]]);
  expect(values("calls")).toEqual([["색인", [0, 10, 5, 0]], ["드림", [0, 0, 2, 0]], ["노트 뽑기", [0, 0, 4, 0]]]);
  expect(values("cost")).toEqual([["색인", [0, 0.1, 0.05, 0]], ["드림", [0, 0, 4, 0]], ["노트 뽑기", [0, 0, expect.closeTo(0.3), 0]]]);
});

test("no empty ground before the first record, and today is always there", () => {
  expect(drawnDays("2026-12-21", 30, "2026-12-19")).toEqual(["2026-12-19", "2026-12-20", "2026-12-21"]);
  expect(drawnDays("2026-12-21", 2, "2026-01-01")).toEqual(["2026-12-20", "2026-12-21"]);
  expect(drawnDays("2026-12-21", 3, null)).toHaveLength(3);
  // The clock of the browser is a little behind the server's.
  expect(drawnDays("2026-12-21", 3, "2026-12-22")).toEqual(["2026-12-21"]);
  expect(dayLabels(["2026-12-20", "2026-12-21"])).toEqual(["12월 20일", "오늘"]);
});

test("a model without a price is named, not counted as free; a call without tokens is neither", () => {
  const unknown = row({ model: "my-own", input_tokens: 100 });
  expect(unpricedModels([...ROWS, unknown, row({ model: "failed", rate_limited: 1 })])).toEqual(["my-own"]);
  expect(totalsByModel([unknown])[0].usd).toBeNull();
  expect([hasPrices(ROWS), hasPrices([unknown])]).toEqual([true, false]);
  const days = ["2026-12-20"];
  expect(workSeries([row({ purpose: "standup", input_tokens: 9 }), ROWS[1]], days, "cost").map((s) => [s.name, s.total])).toEqual([["색인", 0.05], ["그 밖", null]]);
});

test("the money goes on at the same average up to the 30th day", () => {
  const p = pace([1, 3]);
  expect([p.total, p.average, p.month, p.spent]).toEqual([4, 2, 60, [1, 4]]);
  expect(p.ahead).toHaveLength(28);
  expect([p.ahead[0], p.ahead.at(-1)]).toEqual([6, 60]);
  expect(pace(Array(30).fill(1)).ahead).toEqual([]);
  expect(daysAfter("2026-12-31", 2)).toEqual(["2027-01-01", "2027-01-02"]);
});

test("searches are counted by their one call each, and the wait is averaged over the calls of a day", () => {
  const days = ["2026-12-19", "2026-12-20"];
  const searches = [row({ purpose: "recall_embed", calls: 3, avg_latency_ms: 100 }), row({ purpose: "recall_embed", model: "other", calls: 1, avg_latency_ms: 500 }), row({ purpose: "rerank", calls: 3, avg_latency_ms: 900 })];
  expect(searchesPerDay(searches, days)).toEqual([0, 4]);
  expect(waitPerDay(searches, days, "recall_embed")).toEqual([null, 200]);
});
