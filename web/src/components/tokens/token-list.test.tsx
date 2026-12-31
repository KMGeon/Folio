import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  replace: vi.fn(),
  search: new URLSearchParams(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mocks.replace }),
  usePathname: () => "/tokens",
  useSearchParams: () => mocks.search,
}));
vi.mock("@/lib/api/tokens", () => ({
  createToken: vi.fn(),
  revokeToken: vi.fn(),
  tokensQueryKey: ["tokens"],
  useTokens: () => ({
    isPending: false,
    isError: false,
    data: [
      {
        id: "1",
        name: "노트북",
        agent: "laptop",
        prefix: "folio_aaaa",
        scopes: ["memory"],
        created_at: "2026-11-18T00:00:00Z",
        last_used_at: null,
      },
      {
        id: "2",
        name: "플러그인",
        agent: null,
        prefix: "folio_bbbb",
        scopes: ["memory", "jobs:report", "later:scope"],
        created_at: "2026-11-18T00:00:00Z",
        last_used_at: "2026-11-18T01:00:00Z",
      },
    ],
  }),
}));

import { TokensView } from "./token-list";

function setup() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <TokensView />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  mocks.replace.mockReset();
  mocks.search = new URLSearchParams();
});

describe("TokensView", () => {
  test("lists the tokens in a table with headers", () => {
    setup();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    const table = screen.getByRole("table");
    for (const name of ["이름", "에이전트 고정", "앞자리", "권한", "만든 때", "마지막 사용"]) {
      expect(within(table).getByRole("columnheader", { name })).toBeInTheDocument();
    }
    expect(within(table).getByText("노트북")).toBeInTheDocument();
    expect(within(table).getByText("사용 전")).toBeInTheDocument();
    expect(within(table).getByText("노트북").closest("tr")).toHaveTextContent("laptop");
    expect(within(table).getByText("플러그인").closest("tr")).toHaveTextContent("안 함");
    expect(screen.getByRole("button", { name: "노트북 폐기" })).toBeInTheDocument();
  });

  test("the 권한 column names each token's scopes in Korean", () => {
    setup();
    const memoryOnly = screen.getByText("노트북").closest("tr")!;
    expect(within(memoryOnly).getByText("기억")).toBeInTheDocument();
    expect(within(memoryOnly).queryByText("작업 보고")).not.toBeInTheDocument();

    const other = screen.getByText("플러그인").closest("tr")!;
    expect(within(other).getByText("기억")).toBeInTheDocument();
    expect(within(other).getByText("작업 보고")).toBeInTheDocument();
    // A scope this screen does not know yet is shown as the server names it.
    expect(within(other).getByText("later:scope")).toBeInTheDocument();
    expect(screen.queryByText("jobs:report")).not.toBeInTheDocument();
  });

  test("?new=1 opens the create dialog on load, and closing it drops only `new` from the address", async () => {
    mocks.search = new URLSearchParams("new=1&tab=a");
    setup();
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("새 토큰")).toBeInTheDocument();

    await userEvent.click(within(dialog).getByRole("button", { name: "취소" }));
    await waitFor(() => expect(mocks.replace).toHaveBeenCalledTimes(1));
    expect(mocks.replace).toHaveBeenCalledWith("/tokens?tab=a");
  });

  test("closing the dialog with no other params goes back to the bare path", async () => {
    mocks.search = new URLSearchParams("new=1");
    setup();
    const dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "취소" }));
    await waitFor(() => expect(mocks.replace).toHaveBeenCalledWith("/tokens"));
  });

  test("without ?new=1 the dialog opens from the button and the address is left alone", async () => {
    setup();
    await userEvent.click(screen.getByRole("button", { name: "새 토큰" }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "취소" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(mocks.replace).not.toHaveBeenCalled();
  });
});
