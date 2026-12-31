import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";

import type { AiAnswer, AiSettings as Ai, ProviderId } from "@/lib/api/ai";
import { ApiError } from "@/lib/api/client";

const calls = vi.hoisted(() => ({ fetch: vi.fn() }));
vi.mock("@/lib/api/client", async (orig) => ({
  ...(await orig<typeof import("@/lib/api/client")>()),
  apiFetch: (...args: unknown[]) => calls.fetch(...args),
}));
const notices = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn() }));
vi.mock("@/components/app/notify", () => ({ notify: notices }));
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
    { id: "openai", label: "OpenAI", llm: true, embed: true, rerank: false, key: null, status: null, preset: preset("openai", "openai") },
    { id: "anthropic", label: "Anthropic", llm: true, embed: false, rerank: false, key: null, status: null, preset: preset("anthropic", "voyage") },
    { id: "voyage", label: "Voyage AI", llm: false, embed: true, rerank: true, key: null, status: null, preset: null },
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
  rerank: { provider: "voyage", model: "rank-1" },
  index: { chunks: 1200, chars: 340000 },
};

/** Answers by path; a function gets the sent body. Reads of the settings give `now`. */
let now: Ai;
let role: string;
let answers: Record<string, (body: unknown) => unknown>;
let usage: () => unknown;
beforeEach(() => {
  answers = {};
  usage = () => ({ usage: [{ day: "2026-01-01", provider: "anthropic", model: "small", purpose: "extract", calls: 1439, input_tokens: 1, output_tokens: 1, rate_limited: 0, avg_latency_ms: 1 }], jobs: [] });
  role = "admin";
  calls.fetch.mockReset();
  calls.fetch.mockImplementation(async (path: string, init?: RequestInit) => {
    if (path === BASE) return now;
    if (path === "/api/me") return { role };
    if (path === "/api/usage?days=7") return usage();
    if (path.startsWith(`${BASE}/models/`)) return { llm: ["small", "big"], embed: ["embed-1", "embed-2"] };
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    return answers[`${init?.method} ${path.slice(BASE.length)}`](body);
  });
});

function show(ai: Ai, screenUnderTest = <AiSettings />) {
  now = ai;
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      {screenUnderTest}
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

const row = async (table: "AI 모델" | "API 키", name: string) =>
  within(await within(await screen.findByRole("table", { name: table })).findByRole("row", { name: new RegExp(`^${name}`) }));
/** Presses a button of the screen and gives back the window it opens. */
async function openWith(user: ReturnType<typeof show>, button: string) {
  await user.click(await screen.findByRole("button", { name: button }));
  return within(screen.getByRole("dialog"));
}
const saveButton = (dialog: ReturnType<typeof within>) => dialog.getByRole("button", { name: "확인하고 저장" });

test("one company and its key are all a fresh server needs", async () => {
  const user = show(FRESH);
  expect(await screen.findByText("AI 회사를 골라 시작하세요")).toBeInTheDocument();
  expect((await row("AI 모델", "노트 뽑기")).getByText("꺼짐")).toBeInTheDocument();
  expect((await row("AI 모델", "순위 매기기")).getByText("Voyage AI 키 필요")).toBeInTheDocument();
  const dialog = await openWith(user, "회사 고르기");
  expect(dialog.getByRole("radio", { name: "OpenAI" })).toBeChecked();
  expect(dialog.getByText("openai-embed")).toBeInTheDocument();
  expect(dialog.queryByLabelText(/Voyage/)).not.toBeInTheDocument();
  expect(saveButton(dialog)).toBeDisabled();
  await user.type(dialog.getByLabelText("OpenAI API 키"), " key-value-1234 ");
  const body = vi.fn(() => (now = READY));
  answers["PUT /setup"] = body;
  await user.click(saveButton(dialog));
  expect(body).toHaveBeenCalledWith({ provider: "openai", key: "key-value-1234", voyage_key: null });
  await waitFor(() => expect(screen.queryByText("AI 회사를 골라 시작하세요")).not.toBeInTheDocument());
  expect(screen.queryByDisplayValue(/key-value/)).not.toBeInTheDocument();
});

test("Claude asks for the Voyage key too, and a refusal keeps what was typed", async () => {
  const user = show(FRESH);
  const dialog = await openWith(user, "노트 뽑기 회사 고르기"); // the row of work nobody does leads to the same window
  await user.type(dialog.getByLabelText("OpenAI API 키"), "openai-key-1");
  await user.click(dialog.getByRole("radio", { name: "Claude" }));
  const key = dialog.getByLabelText("Claude API 키");
  expect(key).toHaveValue(""); // one company's key never goes to another
  await user.type(key, "claude-key-1");
  expect(saveButton(dialog)).toBeDisabled();
  await user.type(dialog.getByLabelText("Voyage AI API 키"), "voyage-key-1");
  const body = vi.fn(() => {
    throw new ApiError(422, "Voyage AI: API 키를 확인해 주세요 (HTTP 401)");
  });
  answers["PUT /setup"] = body;
  await user.click(saveButton(dialog));
  expect(await dialog.findByRole("alert")).toHaveTextContent("Voyage AI: API 키를 확인");
  expect(body).toHaveBeenCalledWith({ provider: "anthropic", key: "claude-key-1", voyage_key: "voyage-key-1" });
  expect(key).toHaveValue("claude-key-1");
});

test("changing the company of a running server says that search stays, and asks for no key it has", async () => {
  const user = show(READY);
  const dialog = await openWith(user, "회사 한 번에 바꾸기");
  expect(dialog.getByRole("radio", { name: "Claude" })).toBeChecked();
  expect(saveButton(dialog)).toBeDisabled(); // nothing changed yet
  await user.click(dialog.getByRole("radio", { name: "OpenAI" }));
  expect(dialog.queryByLabelText(/API 키/)).not.toBeInTheDocument();
  expect(dialog.getByText("embed-1 (지금 그대로)")).toBeInTheDocument();
  expect(saveButton(dialog)).toBeEnabled();
});

test("a server that tidies but cannot search is asked only for what search lacks", async () => {
  const user = show({ ...READY, embed: null, rerank: null, providers: READY.providers.map((p) => (p.id === "voyage" ? { ...p, key: null } : p)) });
  expect(await screen.findByText("검색용 모델이 없습니다")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "회사 한 번에 바꾸기" })).not.toBeInTheDocument(); // the notice has the button
  const dialog = await openWith(user, "회사 고르기");
  expect(dialog.queryByLabelText("Claude API 키")).not.toBeInTheDocument();
  await user.type(dialog.getByLabelText("Voyage AI API 키"), "voyage-key-1");
  const body = vi.fn(() => READY);
  answers["PUT /setup"] = body;
  await user.click(saveButton(dialog));
  expect(body).toHaveBeenCalledWith({ provider: "anthropic", key: null, voyage_key: "voyage-key-1" });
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

test("the tables say who does what and how often; without the counts they still work", async () => {
  usage = () => {
    throw new ApiError(502, "memory");
  };
  show(READY);
  const notes = await row("AI 모델", "노트 뽑기");
  expect(notes.getAllByRole("cell").map((c) => c.textContent)).toEqual(["노트 뽑기대화에서 남길 사실을 고르고, 하루의 한 일을 정리합니다", "Claude", "small", "-", "켜짐", "바꾸기"]);
  expect((await row("AI 모델", "순위 매기기")).getByText("자동")).toBeInTheDocument();
  expect((await row("API 키", "Claude")).getByText("노트 뽑기, 페이지 정리")).toBeInTheDocument();
});

test("the calls of the last days stand in both tables", async () => {
  show(READY);
  expect(await (await row("AI 모델", "노트 뽑기")).findByText("1,439")).toBeInTheDocument();
  expect((await row("API 키", "Claude")).getByText("1,439")).toBeInTheDocument();
});

test("a key is given in its row, a wrong one says so, and what was typed never stays on the screen", async () => {
  const user = show(FRESH);
  expect((await row("API 키", "OpenAI")).getByText("정리, 검색에 쓸 수 있음")).toBeInTheDocument();
  const sent: unknown[] = [];
  answers["PUT /keys/openai"] = (body) => {
    sent.push(body);
    if (sent.length === 1) throw new ApiError(422, "OpenAI: Incorrect API key (HTTP 401)");
    return { ...FRESH, providers: [{ ...FRESH.providers[0], key: saved }, ...FRESH.providers.slice(1)] };
  };
  const dialog = await openWith(user, "OpenAI 키 넣기");
  await user.type(dialog.getByLabelText("OpenAI API 키"), " key-value-1234 ");
  await user.click(saveButton(dialog));
  expect(await dialog.findByRole("alert")).toHaveTextContent("Incorrect API key");
  await user.click(saveButton(dialog));
  expect(await screen.findByText("····1234")).toBeInTheDocument();
  expect(sent[1]).toEqual({ key: "key-value-1234" });
  expect(screen.queryByDisplayValue(/key-value-1234/)).not.toBeInTheDocument();
});

test("a key from the environment can be replaced here but not removed", async () => {
  const env = { source: "env", hint: "", broken: false };
  const user = show({ ...READY, providers: READY.providers.map((p) => ({ ...p, key: env })) });
  const claude = await row("API 키", "Claude");
  expect(claude.getByText("환경 변수")).toBeInTheDocument();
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
  const dialog = await openWith(user, "노트 뽑기 모델 바꾸기");
  expect(dialog.getByRole("radio", { name: "Claude" })).toBeChecked();
  expect(dialog.getByLabelText("모델")).toHaveTextContent("small");
  expect(saveButton(dialog)).toBeDisabled(); // nothing changed yet
  await user.click(dialog.getByRole("radio", { name: "OpenAI" }));
  expect(dialog.getByLabelText("모델")).toHaveTextContent("openai-small"); // the one that company is known for
  await waitFor(() => expect(calls.fetch).toHaveBeenCalledWith(`${BASE}/models/openai`, expect.anything()));
  await pickOption(dialog.getByLabelText("모델"), "big");
  const llm = { provider: "openai", extract_model: "big", dream_provider: "anthropic", dream_model: "big" } as const;
  const body = vi.fn(() => ({ ...READY, llm }));
  answers["PUT /llm"] = body;
  await user.click(saveButton(dialog));
  expect(body).toHaveBeenCalledWith(llm);
  expect(await (await row("AI 모델", "노트 뽑기")).findByText("OpenAI")).toBeInTheDocument();
});

test("a company without a key is asked for it in the same window, and a refused model does not lose the key", async () => {
  const noKey = { ...READY, providers: READY.providers.map((p) => (p.id === "openai" ? { ...p, key: null } : p)), embed: { provider: "voyage", model: "v" } } as Ai;
  const user = show(noKey);
  const dialog = await openWith(user, "페이지 정리 모델 바꾸기");
  await user.click(dialog.getByRole("radio", { name: "OpenAI" }));
  expect(saveButton(dialog)).toBeDisabled();
  await user.type(dialog.getByLabelText("OpenAI API 키"), "openai-key-1");
  const giveKey = vi.fn(() => ({ ...READY, embed: noKey.embed }));
  answers["PUT /keys/openai"] = giveKey;
  let tries = 0;
  const llm = { provider: "anthropic", extract_model: "small", dream_provider: "openai", dream_model: "openai-big" } as const;
  const change = vi.fn(() => {
    if (++tries === 1) throw new ApiError(422, "OpenAI: model not found (HTTP 404)");
    return { ...READY, llm };
  });
  answers["PUT /llm"] = change;
  await user.click(saveButton(dialog));
  expect(await dialog.findByRole("alert")).toHaveTextContent("model not found");
  expect(dialog.queryByLabelText("OpenAI API 키")).not.toBeInTheDocument(); // saved, so not asked again
  await user.click(saveButton(dialog));
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  expect(giveKey).toHaveBeenCalledTimes(1);
  expect(change).toHaveBeenLastCalledWith(llm);
});

test("a new search model says what it will send, then shows how far it is", async () => {
  const user = show(READY);
  const dialog = await openWith(user, "검색 모델 바꾸기");
  expect(dialog.queryByText(/색인을 다시/)).not.toBeInTheDocument();
  await pickOption(dialog.getByLabelText("모델"), "embed-2");
  expect(dialog.getByText(/기억 조각 1,200개\(글자 340,000자\)/)).toBeInTheDocument();
  const switching = { provider: "openai", model: "embed-2", done: 300, total: 1200, error: "OpenAI: 크레딧 없음" } as const;
  answers["PUT /embed"] = () => (now = { ...READY, switching });
  await user.click(saveButton(dialog));
  expect(await screen.findByText(/300 \/ 1,200/)).toBeInTheDocument();
  expect(screen.getByText(/크레딧 없음/)).toBeInTheDocument();
  expect((await row("AI 모델", "검색")).getByText("색인 25%")).toBeInTheDocument();
  // It can be turned back: the window starts from the model the index is being built for.
  expect((await openWith(user, "검색 모델 바꾸기")).getByLabelText("모델")).toHaveTextContent("embed-2");
});

test("a key that no longer opens names the work that stopped and leads to that key", async () => {
  const user = show({ ...READY, providers: READY.providers.map((p) => (p.id === "anthropic" ? { ...p, key: { ...saved, broken: true } } : p)) });
  const alert = within(await screen.findByRole("alert"));
  expect(alert.getByText("Claude 키를 열 수 없습니다")).toBeInTheDocument();
  expect(alert.getByText(/멈춘 일: 노트 뽑기, 페이지 정리/)).toBeInTheDocument();
  expect((await row("AI 모델", "페이지 정리")).getByText("멈춤")).toBeInTheDocument();
  expect((await row("API 키", "Claude")).getByText("열 수 없음")).toBeInTheDocument();
  expect((await openWith(user, "Claude 키 다시 넣기")).getByLabelText("Claude API 키")).toBeInTheDocument();
});

/** Claude, which does the notes and the pages, last answered this. */
const claudeSaid = (state: AiAnswer): Ai => ({
  ...READY,
  providers: READY.providers.map((p) => ({ ...p, status: { state: p.id === "anthropic" ? state : "ok", at: new Date().toISOString() } })),
});

test("a company out of credit is named with the work it stopped; once it is paid, one press puts it right", async () => {
  const user = show(claudeSaid("no_credit"));
  const alert = within(await screen.findByRole("alert"));
  expect(alert.getByText("Claude 잔액이 없거나 지출 한도에 닿았습니다")).toBeInTheDocument();
  expect(alert.getByText(/멈춘 일: 노트 뽑기, 페이지 정리/)).toBeInTheDocument();
  expect((await row("AI 모델", "노트 뽑기")).getByText("멈춤")).toBeInTheDocument();
  expect((await row("API 키", "Claude")).getByText("잔액 없음")).toBeInTheDocument();
  expect((await row("API 키", "OpenAI")).getByText("정상")).toBeInTheDocument();
  answers["POST /check"] = () => claudeSaid("ok");
  await user.click(alert.getByRole("button", { name: "지금 확인" }));
  expect(await (await row("API 키", "Claude")).findByText("정상")).toBeInTheDocument();
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  expect(notices.success).toHaveBeenCalledWith(expect.any(String), "OpenAI 정상, Claude 정상, Voyage AI 정상");
});

test("a refused key leads to a new one, and a check that fails says why", async () => {
  const user = show(claudeSaid("key_refused"));
  answers["POST /check"] = () => {
    throw new ApiError(502, "기억 서버에 연결할 수 없습니다");
  };
  await user.click(await screen.findByRole("button", { name: "지금 확인" }));
  await waitFor(() => expect(notices.error).toHaveBeenCalledWith("확인하지 못했습니다", "기억 서버에 연결할 수 없습니다"));
  expect((await openWith(user, "Claude 새 키 넣기")).getByLabelText("Claude API 키")).toBeInTheDocument();
});

test("with no key there is nothing to check", async () => {
  show(FRESH);
  await row("API 키", "OpenAI");
  expect(screen.queryByRole("button", { name: "지금 확인" })).not.toBeInTheDocument();
});

test("without a server secret the card says how to turn keys on, and offers no button that cannot work", async () => {
  show({ ...READY, can_save_keys: false });
  expect(await screen.findByText(/서버에 키를 잠글 열쇠\(MEMORY_SECRET_KEY\)가 없어/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /키 (넣기|바꾸기|지우기)/ })).not.toBeInTheDocument();
});
