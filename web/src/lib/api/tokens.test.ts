import { afterEach, describe, expect, test, vi } from "vitest";

import { errorMessage } from "@/components/app/states";

import { createToken } from "./tokens";

function server(status: number, body: unknown) {
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status }));
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

const sent = (fetch: ReturnType<typeof vi.fn>) => JSON.parse(fetch.mock.calls[0][1].body);

afterEach(() => vi.unstubAllGlobals());

describe("createToken", () => {
  test("a token that is not pinned goes out with no agent, a pinned one with its name", async () => {
    let fetch = server(201, {});
    await createToken("노트북", null, ["memory"]);
    expect(fetch.mock.calls[0][0]).toBe("/api/tokens");
    expect(sent(fetch)).toEqual({ name: "노트북", agent: null, scopes: ["memory"] });
    fetch = server(201, {});
    await createToken("노트북", "laptop", ["memory"]);
    expect(sent(fetch).agent).toBe("laptop");
  });

  test("a name of the wrong shape is told in the server's words", async () => {
    const text = "에이전트 이름은 영어 소문자·숫자·하이픈으로 40자까지입니다 (예: laptop). 'me'와 'shared'는 쓸 수 없습니다";
    server(422, { detail: [{ type: "value_error", loc: ["body", "agent"], msg: `Value error, ${text}` }] });
    expect(await createToken("노트북", "My Laptop").catch(errorMessage)).toBe(text);
  });
});
