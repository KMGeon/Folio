import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test, vi } from "vitest";

const api = vi.hoisted(() => ({ saveAgentRole: vi.fn() }));
const spies = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn() }));

vi.mock("@/lib/api/inbox", async (importActual) => ({ ...(await importActual<object>()), ...api }));
vi.mock("@/components/app/notify", () => ({ notify: spies }));

import { ApiError } from "@/lib/api/client";

import { RoleForm } from "./role-form";
import { agent } from "./test-fixtures";

beforeEach(() => {
  api.saveAgentRole.mockReset();
  spies.success.mockReset();
});

describe("RoleForm", () => {
  test("shows the line, or a hint when nobody wrote one", () => {
    const { rerender } = render(<RoleForm agent={agent({ name: "hermes", role: "맥미니 상주" })} onChanged={vi.fn()} />);
    expect(screen.getByText("맥미니 상주")).toBeInTheDocument();
    rerender(<RoleForm agent={agent({ name: "muse" })} onChanged={vi.fn()} />);
    expect(screen.getByText(/아직 적지 않았습니다/)).toBeInTheDocument();
  });

  test("saves the trimmed line and tells the screen", async () => {
    api.saveAgentRole.mockResolvedValue({ agent: "hermes", role: "브라우저 일" });
    const onChanged = vi.fn();
    render(<RoleForm agent={agent({ name: "hermes" })} onChanged={onChanged} />);
    await userEvent.click(screen.getByRole("button", { name: "하는 일 고치기" }));
    await userEvent.type(screen.getByRole("textbox", { name: "하는 일" }), "  브라우저 일 ");
    await userEvent.click(screen.getByRole("button", { name: "저장" }));
    await waitFor(() => expect(api.saveAgentRole).toHaveBeenCalledWith("hermes", "브라우저 일"));
    expect(onChanged).toHaveBeenCalled();
    expect(spies.success).toHaveBeenCalled();
    expect(screen.queryByRole("textbox", { name: "하는 일" })).not.toBeInTheDocument();
  });

  test("a line over 300 characters cannot be saved", async () => {
    render(<RoleForm agent={agent({ name: "hermes" })} onChanged={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "하는 일 고치기" }));
    await userEvent.click(screen.getByRole("textbox", { name: "하는 일" }));
    await userEvent.paste("가".repeat(301));
    expect(screen.getByRole("button", { name: "저장" })).toHaveAttribute("aria-disabled", "true");
    expect(screen.getAllByText("300자까지 적을 수 있습니다").length).toBeGreaterThan(0);
    await userEvent.click(screen.getByRole("button", { name: "저장" }));
    expect(api.saveAgentRole).not.toHaveBeenCalled();
  });

  test("a refusal stays on the form with the reason", async () => {
    api.saveAgentRole.mockRejectedValue(new ApiError(404, "'ghost' 에이전트가 없습니다"));
    render(<RoleForm agent={agent({ name: "ghost" })} onChanged={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "하는 일 고치기" }));
    await userEvent.type(screen.getByRole("textbox", { name: "하는 일" }), "a");
    await userEvent.click(screen.getByRole("button", { name: "저장" }));
    expect(await screen.findByText("'ghost' 에이전트가 없습니다")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "하는 일" })).toBeInTheDocument();
  });
});
