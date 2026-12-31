import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
const state = vi.hoisted(() => ({ role: "master", password: false, fetch: vi.fn() }));
vi.mock("@/lib/api/me", () => ({ useMe: () => ({ handle: "owner", role: state.role }) }));
vi.mock("@/lib/api/auth", () => ({ PASSWORD_MIN: 12, useLoginMethods: () => ({ data: { password: state.password } }) }));
vi.mock("@/lib/api/client", async (orig) => ({
  ...(await orig<typeof import("@/lib/api/client")>()),
  apiFetch: (...args: unknown[]) => state.fetch(...args),
}));
import { AccountRoles } from "./account-roles";
import { pickOption } from "@/test/pick-option";
function show() {
  return render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><AccountRoles /></QueryClientProvider>);
}
const LIST = [
  { id: "owner", handle: "owner", role: "master", disabled: false, has_password: true },
  { id: "member", handle: "friend", role: "member", disabled: false, has_password: true },
];
beforeEach(() => { state.fetch.mockReset(); state.role = "master"; state.password = false; });
test.each(["admin", "member"])("%s cannot load the role editor", (role) => {
  state.role = role;
  show();
  expect(state.fetch).not.toHaveBeenCalled();
  expect(screen.queryByText("계정 권한")).not.toBeInTheDocument();
});
test("a master alone with nobody to add sees no card; with password sign-in it stays, to add someone", async () => {
  state.fetch.mockResolvedValue(LIST.slice(0, 1));
  const { unmount } = show();
  await waitFor(() => expect(state.fetch).toHaveBeenCalled());
  await act(async () => {});
  expect(screen.queryByText("계정 권한")).not.toBeInTheDocument();
  unmount();
  state.password = true;
  show();
  expect(await screen.findByRole("button", { name: "계정 추가" })).toBeInTheDocument();
});
test("master can edit members, but its own role is not editable", async () => {
  state.fetch.mockResolvedValue(LIST);
  show();
  const select = await screen.findByRole("combobox", { name: "friend 역할" });
  expect(screen.queryByRole("combobox", { name: "owner 역할" })).not.toBeInTheDocument();
  await pickOption(select, "관리자");
  expect(state.fetch).toHaveBeenCalledWith("/api/accounts/member/role", { method: "PATCH", body: JSON.stringify({ role: "admin" }) });
});
test("master can stop a member; with Google sign-in there are no passwords to give out", async () => {
  state.fetch.mockResolvedValue(LIST);
  show();
  await userEvent.click(await screen.findByRole("button", { name: "정지" }));
  expect(state.fetch).toHaveBeenCalledWith("/api/accounts/member/disabled", { method: "PATCH", body: JSON.stringify({ disabled: true }) });
  expect(screen.queryByRole("button", { name: "계정 추가" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "비밀번호 재설정" })).not.toBeInTheDocument();
});
test("with password sign-in the master adds an account and resets a password", async () => {
  state.password = true;
  state.fetch.mockResolvedValue(LIST);
  show();
  const user = userEvent.setup();
  await user.click(await screen.findByRole("button", { name: "계정 추가" }));
  let dialog = within(screen.getByRole("dialog"));
  await user.type(dialog.getByLabelText("아이디"), "bob");
  await user.type(dialog.getByLabelText("비밀번호"), "a long password");
  await user.click(dialog.getByRole("button", { name: "추가" }));
  expect(state.fetch).toHaveBeenCalledWith("/api/accounts", { method: "POST", body: JSON.stringify({ handle: "bob", password: "a long password" }) });

  await user.click(await screen.findByRole("button", { name: "비밀번호 재설정" }));
  dialog = within(screen.getByRole("dialog"));
  await user.type(dialog.getByLabelText("새 비밀번호"), "another password");
  await user.click(dialog.getByRole("button", { name: "재설정" }));
  expect(state.fetch).toHaveBeenCalledWith("/api/accounts/member/password", { method: "PUT", body: JSON.stringify({ password: "another password" }) });
});
