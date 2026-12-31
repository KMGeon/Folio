import { describe, expect, test } from "vitest";

import { HANDOFF_STYLES, HANDOFF_VERSION, handoffDoc, ownGuide, pullHookScript, styleAvailable, suggestHandoffStyle } from "./handoff";

// Test addresses only (documentation ranges): the real ones are deployment settings.
const BASE = "https://folio.example.com";
const SIGNAL = "http://100.64.0.1:8788/mcp/inbox/signal";
const TARGETS = { base: BASE, signalUrl: SIGNAL, owner: "홍길동님", desk: "research-bot" };

/** The pull hook: asks only the Tailscale signal, so it carries no token at all. */
describe("pullHookScript", () => {
  const script = pullHookScript(SIGNAL);

  test("asks the configured Tailscale signal address, not the public inbox", () => {
    expect(script).toContain(`SIGNAL="${SIGNAL}"`);
    expect(script).not.toContain(BASE);
    expect(script).not.toContain("/inbox/read");
  });

  test("holds no token of any kind", () => {
    expect(script).not.toMatch(/Authorization|Bearer|FOLIO_TOKEN|X-API-Key/);
  });

  test("goes through the Tailscale proxy when one is set", () => {
    expect(script).toContain('${TAILNET_PROXY:+--proxy "$TAILNET_PROXY"}');
  });

  test("wakes only for a newer letter, remembering the last one", () => {
    expect(script).toContain("folio-signal-last-id");
    expect(script).toContain('[ "$LATEST" -le "$SEEN" ]');
    expect(script).toContain('printf \'%s\' "$LATEST" > "$STATE"');
    expect(script).toContain("wake ");
    expect(script).toContain("silent ");
  });
});

describe("handoffDoc", () => {
  test("there is one style per way of receiving", () => {
    expect(HANDOFF_STYLES.map((s) => s.style)).toEqual(["plugin", "codex", "pull", "webhook"]);
  });

  test("the pull document splits the token-free signal from the token-held connector", () => {
    const doc = handoffDoc("pull", "research-bot", TARGETS);
    expect(doc.startsWith("# folio 우편함 연결 안내 (research-bot · 가져가기 훅)")).toBe(true);
    for (const step of ["## 목표", "## 1단계", "## 2단계", "## 3단계", "## 4단계", "## 5단계", "## 6단계", "## API 참고"]) {
      expect(doc).toContain(step);
    }
    expect(doc).toContain(SIGNAL);
    expect(doc).toContain("**토큰은 넣지 않습니다.**");
    expect(doc).toContain("Tailscale 길");
    expect(doc).toContain("Empty reply from server");
    expect(doc).toContain("TAILNET_SIGNAL_MAP");
    expect(doc).toContain("**에이전트 고정** 칸은 비워 둡니다");
    expect(doc).toContain("머리글에 이름을 더합니다: `X-Agent-Id: research-bot`");
    expect(doc).toContain("비밀번호 관리자");
    expect(doc).toContain("사용자 정의 연결기를 엽니다. 없으면 새로 만듭니다.");
    expect(doc).toContain(`${BASE}/mcp`);
    expect(doc).toContain("`inbox_list()` | `GET /mcp/inbox`");
    expect(doc).toContain("`inbox_mark_read(up_to)` | `POST /mcp/inbox/read`");
    expect(doc).toContain("poll_interval_secs: 5");
    expect(doc).toContain(pullHookScript(SIGNAL));
    expect(doc).toContain("5초쯤 안에");
    // The `me` desk is gone: nothing tells the agent to write to it.
    expect(doc).not.toContain("받는 이는 `me`");
  });

  test("the Codex document installs the Codex plugin and asks a person to trust its hooks", () => {
    const doc = handoffDoc("codex", "codex", TARGETS);
    expect(doc.startsWith("# folio 우편함 연결 안내 (codex · Codex 플러그인)")).toBe(true);
    expect(doc).toContain("codex plugin add folio-memory@folio-memory");
    expect(doc).toMatch(/"\$\{CODEX_HOME:-\$HOME\/\.codex\}"\/plugins\/cache\/.*login --server https:\/\/folio\.example\.com --agent codex\n/);
    // The device keeps its one token; Codex alone may go by another name.
    expect(doc).toContain("`FOLIO_MEMORY_AGENT=codex`");
    expect(doc).not.toContain("FOLIO_MEMORY_API_KEY");
    expect(doc).toContain("`/hooks`");
    expect(doc).toContain("업데이트는 스스로 하지 않습니다");
    expect(doc).toContain("`inbox_reply`");
    // Only Claude Code wakes a resting session and updates itself.
    expect(doc).not.toMatch(/30초|claude plugin/);
  });

  test("the plugin document fits a computer running the folio Claude Code plugin", () => {
    const book = handoffDoc("plugin", "laptop", TARGETS);
    expect(book.startsWith("# folio 우편함 연결 안내 (laptop · Claude Code 플러그인)")).toBe(true);
    expect(book).toContain("이 컴퓨터의 Claude Code");
    expect(book).toContain("claude plugin install folio-memory@folio-memory");
    expect(book).toContain(`login --server ${BASE} --agent laptop\n`);
    expect(book).toContain('"${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/plugins/cache/');
    expect(book).toContain("tail -1)\" set-agent laptop`");
    expect(book).toContain("pbpaste | python3");
    expect(book).toContain("tail -1)\" status`");
    expect(book).toContain("**30초마다**");
    expect(book).toContain("`inbox_read`");
    expect(book).toContain("`you`가 `laptop`");
    expect(book).not.toMatch(/Bearer [a-z0-9_]{8,}/i);
  });

  test("the webhook document explains the signed delivery and the Hermes route", () => {
    const doc = handoffDoc("webhook", "hermes", TARGETS);
    expect(doc).toContain('"type": "folio.inbox.message"');
    expect(doc).toContain("webhook-id");
    expect(doc).toContain("webhook-timestamp");
    expect(doc).toContain("`v1,<base64>`");
    expect(doc).toContain("whsec_");
    expect(doc).toContain("platforms.webhook");
    expect(doc).toContain("`folio-inbox`");
    expect(doc).toContain("`signature: generic`으로 고정합니다");
    expect(doc).toContain("{message.from_agent}에게서 편지가 왔습니다: {message.body}");
    expect(doc).toContain("시험 보내기");
    expect(doc).toContain(`FOLIO_BASE_URL=${BASE}\nFOLIO_INBOX_TOKEN=<토큰>\nFOLIO_AGENT=hermes\n`);
    expect(doc).toContain("POST /mcp/inbox");
  });

  test("no document points at the removed memory search route or its inbox badge", () => {
    for (const { style } of HANDOFF_STYLES) {
      const doc = handoffDoc(style, "home-server", TARGETS);
      expect(doc).not.toContain("/mcp/search");
      expect(doc).not.toContain("has_unread");
    }
  });

  test("the agent name and the address are filled in everywhere", () => {
    for (const { style } of HANDOFF_STYLES) {
      const doc = handoffDoc(style, "home-server", { ...TARGETS, base: "https://example.test" });
      expect(doc).toContain("`home-server`");
      expect(doc).toContain("https://example.test/mcp");
      expect(doc).not.toContain(BASE);
      expect(doc).not.toMatch(/\{agent\}|undefined/);
    }
  });

  test("the API example JSON blocks are valid JSON", () => {
    const doc = handoffDoc("webhook", "hermes", TARGETS);
    const blocks = [...doc.matchAll(/```json\n([\s\S]*?)\n```/g)].map((m) => m[1]);
    expect(blocks.length).toBeGreaterThanOrEqual(4);
    for (const block of blocks) expect(() => JSON.parse(block)).not.toThrow();
  });

  test("every document shares one token and has the agent say its name", () => {
    for (const { style } of HANDOFF_STYLES) {
      const doc = handoffDoc(style, "laptop", TARGETS);
      expect(doc).toContain("하나를 여러 프로그램이 같이 씁니다");
      expect(doc).toContain("**에이전트 고정**이 없는 것이 있으면");
      expect(doc).toContain("`X-Agent-Id: laptop`");
      expect(doc).not.toMatch(/전용 토큰|토큰에 적힌/);
    }
    // The report is an inbox request too: without the name it is refused.
    for (const style of ["pull", "webhook"] as const) {
      expect(handoffDoc(style, "laptop", TARGETS)).toContain("Authorization: Bearer <토큰>\nX-Agent-Id: laptop\n");
    }
  });

  test("the program the server knows decides the style, whatever the name says", () => {
    expect(suggestHandoffStyle({ name: "laptop", tool: "claude-code" })).toBe("plugin");
    expect(suggestHandoffStyle({ name: "laptop", tool: "codex" })).toBe("codex");
    expect(suggestHandoffStyle({ name: "research-bot", tool: "hermes" })).toBe("webhook");
    expect(suggestHandoffStyle({ name: "claude-code", tool: "codex" })).toBe("codex");
    // No document of its own: not the one its name would point to.
    expect(suggestHandoffStyle({ name: "claude-code", tool: "antigravity" })).toBe("pull");
    expect(suggestHandoffStyle({ name: "laptop", tool: "claude-code", webhook: { url: "x" } })).toBe("webhook");
  });

  test("no command counts on the plugin being on the PATH", () => {
    for (const style of ["plugin", "codex"] as const) {
      expect(handoffDoc(style, "laptop", TARGETS)).not.toMatch(/(^|[`|] ?)folio-memory (login|set-agent|status)/m);
    }
  });

  test("a program with steps of its own is sent there, unless letters are pushed to it", () => {
    expect(ownGuide({ name: "laptop", tool: "antigravity" })?.href).toBe("/start?tool=antigravity");
    expect(ownGuide({ name: "laptop", tool: "kimi" })?.href).toContain("/integrations/kimi/README.md");
    expect(ownGuide({ name: "laptop", tool: "antigravity", webhook: { url: "x" } })).toBeNull();
    expect(ownGuide({ name: "laptop", tool: "codex" })).toBeNull();
  });

  test("the command line and the MCP bridge do not tell the program: the name does", () => {
    expect(suggestHandoffStyle({ name: "codex", tool: "cli" })).toBe("codex");
    expect(suggestHandoffStyle({ name: "claude-code", tool: "mcp" })).toBe("plugin");
    expect(suggestHandoffStyle({ name: "laptop", tool: null })).toBe("pull");
  });

  test("an agent of no known program starts from the style its webhook or its name points to", () => {
    expect(suggestHandoffStyle({ name: "claude-code" })).toBe("plugin");
    expect(suggestHandoffStyle({ name: "codex" })).toBe("codex");
    expect(suggestHandoffStyle({ name: "claude-codex" })).toBe("codex");
    expect(suggestHandoffStyle({ name: "hermes" })).toBe("webhook");
    expect(suggestHandoffStyle({ name: "home-server", webhook: { url: "x" } })).toBe("webhook");
    // An agent we know nothing about starts from pull.
    expect(suggestHandoffStyle({ name: "laptop" })).toBe("pull");
  });

  test("no handoff document holds a real address (the repository is public)", () => {
    for (const style of HANDOFF_STYLES) {
      const ips = handoffDoc(style.style, "hermes", TARGETS).match(/\b(\d{1,3}\.){3}\d{1,3}\b/g) ?? [];
      // Only the documentation ranges (the Tailscale block itself, 100.64.0.0/10).
      expect(ips.filter((ip) => !ip.startsWith("100.64.0.") && !ip.startsWith("192.0.2."))).toEqual([]);
    }
  });

  test("without a signal address the pull style is not available, and asking for it is an error", () => {
    const none = { ...TARGETS, signalUrl: null };
    expect(HANDOFF_STYLES.filter((s) => styleAvailable(s.style, none)).map((s) => s.style)).toEqual(["plugin", "codex", "webhook"]);
    expect(styleAvailable("pull", TARGETS)).toBe(true);
    expect(() => handoffDoc("pull", "research-bot", none)).toThrow("signal address");
  });

  test("the owner and the agent that speaks for them come from the server, not from here", () => {
    for (const { style } of HANDOFF_STYLES) {
      const doc = handoffDoc(style, "home-server", TARGETS);
      expect(doc).toContain("홍길동님");
      expect(doc).toContain("`research-bot`에게 보냅니다");
      expect(doc).not.toMatch(/\{\{|oracle/);
      const alone = handoffDoc(style, "home-server", { ...TARGETS, desk: null });
      expect(alone).toContain("편지로 보내지 않고 홍길동님께 직접 여쭙니다");
      expect(alone).not.toContain("`research-bot`에게");
    }
  });

  test("every document carries its version and how to report it", () => {
    // 2: one shared token, and the agent says its name.
    expect(HANDOFF_VERSION).toBe(2);
    for (const { style } of HANDOFF_STYLES) {
      const doc = handoffDoc(style, "home-server", TARGETS);
      expect(doc).toContain(`안내문 v${HANDOFF_VERSION}`);
      expect(doc).toContain("/mcp/inbox/me");
    }
    // Agents set up by hand report the instructions version themselves, as the last step.
    for (const style of ["pull", "webhook"] as const) {
      const doc = handoffDoc(style, "home-server", TARGETS);
      expect(doc).toContain("## 7단계. 버전 보고");
      expect(doc).toContain(`"handoff_version": ${HANDOFF_VERSION}`);
      expect(doc.indexOf("## 7단계. 버전 보고")).toBeLessThan(doc.indexOf("## API 참고"));
    }
    // The plugin reports its own version and updates itself with fixed commands only.
    const plugin = handoffDoc("plugin", "laptop", TARGETS);
    expect(plugin).toContain("GET /mcp/inbox/release");
    expect(plugin).toContain("claude plugin update folio-memory@folio-memory");
    expect(plugin).toContain("다음 세션부터");
  });

  test("an empty name still makes a readable document", () => {
    expect(handoffDoc("webhook", "  ", TARGETS)).toContain("`에이전트`");
  });
});
