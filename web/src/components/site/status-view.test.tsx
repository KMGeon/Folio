import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, test, vi } from "vitest";

import { StatusView } from "./status-view";

function show(answers: Record<string, () => Response>) {
  vi.stubGlobal("fetch", vi.fn(async (path: string) => answers[path]()));
  render(
    <QueryClientProvider client={new QueryClient()}>
      <StatusView />
    </QueryClientProvider>,
  );
}
const server = () => Response.json({ status: "ok", version: "1.2.3" });
const refused = (status: number) => () => Response.json({ detail: "x" }, { status });

describe("StatusView", () => {
  afterEach(() => vi.unstubAllGlobals());

  test("all well for a signed-in visitor", async () => {
    show({ "/api/health": server, "/memory/health": () => Response.json({ ok: true }) });
    expect(await screen.findByText("모두 정상입니다")).toBeInTheDocument();
    expect(screen.getByText("정상 · 버전 1.2.3")).toBeInTheDocument();
  });

  test("signed out, it does not claim to know the memory engine", async () => {
    show({ "/api/health": server, "/memory/health": refused(401) });
    expect(await screen.findByText("서버가 정상으로 답합니다")).toBeInTheDocument();
    expect(screen.getByText("로그인하면 볼 수 있습니다")).toBeInTheDocument();
  });

  test("the memory engine is down", async () => {
    show({ "/api/health": server, "/memory/health": refused(502) });
    expect(await screen.findByText("답하지 않는 곳이 있습니다")).toBeInTheDocument();
    expect(screen.getByText("답하지 않습니다")).toBeInTheDocument();
  });

  test("the server is down: the memory engine is unknown, not broken", async () => {
    show({ "/api/health": refused(502), "/memory/health": refused(502) });
    expect(await screen.findByText("서버가 답하지 않아 알 수 없습니다")).toBeInTheDocument();
    expect(screen.getByText("답하지 않는 곳이 있습니다")).toBeInTheDocument();
  });
});
