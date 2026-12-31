import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, test } from "vitest";

import { Button } from "@/components/ui/button";

import { Modal } from "./modal";

function Screen({ keepsOpener = true }: { keepsOpener?: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button>다른 단추</button>
      {keepsOpener || !open ? <button onClick={() => setOpen(true)}>열기</button> : null}
      <Modal open={open} onOpenChange={setOpen} title="창" footer={<Button onClick={() => setOpen(false)}>확인</Button>}>
        <input aria-label="칸" />
      </Modal>
    </>
  );
}

describe("Modal", () => {
  test.each([
    ["its button", () => userEvent.click(screen.getByRole("button", { name: "확인" }))],
    ["Escape", () => userEvent.keyboard("{Escape}")],
  ])("closing with %s gives the keyboard back to what opened it", async (_, close) => {
    render(<Screen />);
    await userEvent.tab();
    await userEvent.tab();
    await userEvent.keyboard("{Enter}");
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toContainElement(document.activeElement as HTMLElement);
    await close();
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    await waitFor(() => expect(screen.getByRole("button", { name: "열기" })).toHaveFocus());
  });

  test("closes quietly when what opened it is gone", async () => {
    render(<Screen keepsOpener={false} />);
    await userEvent.click(screen.getByRole("button", { name: "열기" }));
    await userEvent.click(await screen.findByRole("button", { name: "확인" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(document.body).toHaveFocus();
  });
});
