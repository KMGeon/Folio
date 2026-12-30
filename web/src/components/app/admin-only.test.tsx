import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";

import { ApiError } from "@/lib/api/client";

const query = vi.hoisted(() => ({ current: {} as Record<string, unknown> }));

vi.mock("@/lib/api/me", () => ({
  useMeQuery: () => query.current,
}));


import { AdminOnly } from "./admin-only";

describe("AdminOnly", () => {
  test("shows the children to an admin", () => {
    query.current = { isPending: false, isError: false, data: { handle: "owner", role: "admin" } };

    render(<AdminOnly>설정 내용</AdminOnly>);

    expect(screen.getByText("설정 내용")).toBeInTheDocument();
  });

  test("tells a member the screen is for admins only", () => {
    query.current = { isPending: false, isError: false, data: { handle: "friend", role: "member" } };

    render(<AdminOnly>설정 내용</AdminOnly>);

    expect(screen.getByText("관리자만 볼 수 있습니다")).toBeInTheDocument();
    expect(screen.queryByText("설정 내용")).not.toBeInTheDocument();
  });

  test("shows the server detail and retries when the account fails to load", async () => {
    const refetch = vi.fn();
    query.current = {
      isPending: false,
      isError: true,
      error: new ApiError(403, "등록되지 않은 계정"),
      refetch,
    };

    const { container } = render(<AdminOnly>설정 내용</AdminOnly>);

    // Scoped to the render: Astryx keeps its own empty announcer regions on <body>.
    expect(within(container).getByRole("alert")).toHaveTextContent("등록되지 않은 계정");
    await userEvent.setup().click(screen.getByRole("button", { name: "다시 시도" }));
    expect(refetch).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("설정 내용")).not.toBeInTheDocument();
  });
});
