import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";

import type { AiSettings as Ai } from "@/lib/api/ai";
import { ApiError } from "@/lib/api/client";

const calls = vi.hoisted(() => ({ fetch: vi.fn() }));
vi.mock("@/lib/api/client", async (orig) => ({
  ...(await orig<typeof import("@/lib/api/client")>()),
  apiFetch: (...args: unknown[]) => calls.fetch(...args),
}));
import { AiSettings } from "./ai-settings";
import { pickOption } from "@/test/pick-option";

const BASE = "/memory/api/memory/ai";
const saved = { source: "saved", hint: "1234", broken: false };
const FRESH: Ai = {
  fake: false,
  can_save_keys: true,
  providers: [
    { id: "openai", label: "OpenAI", llm: true, embed: true, key: null },
    { id: "anthropic", label: "Anthropic", llm: true, embed: false, key: null },
  ],
  llm: null,
  embed: null,
  switching: null,
  index: { chunks: 0, chars: 0 },
};
const READY: Ai = {
  ...FRESH,
  providers: FRESH.providers.map((p) => ({ ...p, key: saved })),
  llm: { provider: "anthropic", extract_model: "small", dream_provider: "anthropic", dream_model: "big" },
  embed: { provider: "openai", model: "embed-1" },
  index: { chunks: 1200, chars: 340000 },
};

/** Answers by path; a function gets the sent body. Reads of the settings give `now`. */
let now: Ai;
let answers: Record<string, (body: unknown) => unknown>;
beforeEach(() => {
  answers = {};
  calls.fetch.mockReset();
  calls.fetch.mockImplementation(async (path: string, init?: RequestInit) => {
    if (path === BASE) return now;
    if (path.startsWith(`${BASE}/models/`)) return { llm: ["small", "big"], embed: ["embed-1", "embed-2"] };
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    return answers[`${init?.method} ${path.slice(BASE.length)}`](body);
  });
});

function show(ai: Ai) {
  now = ai;
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <AiSettings />
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

test("a fresh server says what does not work yet, and takes a key", async () => {
  const user = show(FRESH);
  expect(await screen.findByText("아직 설정이 끝나지 않았습니다")).toBeInTheDocument();
  expect(within(screen.getByRole("form", { name: "검색용" })).queryByRole("option", { name: /Anthropic/ })).not.toBeInTheDocument();
  const sent: unknown[] = [];
  answers["PUT /keys/openai"] = (body) => {
    sent.push(body);
    if (sent.length === 1) throw new ApiError(422, "OpenAI: Incorrect API key (HTTP 401)");
    return { ...FRESH, providers: [{ ...FRESH.providers[0], key: saved }, FRESH.providers[1]] };
  };
  await user.click(screen.getByRole("button", { name: "OpenAI 키 넣기" }));
  await user.type(screen.getByLabelText("API 키"), "key-value-1234");
  await user.click(screen.getByRole("button", { name: "확인하고 저장" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Incorrect API key");
  await user.click(screen.getByRole("button", { name: "확인하고 저장" }));
  expect(await screen.findByText(/저장된 키 ····1234/)).toBeInTheDocument();
  expect(sent[1]).toEqual({ key: "key-value-1234" });
  expect(screen.queryByDisplayValue("key-value-1234")).not.toBeInTheDocument();
});

test("notes and pages can come from different companies; changing one keeps the other", async () => {
  const user = show(READY);
  const form = within(await screen.findByRole("form", { name: "정리용" }));
  const save = form.getByRole("button", { name: "저장" });
  expect(save).toBeDisabled(); // nothing changed yet
  await pickOption(form.getByLabelText("노트 뽑기 회사"), "OpenAI");
  expect(form.getByLabelText(/노트 뽑기 모델/)).toHaveTextContent("고르세요");
  expect(form.getByLabelText(/페이지 정리 모델/)).toHaveTextContent("big");
  expect(save).toBeDisabled(); // the new company has no model yet
  await waitFor(() => expect(form.getByLabelText(/노트 뽑기 모델/)).toBeEnabled());
  await pickOption(form.getByLabelText(/노트 뽑기 모델/), "small");
  const llm = { provider: "openai", extract_model: "small", dream_provider: "anthropic", dream_model: "big" } as const;
  const body = vi.fn(() => ({ ...READY, llm }));
  answers["PUT /llm"] = body;
  await user.click(save);
  expect(body).toHaveBeenCalledWith(llm);
});

test("a new search model says what it will send, then shows how far it is", async () => {
  const user = show(READY);
  const form = within(await screen.findByRole("form", { name: "검색용" }));
  expect(form.queryByText(/색인을 다시/)).not.toBeInTheDocument();
  await pickOption(form.getByLabelText("검색 모델"), "embed-2");
  expect(form.getByText(/기억 조각 1,200개\(글자 340,000자\)/)).toBeInTheDocument();
  const switching = { provider: "openai", model: "embed-2", done: 300, total: 1200, error: "OpenAI: 크레딧 없음" } as const;
  answers["PUT /embed"] = () => (now = { ...READY, switching });
  await user.click(form.getByRole("button", { name: "저장" }));
  expect(await screen.findByText(/300 \/ 1,200/)).toBeInTheDocument();
  expect(screen.getByText(/크레딧 없음/)).toBeInTheDocument();
});

test("without a server secret keys cannot be typed in, and a key that no longer opens is told apart", async () => {
  show({ ...READY, can_save_keys: false, providers: [{ ...READY.providers[0], key: { ...saved, broken: true } }, READY.providers[1]] });
  expect(await screen.findByText(/MEMORY_SECRET_KEY가 없어/)).toBeInTheDocument();
  expect(screen.getByText(/저장한 키를 열 수 없습니다/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /키 (넣기|바꾸기)/ })).not.toBeInTheDocument();
});
