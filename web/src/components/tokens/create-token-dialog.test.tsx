import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, describe, expect, test, vi } from "vitest";

const api = vi.hoisted(() => ({ createToken: vi.fn() }));
const me = vi.hoisted(() => ({ role: "member" }));

vi.mock("@/lib/api/tokens", () => ({
  createToken: api.createToken,
  tokensQueryKey: ["tokens"],
}));
vi.mock("@/lib/api/me", () => ({ useMe: () => ({ role: me.role }) }));

import { CreateTokenDialog } from "./create-token-dialog";

const RAW = `folio_${"a".repeat(43)}`;

function Harness() {
  const [open, setOpen] = useState(true);
  return (
    <>
      <button onClick={() => setOpen(true)}>열기</button>
      <CreateTokenDialog open={open} onOpenChange={setOpen} />
    </>
  );
}

function setup() {
  const client = new QueryClient();
  render(
    <QueryClientProvider client={client}>
      <Harness />
    </QueryClientProvider>,
  );
  return client;
}

beforeEach(() => {
  me.role = "member";
  api.createToken.mockReset();
  api.createToken.mockResolvedValue({
    id: "1",
    name: "노트북",
    agent: null,
    prefix: "folio_aaaa",
    scopes: ["memory"],
    created_at: "2026-11-18T00:00:00Z",
    last_used_at: null,
    token: RAW,
  });
});

describe("CreateTokenDialog", () => {
  test("keeps the button off for an empty name and for 61 characters", async () => {
    setup();
    const button = screen.getByRole("button", { name: "만들기" });
    // Astryx buttons stay focusable when off: aria-disabled, not the disabled attribute.
    expect(button).toBeDisabled();

    const input = screen.getByLabelText(/이름/);
    await userEvent.type(input, "가".repeat(60));
    expect(button).toBeEnabled();

    await userEvent.type(input, "가");
    expect(button).toBeDisabled();
  });

  test("shows the raw token once, then it is gone after close and reopen", async () => {
    setup();
    await userEvent.type(screen.getByLabelText(/이름/), "노트북");
    await userEvent.type(screen.getByLabelText(/에이전트/), " laptop ");
    await userEvent.click(screen.getByRole("button", { name: "만들기" }));

    expect(await screen.findByText(RAW)).toBeInTheDocument();
    expect(screen.getByText(/이 창을 닫으면 다시 볼 수 없습니다/)).toBeInTheDocument();
    expect(screen.getByText(/Authorization: Bearer/)).toBeInTheDocument();
    expect(screen.getByText(`주소: ${window.location.origin}/memory`)).toBeInTheDocument();
    expect(api.createToken).toHaveBeenCalledTimes(1);
    expect(api.createToken).toHaveBeenCalledWith("노트북", "laptop", ["memory"]);

    // Not pinned: it says that every program brings its own name.
    expect(screen.getByText(`folio-memory login --server ${window.location.origin} --agent <이름>`)).toBeInTheDocument();
    // A plugin's command is not on the PATH: those are sent to their own steps, in a new tab so the token stays.
    const start = screen.getByRole("link", { name: "시작하기 열기" });
    expect(start).toHaveAttribute("href", "/start");
    expect(start).toHaveAttribute("target", "_blank");
    expect(screen.getByText("명령줄 (pip으로 설치했을 때)")).toBeInTheDocument();
    expect(screen.getByText("X-Agent-Id: <이름>")).toBeInTheDocument();

    // Only the footer button closes the dialog once the token is shown.
    expect(screen.getAllByRole("button", { name: "닫기" })).toHaveLength(1);
    await userEvent.click(screen.getByRole("button", { name: "닫기" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());

    await userEvent.click(screen.getByRole("button", { name: "열기" }));
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    expect(screen.queryByText(RAW)).not.toBeInTheDocument();
    expect(screen.getByLabelText(/이름/)).toHaveValue("");
    expect(api.createToken).toHaveBeenCalledTimes(1);
  });

  test("Escape and an outside click do not discard a just-created token", async () => {
    const user = userEvent.setup();
    setup();
    await user.type(screen.getByLabelText(/이름/), "노트북");
    await user.click(screen.getByRole("button", { name: "만들기" }));
    await screen.findByText(RAW);

    await user.keyboard("{Escape}");
    await user.click(document.querySelector("[data-slot=dialog-overlay]")!);
    expect(screen.getByText(RAW)).toBeInTheDocument();
    // It holds something that would be lost, so it is announced as an alert dialog.
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "닫기" }));
    await waitFor(() => expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument());
  });

  test("a pinned token puts its name in every command: a device may have another one saved", async () => {
    api.createToken.mockResolvedValue({ id: "1", name: "노트북", agent: "laptop", token: RAW });
    setup();
    await userEvent.type(screen.getByLabelText(/이름/), "노트북");
    await userEvent.type(screen.getByLabelText(/에이전트/), "laptop");
    await userEvent.click(screen.getByRole("button", { name: "만들기" }));
    await screen.findByText(RAW);
    expect(screen.getByText(/이름으로만 쓸 수 있습니다/)).toHaveTextContent("laptop");
    expect(screen.getByText(`folio-memory login --server ${window.location.origin} --agent laptop`)).toBeInTheDocument();
    expect(screen.getByText("X-Agent-Id: laptop")).toBeInTheDocument();
    expect(screen.queryByText(/<이름>/)).not.toBeInTheDocument();
  });

  test("two submits in the same tick create one token", async () => {
    let resolve!: (v: unknown) => void;
    api.createToken.mockReturnValue(new Promise((r) => (resolve = r)));
    setup();
    await userEvent.type(screen.getByLabelText(/이름/), "노트북");
    const form = screen.getByRole("button", { name: "만들기" }).closest("form")!;
    fireEvent.submit(form);
    fireEvent.submit(form);
    expect(api.createToken).toHaveBeenCalledTimes(1);
    await act(async () => resolve({ id: "1", name: "노트북", agent: null, prefix: "folio_aaaa", created_at: "", last_used_at: null, token: RAW }));
  });

  test("clears the raw token when the parent closes the dialog", async () => {
    const client = new QueryClient();
    const view = (open: boolean) => (
      <QueryClientProvider client={client}>
        <CreateTokenDialog open={open} onOpenChange={() => {}} />
      </QueryClientProvider>
    );
    const { rerender } = render(view(true));
    await userEvent.type(screen.getByLabelText(/이름/), "노트북");
    await userEvent.click(screen.getByRole("button", { name: "만들기" }));
    await screen.findByText(RAW);

    rerender(view(false));
    rerender(view(true));
    expect(screen.queryByText(RAW)).not.toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "만들기" })).toBeInTheDocument();
  });

  test("sends null when the agent is left empty and keeps the raw token out of the query cache", async () => {
    const client = setup();
    await userEvent.type(screen.getByLabelText(/이름/), "집 서버");
    await userEvent.click(screen.getByRole("button", { name: "만들기" }));
    await screen.findByText(RAW);

    expect(api.createToken).toHaveBeenCalledWith("집 서버", null, ["memory"]);
    expect(JSON.stringify(client.getQueryCache().getAll().map((q) => q.state.data))).not.toContain(
      RAW,
    );
  });

  test("an ordinary token asks for the memory scope only; there is no session upload scope", async () => {
    setup();
    expect(screen.queryByRole("checkbox", { name: "세션 기록 업로드 허용" })).not.toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/이름/), "플러그인");
    await userEvent.click(screen.getByRole("button", { name: "만들기" }));
    await screen.findByText(RAW);
    expect(api.createToken).toHaveBeenCalledWith("플러그인", null, ["memory"]);
  });

  test("members do not see the job report box", () => {
    setup();
    expect(screen.queryByRole("checkbox", { name: "예약 작업 보고 전용" })).not.toBeInTheDocument();
  });

  test("an admin can make a token that only reports scheduled jobs", async () => {
    me.role = "master";
    setup();
    await userEvent.type(screen.getByLabelText(/이름/), "예약 작업 (집 서버)");
    await userEvent.click(screen.getByRole("checkbox", { name: "예약 작업 보고 전용" }));
    await userEvent.click(screen.getByRole("button", { name: "만들기" }));
    await screen.findByText(RAW);

    expect(api.createToken).toHaveBeenCalledWith("예약 작업 (집 서버)", null, ["jobs:report"]);
    expect(screen.getByText("~/.config/folio/jobs-token")).toBeInTheDocument();
  });

  test("a token that only reports jobs has no agent to pin, not even one typed before", async () => {
    me.role = "master";
    setup();
    await userEvent.type(screen.getByLabelText(/이름/), "집 서버");
    await userEvent.type(screen.getByLabelText("에이전트 고정 (선택)"), "home-server");
    await userEvent.click(screen.getByRole("checkbox", { name: "예약 작업 보고 전용" }));
    expect(screen.queryByLabelText("에이전트 고정 (선택)")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "만들기" }));
    await screen.findByText(RAW);
    expect(api.createToken).toHaveBeenCalledWith("집 서버", null, ["jobs:report"]);
  });

  test("copies the token and says so", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    setup();
    await userEvent.type(screen.getByLabelText(/이름/), "노트북");
    await userEvent.click(screen.getByRole("button", { name: "만들기" }));
    await screen.findByText(RAW);

    await userEvent.click(screen.getByRole("button", { name: "토큰 복사" }));

    expect(writeText).toHaveBeenCalledWith(RAW);
    expect(await screen.findByText("복사했습니다")).toBeInTheDocument();
  });

  test("falls back to selectable text when the clipboard is unavailable", async () => {
    Object.defineProperty(navigator, "clipboard", { value: undefined, configurable: true });
    setup();
    await userEvent.type(screen.getByLabelText(/이름/), "노트북");
    await userEvent.click(screen.getByRole("button", { name: "만들기" }));
    await screen.findByText(RAW);

    await userEvent.click(screen.getByRole("button", { name: "토큰 복사" }));

    expect(await screen.findByText(/직접 선택해 복사하세요/)).toBeInTheDocument();
    expect(screen.getByText(RAW).closest("[tabindex='-1']")).toHaveFocus();
  });

  test("shows the server message and stays on the form when creating fails", async () => {
    const { ApiError } = await import("@/lib/api/client");
    api.createToken.mockRejectedValue(new ApiError(409, "같은 이름의 토큰이 있습니다"));
    setup();
    await userEvent.type(screen.getByLabelText(/이름/), "노트북");
    await userEvent.click(screen.getByRole("button", { name: "만들기" }));

    // Astryx keeps empty role="alert" regions on <body>; look inside the dialog.
    const dialog = screen.getByRole("dialog");
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("같은 이름의 토큰이 있습니다");
    expect(screen.queryByText(/이 창을 닫으면/)).not.toBeInTheDocument();
  });
});
