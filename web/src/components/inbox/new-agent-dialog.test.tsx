import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, test, vi } from "vitest";

vi.mock("@/components/app/notify", () => ({ notify: { success: vi.fn(), error: vi.fn() } }));

import { NewAgentDialog } from "./new-agent-dialog";

/** The server's answer, down to the status and the body it really sends. */
function server(status: number, body: unknown) {
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status }));
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

function setup() {
  const props = { onOpenChange: vi.fn(), onCreated: vi.fn() };
  render(<NewAgentDialog open {...props} />);
  return props;
}

async function make(name: string) {
  await userEvent.type(screen.getByRole("textbox", { name: "에이전트 이름" }), name);
  await userEvent.click(screen.getByRole("button", { name: "만들기" }));
}

afterEach(() => vi.unstubAllGlobals());

describe("NewAgentDialog", () => {
  test("posts the trimmed name, closes and hands the name on", async () => {
    const fetch = server(201, { name: "research-bot", retired: false });
    const props = setup();
    expect(screen.getByRole("button", { name: "만들기" })).toBeDisabled();
    await make(" research-bot ");
    await waitFor(() => expect(props.onCreated).toHaveBeenCalledWith("research-bot"));
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(fetch.mock.calls[0][0]).toBe("/api/inbox/agents");
    expect(fetch.mock.calls[0][1]).toMatchObject({ method: "POST", body: JSON.stringify({ name: "research-bot" }) });
    expect(props.onOpenChange).toHaveBeenCalledWith(false);
  });

  test("sending the form twice makes one agent", async () => {
    const fetch = server(201, { name: "research-bot", retired: false });
    const props = setup();
    await userEvent.type(screen.getByRole("textbox", { name: "에이전트 이름" }), "research-bot");
    const form = screen.getByRole("button", { name: "만들기" }).closest("form")!;
    fireEvent.submit(form);
    fireEvent.submit(form);
    await waitFor(() => expect(props.onCreated).toHaveBeenCalled());
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  test("a name that is taken (409) keeps the window open with the server's words", async () => {
    server(409, { detail: "'laptop' 에이전트가 이미 있습니다" });
    const props = setup();
    await make("laptop");
    expect(await screen.findByRole("alert")).toHaveTextContent("'laptop' 에이전트가 이미 있습니다");
    expect(props.onOpenChange).not.toHaveBeenCalled();
    expect(props.onCreated).not.toHaveBeenCalled();
  });

  test("a name of the wrong shape (422) shows what a name looks like", async () => {
    const text = "에이전트 이름은 영어 소문자·숫자·하이픈으로 40자까지입니다 (예: laptop). 'me'와 'shared'는 쓸 수 없습니다";
    server(422, { detail: [{ type: "value_error", loc: ["body", "name"], msg: `Value error, ${text}` }] });
    setup();
    await make("My Laptop");
    expect((await screen.findByRole("alert")).textContent).toBe(text);
  });
});
