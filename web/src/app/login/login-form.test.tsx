import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import { LoginForm } from "./login-form";

const assign = vi.fn();
afterEach(() => {
  vi.unstubAllGlobals();
  assign.mockReset();
});

function visit(search: string) {
  vi.stubGlobal("location", { origin: "https://folio.test", search, assign });
}

test.each([
  ["?next=%2Ftokens%3Fa%3D1", "/tokens?a=1"],
  ["?next=https%3A%2F%2Fevil.test", "/home"],
  ["?next=%2Fapi%2Fauth%2Flogout", "/home"],
  ["", "/home"],
])("goes to the server's Google start with a safe return path: %s", async (search, next) => {
  visit(search);
  render(<LoginForm />);
  await userEvent.click(screen.getByRole("button", { name: "Google로 로그인" }));
  expect(assign).toHaveBeenCalledWith(`/api/auth/google/start?next=${encodeURIComponent(next)}`);
  expect(screen.getByRole("button", { name: "Google로 이동하는 중입니다" })).toHaveAttribute("aria-disabled", "true");
});

test("an explicit next path wins over the address", async () => {
  visit("?next=%2Ftokens");
  render(<LoginForm nextPath="/memories?q=x" />);
  await userEvent.click(screen.getByRole("button", { name: "Google로 로그인" }));
  expect(assign).toHaveBeenCalledWith(`/api/auth/google/start?next=${encodeURIComponent("/memories?q=x")}`);
});

test("shows a failed sign-in without provider text", () => {
  visit("?error=private_provider_detail");
  render(<LoginForm />);
  expect(screen.getByRole("alert")).toHaveTextContent("Google 로그인에 실패했습니다. 다시 시도해 주세요");
  expect(screen.queryByText(/private_provider_detail/)).not.toBeInTheDocument();
});
