import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import { LoginForm } from "./login-form";

const assign = vi.fn();
afterEach(() => {
  vi.unstubAllGlobals();
  assign.mockReset();
});

const GOOGLE = { google: true, password: false, setup_required: false };
const PASSWORD = { google: false, password: true, setup_required: false };
const FRESH = { google: false, password: true, setup_required: true };

/** Opens the form at an address of a server with these sign-in methods; `answers` are for the posts after that. */
function open(search: string, methods: object, props = {}, answers: Response[] = []) {
  vi.stubGlobal("location", { origin: "https://folio.test", search, assign });
  const fetch = vi.fn<(path: string, init?: RequestInit) => Promise<Response>>(async (path) =>
    path === "/api/auth/methods" ? Response.json(methods) : answers.shift()!,
  );
  vi.stubGlobal("fetch", fetch);
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <LoginForm {...props} />
    </QueryClientProvider>,
  );
  return fetch;
}
const sent = (fetch: ReturnType<typeof open>) => {
  const [path, init] = fetch.mock.calls.at(-1)!;
  return [path, JSON.parse(String(init?.body))];
};

test.each([
  ["?next=%2Ftokens%3Fa%3D1", "/tokens?a=1"],
  ["?next=https%3A%2F%2Fevil.test", "/home"],
  ["?next=%2Fapi%2Fauth%2Flogout", "/home"],
  ["", "/home"],
])("goes to the server's Google start with a safe return path: %s", async (search, next) => {
  open(search, GOOGLE);
  await userEvent.click(await screen.findByRole("button", { name: "Google로 로그인" }));
  expect(assign).toHaveBeenCalledWith(`/api/auth/google/start?next=${encodeURIComponent(next)}`);
  expect(screen.getByRole("button", { name: "Google로 이동하는 중입니다" })).toHaveAttribute("aria-disabled", "true");
});

test("an explicit next path wins over the address", async () => {
  open("?next=%2Ftokens", GOOGLE, { nextPath: "/memories?q=x" });
  await userEvent.click(await screen.findByRole("button", { name: "Google로 로그인" }));
  expect(assign).toHaveBeenCalledWith(`/api/auth/google/start?next=${encodeURIComponent("/memories?q=x")}`);
});

test.each([
  ["private_provider_detail", "Google 로그인에 실패했습니다. 다시 시도해 주세요"],
  ["constructor", "Google 로그인에 실패했습니다. 다시 시도해 주세요"],
  ["not_allowed", "이 Google 계정은 등록되어 있지 않습니다. 관리자에게 문의하세요"],
])("says why sign-in failed without provider text: %s", async (error, text) => {
  open(`?error=${error}`, GOOGLE);
  expect(await screen.findByRole("alert")).toHaveTextContent(text);
  expect(screen.queryByText(/private_provider_detail/)).not.toBeInTheDocument();
});

test("without Google keys: a name and a password, the server's words on failure, then the page asked for", async () => {
  const fetch = open("?next=%2Ftokens", PASSWORD, {}, [
    Response.json({ detail: "아이디나 비밀번호가 맞지 않습니다" }, { status: 401 }),
    new Response(null, { status: 204 }),
  ]);
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText("아이디"), "alice");
  await user.type(screen.getByLabelText("비밀번호"), "correct horse battery");
  expect(screen.queryByRole("button", { name: /Google/ })).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "로그인" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("아이디나 비밀번호가 맞지 않습니다");
  expect(assign).not.toHaveBeenCalled();
  await user.click(screen.getByRole("button", { name: "로그인" }));
  expect(sent(fetch)).toEqual(["/api/auth/password/login", { handle: "alice", password: "correct horse battery" }]);
  expect(assign).toHaveBeenCalledWith("/tokens");
});

test("a fresh server asks for the setup code and makes the master", async () => {
  const fetch = open("", FRESH, {}, [new Response(null, { status: 204 })]);
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText("설치 코드"), "setup-code-0123456789");
  await user.type(screen.getByLabelText("아이디"), "alice");
  await user.type(screen.getByLabelText("새 비밀번호"), "short");
  const make = screen.getByRole("button", { name: "관리자 만들기" });
  expect(make).toHaveAttribute("aria-disabled", "true");
  await user.type(screen.getByLabelText("새 비밀번호"), " but now long");
  await user.click(make);
  expect(sent(fetch)).toEqual([
    "/api/auth/setup",
    { code: "setup-code-0123456789", handle: "alice", password: "short but now long" },
  ]);
  expect(assign).toHaveBeenCalledWith("/home");
});

test("when a master was made meanwhile, setup turns into the ordinary sign-in", async () => {
  const fetch = open("", FRESH, {}, [Response.json({ detail: "이미 관리자가 있습니다. 로그인해 주세요" }, { status: 409 })]);
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText("설치 코드"), "setup-code-0123456789");
  await user.type(screen.getByLabelText("아이디"), "alice");
  await user.type(screen.getByLabelText("새 비밀번호"), "a long password");
  const before = fetch.getMockImplementation()!;
  fetch.mockImplementation(async (path, init) => (path === "/api/auth/methods" ? Response.json(PASSWORD) : before(path, init)));
  await user.click(screen.getByRole("button", { name: "관리자 만들기" }));
  expect(await screen.findByRole("button", { name: "로그인" })).toBeInTheDocument();
});

test("an older server without the methods route still gets the Google button", async () => {
  const fetch = open("", GOOGLE);
  fetch.mockImplementation(async () => Response.json({ detail: "Not Found" }, { status: 404 }));
  expect(await screen.findByRole("button", { name: "Google로 로그인" })).toBeInTheDocument();
});
