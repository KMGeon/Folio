import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";

import { ApiError } from "@/lib/api/client";

const query = vi.hoisted(() => ({ current: {} as Record<string, unknown> }));

vi.mock("@/lib/api/me", () => ({
  useMeQuery: () => query.current,
}));


import { MeError } from "./me-error";

describe("MeError", () => {
  test("renders nothing while the account loads or once it has loaded", () => {
    query.current = { isError: false, isPending: true };
    const { container, rerender } = render(<MeError />);
    expect(container).toBeEmptyDOMElement();

    query.current = { isError: false, isPending: false, data: { handle: "owner", role: "admin" } };
    rerender(<MeError />);
    expect(container).toBeEmptyDOMElement();
  });

  test("shows the server detail and retries when the account fails to load", async () => {
    const refetch = vi.fn();
    query.current = {
      isError: true,
      isPending: false,
      error: new ApiError(403, "등록되지 않은 계정"),
      refetch,
    };

    const { container } = render(<MeError />);

    // Scoped to the render: Astryx keeps its own empty announcer regions on <body>.
    const alert = within(container).getByRole("alert");
    expect(alert).toHaveTextContent("계정 정보를 불러오지 못했습니다");
    expect(alert).toHaveTextContent("등록되지 않은 계정");
    await userEvent.setup().click(screen.getByRole("button", { name: "다시 시도" }));
    expect(refetch).toHaveBeenCalledTimes(1);
  });

  test("falls back to a general message for an error without a server detail", () => {
    query.current = { isError: true, isPending: false, error: new Error("boom"), refetch: vi.fn() };

    const { container } = render(<MeError />);

    expect(within(container).getByRole("alert")).toHaveTextContent(
      "알 수 없는 문제가 생겼습니다. 잠시 뒤 다시 시도해 주세요",
    );
  });
});
