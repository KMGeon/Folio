import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
const state = vi.hoisted(() => ({ role: "master", fetch: vi.fn() }));
vi.mock("@/lib/api/me", () => ({ useMe: () => ({ handle: "owner", role: state.role }) }));
vi.mock("@/lib/api/client", () => ({ apiFetch: (...args: unknown[]) => state.fetch(...args) }));
import { AccountRoles } from "./account-roles";
function show() {
  return render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><AccountRoles /></QueryClientProvider>);
}
beforeEach(() => { state.fetch.mockReset(); state.role = "master"; });
test.each(["admin", "member"])("%s cannot load the role editor", (role) => {
  state.role = role;
  show();
  expect(state.fetch).not.toHaveBeenCalled();
  expect(screen.queryByText("계정 권한")).not.toBeInTheDocument();
});
test("master can edit members, but its own role is not editable", async () => {
  state.fetch.mockResolvedValue([{ id: "owner", handle: "owner", role: "master" }, { id: "member", handle: "friend", role: "member" }]);
  show();
  const select = await screen.findByRole("combobox", { name: "friend 역할" });
  expect(screen.queryByRole("combobox", { name: "owner 역할" })).not.toBeInTheDocument();
  await userEvent.selectOptions(select, "admin");
  expect(state.fetch).toHaveBeenCalledWith("/api/accounts/member/role", { method: "PATCH", body: JSON.stringify({ role: "admin" }) });
});
