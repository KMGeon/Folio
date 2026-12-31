import { expect, test } from "vitest";

import type { AgentUsage, AgentsUsage } from "@/lib/api/memory";

import { agentLines, agentRows, flagOf, letterGrid, lineOf, repoTotals, unnamed } from "./agent-stats";

const agent = (name: string | null, over: Partial<AgentUsage> = {}): AgentUsage => ({
  agent: name, tools: [], recalls: [0, 0], recalls_auto: 0, recalls_found: 0, saved: [0, 0], sessions: [0, 0], sessions_total: 0, hours: Array(24).fill(0),
  notes: { used: 0, kept: 0, held: 0, unread: 0 }, repos: [], letters: [0, 0], tool: null, last_seen_at: null, retired: false, ...over,
});
const usage = (agents: AgentUsage[], letters: AgentsUsage["letters"] = []): AgentsUsage => ({ timezone: "Asia/Seoul", days: ["2026-12-30", "2026-12-31"], recalls_since: null, agents, letters });
const busy = (name: string, n: number) => agent(name, { recalls: [n, n], saved: [1, 0], recalls_found: 2 * n });

test("the four busiest have a colour by name, the others are one grey line", () => {
  const six = usage(["f", "a", "d", "b", "c", "e"].map((name, i) => busy(name, 10 - i)));
  expect(agentRows(six).map((r) => [r.agent, r.color.match(/chart-(\w+)/)![1]])).toEqual([["f", "4"], ["a", "1"], ["d", "3"], ["b", "2"], ["c", "rest"], ["e", "rest"]]);
  const lines = agentLines(agentRows(six), "recalls");
  expect(lines.map((l) => [l.name, l.values])).toEqual([["a", [9, 9]], ["b", [7, 7]], ["d", [8, 8]], ["f", [10, 10]], ["그 밖", [11, 11]]]);
  expect([lineOf(agentRows(six), "a"), lineOf(agentRows(six), "e"), lineOf(agentRows(six), null)]).toEqual(["a", "그 밖", undefined]);
  // Nothing was kept yesterday: no number, not zero.
  expect(agentLines(agentRows(six), "recalls", 1)[0].values).toEqual([null, 9]);
  // One grey agent keeps its name.
  expect(agentLines(agentRows(usage(six.agents.slice(0, 5))), "recalls").at(-1)?.name).toBe("c");
});

test("a nameless request is no agent, and an agent switched off is left out once it is silent", () => {
  const data = usage([busy("laptop", 1), agent("old", { retired: true }), agent("new"), agent(null, { recalls: [3, 4] })]);
  expect(agentRows(data).map((r) => r.agent)).toEqual(["laptop", "new"]);
  expect(unnamed(data)?.recalls).toEqual([3, 4]);
});

test("a conversation over midnight is one conversation", () => {
  expect(agentRows(usage([agent("laptop", { sessions: [1, 1], sessions_total: 1 })]))[0].total.sessions).toBe(1);
});

test("what is worth a look follows fixed rules", () => {
  const flag = (over: Partial<AgentUsage>) => flagOf(agentRows(usage([agent("laptop", over)]))[0]);
  expect(flag({})).toEqual({ text: "기억을 쓴 적 없음", isOdd: false });
  expect(flag({ saved: [3, 0] })).toEqual({ text: "찾은 기록 없음", isOdd: false });
  expect(flag({ recalls: [3, 0], recalls_found: 3 })).toEqual({ text: "찾기만 하고 안 남김", isOdd: true });
  expect(flag({ recalls: [20, 0], recalls_found: 9, saved: [1, 0] })).toEqual({ text: "빈손이 잦음", isOdd: true });
  // Too few to say.
  expect(flag({ recalls: [4, 0], recalls_found: 1, saved: [1, 0] })).toEqual({ text: "고르게 씀", isOdd: false });
});

test("letters are a square of the names with the most of them, the owner among them", () => {
  const grid = letterGrid(usage([], [{ from_agent: "laptop", to_agent: "hermes", n: 5 }, { from_agent: "me", to_agent: "laptop", n: 2 }]));
  expect(grid.names).toEqual(["laptop", "hermes", "me"]);
  expect(grid.rows).toEqual([{ from: "laptop", label: "laptop", counts: [0, 5, 0] }, { from: "hermes", label: "hermes", counts: [0, 0, 0] }, { from: "me", label: "나", counts: [2, 0, 0] }]);
  const many = letterGrid(usage([], Array.from({ length: 10 }, (_, i) => ({ from_agent: `a${i}`, to_agent: `a${i}`, n: 10 - i }))));
  expect([many.names.length, many.left]).toEqual([8, 2]);
});

test("repositories are added up over the agents, or for one", () => {
  const rows = agentRows(usage([agent("a", { saved: [9, 0], repos: [{ repo: "x", n: 2 }, { repo: "y", n: 3 }] }), agent("b", { saved: [1, 0], repos: [{ repo: "x", n: 4 }] })]));
  expect(repoTotals(rows, null)).toEqual([{ repo: "x", n: 6 }, { repo: "y", n: 3 }]);
  expect(repoTotals(rows, "b")).toEqual([{ repo: "x", n: 4 }]);
});
