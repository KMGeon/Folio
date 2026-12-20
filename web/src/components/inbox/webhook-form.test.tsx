import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test, vi } from "vitest";

const api = vi.hoisted(() => ({ saveWebhook: vi.fn(), deleteWebhook: vi.fn(), testWebhook: vi.fn() }));
const spies = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn() }));

vi.mock("@/lib/api/inbox", async (importActual) => ({ ...(await importActual<object>()), ...api }));
vi.mock("@/components/app/notify", () => ({ notify: spies }));

import { ApiError } from "@/lib/api/client";

import { HOOK, agent } from "./test-fixtures";
import { WebhookForm, testSummary, webhookUrlProblem } from "./webhook-form";

// 가짜 비밀값은 실행할 때 조립한다 (저장소에 키 모양 문자열을 두지 않는다).
const SECRET = `whsec_${btoa("test-secret")}`;

beforeEach(() => {
  for (const fn of Object.values(api)) fn.mockReset();
  spies.success.mockReset();
});

describe("webhookUrlProblem", () => {
  test("wants a web address", () => {
    expect(webhookUrlProblem("")).toBe("주소를 넣어 주세요");
    expect(webhookUrlProblem("hermes.local")).toMatch(/https/);
    expect(webhookUrlProblem("ftp://x.example")).toMatch(/https/);
    expect(webhookUrlProblem(" https://x.example/hook ")).toBeNull();
    expect(webhookUrlProblem("http://100.64.0.5:8644/hook")).toBeNull();
  });
});

describe("testSummary", () => {
  test("says whether it worked, the status and the reason", () => {
    expect(testSummary({ ok: true, status: 200, detail: "" })).toBe("성공 · 응답 200");
    expect(testSummary({ ok: false, status: 401, detail: "서명이 맞지 않습니다" })).toBe("실패 · 응답 401 · 서명이 맞지 않습니다");
    expect(testSummary({ ok: false, status: null, detail: "연결하지 못했습니다" })).toBe("실패 · 응답 없음 · 연결하지 못했습니다");
  });
});

describe("WebhookForm", () => {
  test("without a webhook: saving shows the secret once, with a warning and a copy button", async () => {
    api.saveWebhook.mockResolvedValue({ url: "https://h.example/x", secret: SECRET, created_at: "2026-12-06T00:00:00Z" });
    const onChanged = vi.fn();
    render(<WebhookForm agent={agent({ name: "hermes" })} onChanged={onChanged} />);
    await userEvent.type(screen.getByRole("textbox", { name: "웹훅 주소" }), "https://h.example/x");
    await userEvent.click(screen.getByRole("button", { name: "웹훅 켜기" }));
    await waitFor(() => expect(api.saveWebhook).toHaveBeenCalledWith("hermes", "https://h.example/x"));
    expect(onChanged).toHaveBeenCalled();
    expect(screen.getByText("서명 비밀값은 지금 한 번만 보입니다")).toBeInTheDocument();
    expect(screen.getByText(SECRET)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "비밀값 복사" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "옮겨 두었습니다" }));
    expect(screen.queryByText(SECRET)).not.toBeInTheDocument();
  });

  test("a bad address is caught before asking the server", async () => {
    render(<WebhookForm agent={agent({ name: "hermes" })} onChanged={vi.fn()} />);
    await userEvent.type(screen.getByRole("textbox", { name: "웹훅 주소" }), "hermes");
    await userEvent.click(screen.getByRole("button", { name: "웹훅 켜기" }));
    expect(api.saveWebhook).not.toHaveBeenCalled();
    expect(screen.getAllByText("https:// 로 시작하는 주소를 넣어 주세요").length).toBeGreaterThan(0);
  });

  test("the server's refusal is shown", async () => {
    api.saveWebhook.mockRejectedValue(new ApiError(400, "내부 주소로는 보낼 수 없습니다"));
    render(<WebhookForm agent={agent({ name: "hermes" })} onChanged={vi.fn()} />);
    await userEvent.type(screen.getByRole("textbox", { name: "웹훅 주소" }), "https://192.0.2.10/x");
    await userEvent.click(screen.getByRole("button", { name: "웹훅 켜기" }));
    expect(await screen.findByText("내부 주소로는 보낼 수 없습니다")).toHaveAttribute("role", "alert");
  });

  test("with a webhook: shows it, sends a test and reports the result", async () => {
    api.testWebhook.mockResolvedValue({ ok: false, status: 401, detail: "서명이 맞지 않습니다" });
    render(<WebhookForm agent={agent({ name: "hermes", webhook: HOOK })} onChanged={vi.fn()} />);
    expect(screen.getByText(HOOK.url)).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "웹훅 주소" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "시험 보내기" }));
    await waitFor(() => expect(api.testWebhook).toHaveBeenCalledWith("hermes"));
    expect(await screen.findByText("시험 보내기 실패 · 응답 401 · 서명이 맞지 않습니다")).toBeInTheDocument();
  });

  test("changing the address opens the form with the old one", async () => {
    render(<WebhookForm agent={agent({ name: "hermes", webhook: HOOK })} onChanged={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "주소 바꾸기" }));
    expect(screen.getByRole("textbox", { name: "웹훅 주소" })).toHaveValue(HOOK.url);
    expect(screen.getByText(/비밀값도 새로 만들어집니다/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "취소" }));
    expect(screen.queryByRole("textbox", { name: "웹훅 주소" })).not.toBeInTheDocument();
  });

  test("turning the webhook off asks first", async () => {
    api.deleteWebhook.mockResolvedValue(undefined);
    const onChanged = vi.fn();
    render(<WebhookForm agent={agent({ name: "hermes", webhook: HOOK })} onChanged={onChanged} />);
    await userEvent.click(screen.getByRole("button", { name: "웹훅 끄기" }));
    expect(api.deleteWebhook).not.toHaveBeenCalled();
    const dialog = await screen.findByRole("alertdialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "웹훅 끄기" }));
    await waitFor(() => expect(api.deleteWebhook).toHaveBeenCalledWith("hermes"));
    expect(onChanged).toHaveBeenCalled();
    expect(spies.success).toHaveBeenCalled();
  });
});

