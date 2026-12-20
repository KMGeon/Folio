import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";

import { Pager } from "./pager";

describe("Pager", () => {
  test("shows the range and moves first, previous, next and last (pages count from 1)", async () => {
    const onPage = vi.fn();
    render(<Pager page={3} pageSize={20} total={100} onPage={onPage} />);
    expect(screen.getByText("100개 중 41–60")).toBeInTheDocument();
    expect(screen.getByText("3 / 5")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "처음 쪽" }));
    expect(onPage).toHaveBeenLastCalledWith(1);
    await userEvent.click(screen.getByRole("button", { name: "이전 쪽" }));
    expect(onPage).toHaveBeenLastCalledWith(2);
    await userEvent.click(screen.getByRole("button", { name: "다음 쪽" }));
    expect(onPage).toHaveBeenLastCalledWith(4);
    await userEvent.click(screen.getByRole("button", { name: "끝 쪽" }));
    expect(onPage).toHaveBeenLastCalledWith(5);
  });

  test("disables the ends and renders nothing for an empty list", () => {
    const { rerender, container } = render(<Pager page={1} pageSize={20} total={5} onPage={vi.fn()} />);
    // Astryx buttons stay focusable when off: aria-disabled, not the disabled attribute.
    expect(screen.getByRole("button", { name: "이전 쪽" })).toHaveAttribute("aria-disabled", "true");
    expect(screen.getByRole("button", { name: "다음 쪽" })).toHaveAttribute("aria-disabled", "true");
    rerender(<Pager page={1} pageSize={20} total={0} onPage={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
  });

  test("has a jump box only when asked, and clamps the typed page", async () => {
    const onPage = vi.fn();
    const { rerender } = render(<Pager page={1} pageSize={20} total={100} onPage={onPage} />);
    expect(screen.queryByRole("textbox", { name: "쪽 번호" })).not.toBeInTheDocument();

    rerender(<Pager jump page={1} pageSize={20} total={100} onPage={onPage} />);
    const box = screen.getByRole("textbox", { name: "쪽 번호" });
    await userEvent.clear(box);
    await userEvent.type(box, "99{Enter}");
    expect(onPage).toHaveBeenLastCalledWith(5);
  });

  test("has a page size choice only when onPageSize is given", () => {
    const { rerender } = render(<Pager page={1} pageSize={20} total={100} onPage={vi.fn()} />);
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    rerender(<Pager page={1} pageSize={20} total={100} onPage={vi.fn()} onPageSize={vi.fn()} />);
    expect(screen.getByRole("combobox", { name: "한 쪽에 보일 개수" })).toHaveTextContent("20개씩");
  });
});
