import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";

import { ApiError } from "@/lib/api/client";


import { ConfirmDialog } from "./confirm-dialog";

function setup(props: Partial<React.ComponentProps<typeof ConfirmDialog>> = {}) {
  const onConfirm = vi.fn().mockResolvedValue(undefined);
  const onOpenChange = vi.fn();
  render(
    <ConfirmDialog
      open
      onOpenChange={onOpenChange}
      title="모두 지우시겠습니까"
      description="되돌릴 수 없습니다"
      onConfirm={onConfirm}
      {...props}
    />,
  );
  return { onConfirm, onOpenChange };
}

describe("ConfirmDialog", () => {
  test("runs the action and closes when there is no phrase", async () => {
    const { onConfirm, onOpenChange } = setup();
    await userEvent.click(screen.getByRole("button", { name: "삭제" }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  test("keeps the action off until the exact phrase is typed", async () => {
    const { onConfirm } = setup({ phrase: "모든 기억 삭제" });
    const button = screen.getByRole("button", { name: "삭제" });
    // Astryx buttons stay focusable when off: aria-disabled, not the disabled attribute.
    expect(button).toHaveAttribute("aria-disabled", "true");

    await userEvent.click(button);
    expect(onConfirm).not.toHaveBeenCalled();

    await userEvent.type(screen.getByLabelText(/그대로 입력하세요/), "모든 기억");
    expect(button).toHaveAttribute("aria-disabled", "true");

    await userEvent.type(screen.getByLabelText(/그대로 입력하세요/), " 삭제");
    expect(button).not.toHaveAttribute("aria-disabled", "true");
    await userEvent.click(button);
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });

  test("locks the buttons while the action runs", async () => {
    let finish!: () => void;
    const onConfirm = vi.fn(() => new Promise<void>((resolve) => (finish = resolve)));
    setup({ onConfirm });
    await userEvent.click(screen.getByRole("button", { name: "삭제" }));
    expect(screen.getByRole("button", { name: "처리 중입니다" })).toHaveAttribute("aria-disabled", "true");
    expect(screen.getByRole("button", { name: "취소" })).toHaveAttribute("aria-disabled", "true");
    await act(async () => finish());
  });

  test("shows the message of a plain error", async () => {
    setup({ onConfirm: vi.fn().mockRejectedValue(new Error("네트워크가 끊겼습니다")) });
    await userEvent.click(screen.getByRole("button", { name: "삭제" }));
    expect(await screen.findByText("네트워크가 끊겼습니다")).toHaveAttribute("role", "alert");
  });

  test("shows the server detail and stays open when the action fails", async () => {
    const { onOpenChange } = setup({
      onConfirm: vi.fn().mockRejectedValue(new ApiError(403, "확인 문구가 맞지 않습니다")),
    });
    await userEvent.click(screen.getByRole("button", { name: "삭제" }));
    expect(await screen.findByText("확인 문구가 맞지 않습니다")).toHaveAttribute("role", "alert");
    expect(onOpenChange).not.toHaveBeenCalledWith(false);
    expect(screen.getByRole("button", { name: "삭제" })).not.toHaveAttribute("aria-disabled", "true");
  });
});
