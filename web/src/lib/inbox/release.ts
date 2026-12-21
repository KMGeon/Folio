import type { InboxAgent, InboxRelease } from "@/lib/api/inbox";

/**
 * Where an agent stands against the versions the owner wants (the inbox's [모두 업데이트]).
 *
 * - `none`: no target yet (nobody pressed the button).
 * - `ok`: it reported the wanted version and its last check passed.
 * - `failed`: its last check failed (an update that did not go through, a broken hook…).
 * - `silent`: the button was pressed over 30 minutes ago and it has not reported since.
 * - `waiting`: anything else: the update is on its way, or the agent waits to be told.
 *
 * Agents with the plugin report the plugin `version`; agents set up from the instructions report
 * the `handoff_version` they followed. Which one counts is decided by what the agent reports.
 */
export type ReleaseState = "none" | "ok" | "waiting" | "failed" | "silent";

/** How long after a press an agent may stay quiet before it shows as not answering. */
export const SILENT_AFTER_MS = 30 * 60 * 1000;

export const RELEASE_LABELS: Record<ReleaseState, string> = {
  none: "기준 없음",
  ok: "최신",
  waiting: "대기",
  failed: "실패",
  silent: "응답 없음",
};

/** What an agent is measured on: the plugin version when it reports one, else the instructions version. */
export function releaseTarget(agent: InboxAgent): "plugin" | "handoff" {
  return agent.version ? "plugin" : "handoff";
}

export function releaseState(agent: InboxAgent, release: InboxRelease | undefined, now: Date): ReleaseState {
  if (!release?.released_at) return "none";
  if (agent.check_ok === false) return "failed";
  const current =
    releaseTarget(agent) === "plugin" ? agent.version === release.plugin_version : agent.handoff_version === release.handoff_version;
  if (current && agent.check_ok) return "ok";
  const pressed = Date.parse(release.released_at);
  const heard = agent.checked_at ? Date.parse(agent.checked_at) : Number.NaN;
  const quiet = Number.isNaN(heard) || heard < pressed;
  if (quiet && now.getTime() - pressed > SILENT_AFTER_MS) return "silent";
  return "waiting";
}
