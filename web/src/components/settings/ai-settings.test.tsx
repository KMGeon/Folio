import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";

import type { AiSettings as Ai, ProviderId } from "@/lib/api/ai";
import { ApiError } from "@/lib/api/client";

const calls = vi.hoisted(() => ({ fetch: vi.fn() }));
vi.mock("@/lib/api/client", async (orig) => ({
  ...(await orig<typeof import("@/lib/api/client")>()),
  apiFetch: (...args: unknown[]) => calls.fetch(...args),
}));
import { AiKeys } from "./ai-keys";
import { AiMissingNotice } from "./ai-missing-notice";
import { AiSettings } from "./ai-settings";
import { pickOption } from "@/test/pick-option";

const BASE = "/memory/api/memory/ai";
const saved = { source: "saved", hint: "1234", broken: false };
const preset = (id: string, embed: ProviderId) => ({ extract_model: `${id}-small`, dream_model: `${id}-big`, embed_provider: embed, embed_model: `${embed}-embed` });
const FRESH: Ai = {
  fake: false,
  can_save_keys: true,
  providers: [
    { id: "openai", label: "OpenAI", llm: true, embed: true, rerank: false, key: null, preset: preset("openai", "openai") },
    { id: "anthropic", label: "Anthropic", llm: true, embed: false, rerank: false, key: null, preset: preset("anthropic", "voyage") },
    { id: "voyage", label: "Voyage AI", llm: false, embed: true, rerank: true, key: null, preset: null },
  ],
  llm: null,
  embed: null,
  rerank: null,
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
let role: string;
let answers: Record<string, (body: unknown) => unknown>;
beforeEach(() => {
  answers = {};
  role = "admin";
  calls.fetch.mockReset();
  calls.fetch.mockImplementation(async (path: string, init?: RequestInit) => {
    if (path === BASE) return now;
    if (path === "/api/me") return { role };
    if (path.startsWith(`${BASE}/models/`)) return { llm: ["small", "big"], embed: ["embed-1", "embed-2"] };
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    return answers[`${init?.method} ${path.slice(BASE.length)}`](body);
  });
});

const setupForm = async () => within(await screen.findByRole("form", { name: "AI 회사" }));
const openAdvanced = async (user: ReturnType<typeof show>) => user.click(await screen.findByRole("button", { name: /^고급/ }));

function show(ai: Ai, screenUnderTest = <><AiSettings /><AiKeys /></>) {
  now = ai;
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      {screenUnderTest}
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

test("one company and its key are all a fresh server needs", async () => {
  const user = show(FRESH);
  const form = await setupForm();
  const save = form.getByRole("button", { name: "확인하고 저장" });
  expect(form.getByRole("radio", { name: "OpenAI" })).toBeChecked();
  expect(form.getByText("openai-embed")).toBeInTheDocument();
  expect(form.getByLabelText("Voyage API 키 (선택)")).toBeInTheDocument();
  expect(save).toBeDisabled();
  await user.type(form.getByLabelText("OpenAI API 키"), " key-value-1234 ");
  const body = vi.fn(() => (now = READY));
  answers["PUT /setup"] = body;
  await user.click(save);
  expect(body).toHaveBeenCalledWith({ provider: "openai", key: "key-value-1234", voyage_key: null });
  await waitFor(() => expect(screen.queryByText("아직 설정이 끝나지 않았습니다")).not.toBeInTheDocument());
  expect(screen.queryByDisplayValue(/key-value/)).not.toBeInTheDocument();
});

test("Claude asks for the Voyage key too, and a refusal keeps what was typed", async () => {
  const user = show(FRESH);
  const form = await setupForm();
  await user.type(form.getByLabelText("OpenAI API 키"), "openai-key-1");
  await user.click(form.getByRole("radio", { name: "Claude" }));
  const key = form.getByLabelText("Claude API 키");
  expect(key).toHaveValue(""); // one company's key never goes to another
  const save = form.getByRole("button", { name: "확인하고 저장" });
  await user.type(key, "claude-key-1");
  expect(save).toBeDisabled();
  await user.type(form.getByLabelText("Voyage API 키"), "voyage-key-1");
  const body = vi.fn(() => {
    throw new ApiError(422, "Voyage AI: API 키를 확인해 주세요 (HTTP 401)");
  });
  answers["PUT /setup"] = body;
  await user.click(save);
  expect(await form.findByRole("alert")).toHaveTextContent("Voyage AI: API 키를 확인");
  expect(body).toHaveBeenCalledWith({ provider: "anthropic", key: "claude-key-1", voyage_key: "voyage-key-1" });
  expect(key).toHaveValue("claude-key-1");
});

test("changing the company of a running server says that search stays, and asks for no key it has", async () => {
  const user = show(READY);
  const form = await setupForm();
  expect(form.getByRole("radio", { name: "Claude" })).toBeChecked();
  const save = form.getByRole("button", { name: "확인하고 저장" });
  expect(save).toBeDisabled(); // nothing changed yet
  await user.click(form.getByRole("radio", { name: "OpenAI" }));
  expect(form.queryByLabelText(/API 키/)).not.toBeInTheDocument();
  expect(form.getByText("embed-1 (지금 그대로)")).toBeInTheDocument();
  expect(save).toBeEnabled();
});

test("an admin of a server without AI is sent to the settings; nobody else is", async () => {
  show(FRESH, <AiMissingNotice />);
  expect(await screen.findByRole("link", { name: "AI 설정하기" })).toHaveAttribute("href", "/settings");
});

test.each([["member", FRESH], ["admin", READY]])("no notice for a %s with nothing to do", async (who, ai) => {
  role = who;
  show(ai, <AiMissingNotice />);
  await waitFor(() => expect(calls.fetch).toHaveBeenCalledTimes(who === "admin" ? 2 : 1));
  expect(screen.queryByRole("link")).not.toBeInTheDocument();
});

const keyRow = async (name: string) => {
  const card = within(await screen.findByRole("region", { name: "API 키" }));
  return within(card.getAllByRole("listitem").find((row) => within(row).queryByText(name))!);
};

test("a fresh server says what does not work yet, and takes a key without opening anything", async () => {
  const user = show(FRESH);
  expect(await screen.findByText("아직 설정이 끝나지 않았습니다")).toBeInTheDocument();
  expect((await keyRow("OpenAI")).getByText("정리용 · 검색용으로 쓸 수 있음")).toBeInTheDocument();
  const sent: unknown[] = [];
  answers["PUT /keys/openai"] = (body) => {
    sent.push(body);
    if (sent.length === 1) throw new ApiError(422, "OpenAI: Incorrect API key (HTTP 401)");
    return { ...FRESH, providers: [{ ...FRESH.providers[0], key: saved }, ...FRESH.providers.slice(1)] };
  };
  await user.click(screen.getByRole("button", { name: "OpenAI 키 넣기" }));
  const dialog = within(screen.getByRole("dialog"));
  await user.type(dialog.getByLabelText("새 API 키"), " key-value-1234 ");
  await user.click(dialog.getByRole("button", { name: "확인하고 저장" }));
  expect(await dialog.findByRole("alert")).toHaveTextContent("Incorrect API key");
  await user.click(dialog.getByRole("button", { name: "확인하고 저장" }));
  expect(await screen.findByText("····1234")).toBeInTheDocument();
  expect(sent[1]).toEqual({ key: "key-value-1234" });
  expect(screen.queryByDisplayValue(/key-value-1234/)).not.toBeInTheDocument();
});

test("each key says what it is used for, and one from the environment can be replaced here", async () => {
  const env = { source: "env", hint: "", broken: false };
  const user = show({
    ...READY,
    providers: READY.providers.map((p) => (p.id === "openai" ? p : { ...p, key: env })),
    embed: { provider: "voyage", model: "voyage-embed" },
  });
  expect((await keyRow("OpenAI")).getByText("정리용 · 검색용으로 쓸 수 있음")).toBeInTheDocument();
  expect((await keyRow("Voyage AI")).getByText("검색 · 검색 순위에 쓰는 중")).toBeInTheDocument();
  const claude = await keyRow("Claude");
  expect(claude.getByText("노트 뽑기 · 페이지 정리에 쓰는 중")).toBeInTheDocument();
  expect(claude.getByText("환경 변수 키")).toBeInTheDocument();
  expect(claude.queryByRole("button", { name: "Claude 키 지우기" })).not.toBeInTheDocument(); // not ours to remove
  await user.click(claude.getByRole("button", { name: "Claude 키 바꾸기" }));
  expect(screen.getByRole("dialog")).toHaveTextContent("환경 변수 키 대신 이 키를 씁니다");
});

test("a saved key is removed only after asking, and a refusal is shown where it was asked", async () => {
  const user = show(READY);
  const remove = vi.fn(() => {
    throw new ApiError(422, "지금 쓰는 회사의 키입니다. 다른 회사로 바꾼 뒤 지워 주세요");
  });
  answers["DELETE /keys/anthropic"] = remove;
  await user.click(await screen.findByRole("button", { name: "Claude 키 지우기" }));
  expect(remove).not.toHaveBeenCalled();
  const dialog = within(screen.getByRole("alertdialog"));
  await user.click(dialog.getByRole("button", { name: "지우기" }));
  expect(await dialog.findByRole("alert")).toHaveTextContent("다른 회사로 바꾼 뒤");
});

test("notes and pages can come from different companies; changing one keeps the other", async () => {
  const user = show(READY);
  await openAdvanced(user);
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
  await openAdvanced(user);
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

test("without a server secret the card says how to turn keys on, and a key that no longer opens is told apart", async () => {
  show({ ...READY, can_save_keys: false, providers: [{ ...READY.providers[0], key: { ...saved, broken: true } }, ...READY.providers.slice(1)] });
  expect(await screen.findByText(/서버에 키를 잠글 열쇠\(MEMORY_SECRET_KEY\)가 없어/)).toBeInTheDocument();
  expect(screen.getByText(/저장한 키를 열 수 없습니다/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /키 (넣기|바꾸기|지우기)/ })).not.toBeInTheDocument();
});
