import { expect, test } from "vitest";

import type { AiAnswer, AiSettings } from "@/lib/api/ai";
import type { UsageRow } from "@/lib/api/memory";

import { keyRows, workRows } from "./ai-rows";

const env = { source: "env", hint: "", broken: false };
const AI: AiSettings = {
  fake: false,
  can_save_keys: true,
  providers: [
    { id: "openai", label: "OpenAI", llm: true, embed: true, rerank: false, preset: null, key: null, status: null },
    { id: "anthropic", label: "Anthropic", llm: true, embed: false, rerank: false, preset: null, key: env, status: null },
    { id: "voyage", label: "Voyage AI", llm: false, embed: true, rerank: true, preset: null, key: env, status: null },
  ],
  llm: { provider: "anthropic", extract_model: "small", dream_provider: "anthropic", dream_model: "big" },
  embed: { provider: "voyage", model: "v-embed" },
  rerank: { provider: "voyage", model: "v-rank" },
  switching: null,
  index: { chunks: 0, chars: 0 },
};
const used = (provider: string, purpose: string, calls: number): UsageRow => ({
  day: "2026-01-01", provider, model: "m", purpose, calls, input_tokens: 0, output_tokens: 0, rate_limited: 0, avg_latency_ms: 1, input_usd: null, output_usd: null,
});
const states = (ai: AiSettings) => workRows(ai).map((r) => r.state);
const withKey = (id: string, key: AiSettings["providers"][number]["key"]): AiSettings => ({
  ...AI,
  providers: AI.providers.map((p) => (p.id === id ? { ...p, key } : p)),
});

test("each work has its model and its calls, over days and purposes", () => {
  const usage = [used("anthropic", "extract", 10), used("anthropic", "extract", 5), used("anthropic", "standup", 1), used("anthropic", "dream", 7), used("voyage", "embed", 2), used("voyage", "recall_embed", 3), used("voyage", "rerank", 4)];
  expect(workRows(AI, usage).map((r) => [r.name, r.company?.id, r.model, r.calls])).toEqual([
    ["노트 뽑기", "anthropic", "small", 16],
    ["페이지 정리", "anthropic", "big", 7],
    ["검색", "voyage", "v-embed", 5],
    ["순위 매기기", "voyage", "v-rank", 4],
  ]);
  expect(keyRows(AI, usage).map((r) => [r.provider.id, r.calls])).toEqual([["anthropic", 23], ["voyage", 9], ["openai", 0]]);
});

test("calls that are not known are not zero", () => {
  expect(workRows(AI).map((r) => r.calls)).toEqual([null, null, null, null]);
  expect(keyRows(AI)[0].calls).toBeNull();
});

test("work is on only with a model and a key that opens", () => {
  expect(states(AI)).toEqual(["on", "on", "on", "on"]);
  expect(states({ ...AI, llm: null, embed: null, rerank: null })).toEqual(["off", "off", "off", "unused"]);
  expect(states(withKey("anthropic", { ...env, broken: true }))).toEqual(["stopped", "stopped", "on", "on"]);
  expect(states(withKey("anthropic", null))).toEqual(["stopped", "stopped", "on", "on"]);
  expect(states({ ...AI, switching: { provider: "openai", model: "o-embed", done: 1, total: 4, error: null } })).toEqual(["on", "on", "indexing", "on"]);
});

test("what the company last said stands in the key's row, and stops its work only when a person has to act", () => {
  const said = (state: AiAnswer): AiSettings => ({
    ...AI,
    providers: AI.providers.map((p) => (p.id === "anthropic" ? { ...p, status: { state, at: "2026-01-01T00:00:00Z" } } : p)),
  });
  const notes = (state: AiAnswer) => [keyRows(said(state))[0].state, states(said(state))[0]];
  expect(notes("ok")).toEqual(["ok", "on"]);
  expect(notes("no_credit")).toEqual(["no_credit", "stopped"]);
  expect(notes("key_refused")).toEqual(["key_refused", "stopped"]);
  expect(notes("rate_limited")).toEqual(["rate_limited", "on"]);
  expect(notes("unreachable")).toEqual(["unreachable", "on"]);
});

test("a key row says what the key does, or what it could do, and the companies in use come first", () => {
  const rows = keyRows({ ...withKey("anthropic", { ...env, broken: true }), llm: { provider: "voyage", extract_model: "a", dream_provider: "voyage", dream_model: "b" } });
  expect(rows.map((r) => [r.provider.id, r.state, r.works, r.could])).toEqual([
    ["voyage", "used", ["노트 뽑기", "페이지 정리", "검색", "순위 매기기"], ["검색", "순위"]],
    ["openai", "none", [], ["정리", "검색"]],
    ["anthropic", "broken", [], ["정리"]],
  ]);
  const idle = keyRows({ ...withKey("openai", env), switching: null });
  expect(idle.at(-1)).toMatchObject({ provider: { id: "openai" }, state: "idle" });
  const moving = keyRows({ ...withKey("openai", env), switching: { provider: "openai", model: "o", done: 0, total: 1, error: null } });
  expect(moving[0]).toMatchObject({ provider: { id: "openai" }, works: ["새 색인"], state: "used" });
});
