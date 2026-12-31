import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";

import type { InboxRelease } from "@/lib/api/inbox";
import { HANDOFF_VERSION } from "@/lib/inbox/handoff";
import { SILENT_AFTER_MS } from "@/lib/inbox/release";

import { ReleasePanel } from "./release-panel";
import { agent } from "./test-fixtures";

const PRESSED = "2026-12-21T08:00:00Z";
const RELEASE: InboxRelease = {
  plugin_version: "0.4.0",
  handoff_version: HANDOFF_VERSION,
  released_at: PRESSED,
  released_by: "owner",
  latest_plugin_version: "0.4.0",
};
const LATER = new Date(Date.parse(PRESSED) + SILENT_AFTER_MS + 60_000);

const AGENTS = [
  agent({ name: "me" }),
  agent({ name: "laptop", version: "0.4.0", check_ok: true, checked_at: "2026-12-21T08:05:00Z", last_seen_at: "2026-12-21T08:05:00Z", check_detail: "기억·우편함 연결 정상" }),
  agent({ name: "home-server", version: "0.3.2", check_ok: true, checked_at: "2026-12-21T08:06:00Z", last_seen_at: "2026-12-21T08:06:00Z" }),
  agent({ name: "research-bot", handoff_version: HANDOFF_VERSION, check_ok: false, checked_at: "2026-12-21T08:07:00Z", last_seen_at: "2026-12-21T08:07:00Z", check_detail: "신호 403" }),
  agent({ name: "codex", last_seen_at: "2026-12-20T00:00:00Z" }),
  // No token of its own: it shares one and says its name.
  agent({ name: "claude-code", token_count: 0, last_seen_at: "2026-12-21T08:04:00Z", version: "0.4.0", check_ok: true, checked_at: "2026-12-21T08:04:00Z" }),
  agent({ name: "gone", token_count: 0 }),
  // A token is pinned to it, and nothing has used that token yet.
  agent({ name: "pinned", token_count: 1 }),
  agent({ name: "left", token_count: 0, registered: false }),
  agent({ name: "hermes", retired: true, last_seen_at: "2026-12-20T00:00:00Z" }),
];

function row(name: string) {
  return within(screen.getByTestId(`release-row-${name}`));
}

describe("ReleasePanel", () => {
  test("모두 업데이트 버튼이 onRelease 를 부른다", async () => {
    const onRelease = vi.fn();
    render(<ReleasePanel agents={AGENTS} release={RELEASE} now={LATER} busy={false} onRelease={onRelease} />);
    const button = screen.getByRole("button", { name: `모두 업데이트 (플러그인 0.4.0 · 안내문 v${HANDOFF_VERSION})` });
    await userEvent.click(button);
    expect(onRelease).toHaveBeenCalledTimes(1);
  });

  test("줄마다 최신·대기·실패 글자", () => {
    render(<ReleasePanel agents={AGENTS} release={RELEASE} now={LATER} busy={false} onRelease={vi.fn()} />);
    expect(row("laptop").getByText("최신")).toBeInTheDocument();
    expect(row("laptop").getByText("0.4.0")).toBeInTheDocument();
    expect(row("research-bot").getByText(`v${HANDOFF_VERSION}`)).toBeInTheDocument();
    expect(row("home-server").getByText("대기")).toBeInTheDocument();
    expect(row("research-bot").getByText("실패")).toBeInTheDocument();
    expect(row("research-bot").getByText("신호 403")).toBeInTheDocument();
    expect(row("codex").getByText("응답 없음")).toBeInTheDocument();
    expect(row("codex").getByText("보고 없음")).toBeInTheDocument();
    expect(row("claude-code").getByText("최신")).toBeInTheDocument();
    // The owner, a name nothing connected under, one left only in letters and an agent switched off have no row: none of them is "응답 없음".
    expect(screen.getAllByText("응답 없음")).toHaveLength(1);
    for (const name of ["hermes", "pinned", "left"]) expect(screen.queryByTestId(`release-row-${name}`)).toBeNull();
    expect(screen.queryByTestId("release-row-me")).toBeNull();
    expect(screen.queryByTestId("release-row-gone")).toBeNull();
    expect(screen.getByText(/새 판을 직접 붙여 주세요/)).toBeInTheDocument();
  });

  test("before the first press every row shows 기준 없음, and the button is off while busy", () => {
    const none: InboxRelease = { ...RELEASE, plugin_version: null, handoff_version: null, released_at: null, released_by: null };
    render(<ReleasePanel agents={AGENTS} release={none} now={LATER} busy onRelease={vi.fn()} />);
    expect(row("laptop").getByText("기준 없음")).toBeInTheDocument();
    expect(screen.getByText(/아직 원하는 판을 정하지 않았습니다/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /모두 업데이트/ })).toBeDisabled();
  });
});
