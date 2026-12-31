import { test as base, expect, type Page, type Route } from "@playwright/test";

import type { AiSettings } from "@/lib/api/ai";
import type { LoginMethods } from "@/lib/api/auth";
import type { DreamBriefsDay, DreamCardsDay, DreamOverview, DreamPageEdit, DreamPagesDay, HeldNotes } from "@/lib/api/dream";
import type { InboxAgent, InboxAgents, InboxMessage, InboxRelease } from "@/lib/api/inbox";
import type { Me } from "@/lib/api/me";
import type { AgentsUsage, AgentUsage, Answer, AskSource, Briefs, Card, Episode, MemoryStats, PageDetail, PageSummary, Standup, Trend, TrendSpan, Usage, WorkEntry, WorklogDay, WorklogWeek } from "@/lib/api/memory";
import type { ApiTokenInfo, JobRun, JobsOverview } from "@/lib/api/types";

/**
 * A server that lives in the browser: it answers what the screens ask and remembers what they
 * change, one copy per test. The shapes are the app's own types, so an answer that no longer
 * matches the API fails the type check.
 */

/** The clock of every test: Friday 2026-12-25, 14:00 in Korea. */
export const NOW = Date.parse("2026-12-25T05:00:00Z");
const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const ago = (ms: number) => new Date(NOW - ms).toISOString();

const ME: Me = {
  account_id: "u1",
  email: "owner@example.com",
  handle: "owner",
  role: "master",
  picture_url: null,
  site: { owner_name: "주인님", human_desk: null, timezone: "Asia/Seoul" },
};

/** One of everything the markdown viewer draws. */
const AGENT_BRIEF = [
  "이 기기의 경로와 설정입니다.", "", "## 이 기기", "", "1. `pnpm`으로 설치한다", "2. **시험**을 먼저 돌린다", "", "### 포트", "",
  "| 무엇 | 포트 |", "|---|---|", "| server | 8000 |", "", "> 막히면 묻는다", "", "```", "make check-web", "```", "", "[안내서](https://docs.example.com/guide)",
].join("\n");
const LONG = "아주 긴 문장도 한 줄에서 잘려야 합니다. ".repeat(12).trim();

const EPISODES: Episode[] = Array.from({ length: 24 }, (_, i) => ({
  id: 900 - i,
  profile: i % 3 ? "personal" : "work",
  kind: i % 4 === 1 ? "event" : "note",
  body: i === 2 ? LONG : `기억 ${900 - i}: 배포는 태그를 달면 나간다`,
  repo: i % 2 ? "folio" : null,
  agent: i % 5 ? "claude-code" : "antigravity",
  source: "session",
  created_at: ago(i * 47 * MINUTE),
}));

const PAGE_TYPES = ["work", "playbook", "entity", "reference"];
const PAGES: PageSummary[] = Array.from({ length: 60 }, (_, i) => ({
  id: i + 1,
  profile: "personal",
  type: PAGE_TYPES[i % 4],
  slug: `page-${i + 1}`,
  repo: i % 2 ? "folio" : null,
  title: i === 1 ? `아주 긴 제목 ${LONG}` : `주제 페이지 ${i + 1}`,
  summary: "무엇을 정했고 왜 그렇게 했는지 적은 요약",
  status: "active",
  version: (i % 9) + 1,
  pinned: i === 0,
  updated_at: ago(i * 3 * HOUR),
}));

const TODAY = "2026-12-25";
const DREAM: DreamOverview = {
  day: TODAY, timezone: "Asia/Seoul", pages: { changed: 14, created: 5, edits: 31 }, cards: 0, briefs: { edits: 2, added: 2, changed: 1, removed: 1 }, held: { waiting: 3, closed: 1 },
};
const dreamPages = (day: string, back: number, n: number): DreamPagesDay => ({
  day, changed: n, created: 1, edits: n * 2,
  pages: PAGES.slice(0, n).map((p, i) => ({
    id: p.id, profile: p.profile, type: p.type, slug: p.slug, title: p.title, pinned: p.pinned, created: i === 2, edits: i === 3 ? 20 : i + 1,
    change: i === 1 ? LONG : "추가: 배포 전에 덤프를 만든다", at: ago(back + i * 5 * MINUTE),
  })),
});
const DREAM_EDITS: DreamPageEdit[] = [
  { version: 7, at: ago(10 * MINUTE), change: "겹친 줄을 뺐다", by: "review", lines: [{ before: "- 배포는 태그로 한다", after: null }], notes: [] },
  {
    version: 6, at: ago(20 * MINUTE), change: LONG, by: "dream",
    lines: [
      { before: "- 정기 배포는 화요일 오전에 한다", after: "- 정기 배포는 목요일 오전에 한다" },
      { before: null, after: `- 아주긴낱말${"가".repeat(80)} ${LONG}` },
      ...Array.from({ length: 9 }, (_, i) => ({ before: null, after: `- 새로 더한 줄 ${i + 1}` })),
    ],
    notes: [{ id: 899, body: LONG, profile: "personal", agent: "laptop", at: ago(HOUR) }, { id: 898, body: "정기 배포를 목요일로 옮겼다", profile: "personal", agent: null, at: ago(HOUR) }],
  },
  ...Array.from({ length: 6 }, (_, i): DreamPageEdit => ({ version: 5 - i, at: ago((30 + i) * MINUTE), change: `추가: 앞선 고침 ${i + 1}`, by: "dream", lines: [{ before: null, after: "- 한 줄" }], notes: [] })),
];
const pageRef = (slug: string, title: string | null = null) => ({ type: "work", slug, title, profile: "personal" });
const DREAM_CARDS: DreamCardsDay[] = [
  {
    day: "2026-12-24",
    cards: [
      { id: "m1", kind: "page_merge", at: ago(20 * HOUR), reason: "같은 주제를 두 페이지가 나눠 갖고 있었다", source: pageRef("shop-release"), targets: [pageRef("release")] },
      { id: "m2", kind: "page_split", at: ago(21 * HOUR), reason: LONG, source: pageRef("web"), targets: [pageRef("web-inbox", "우편함"), pageRef(`web-brief-${"long-".repeat(10)}name`, "브리프")] },
      { id: "m3", kind: "promote_shared", at: ago(22 * HOUR), reason: "두 칸에서 함께 쓴다", source: pageRef("git-rules"), targets: [{ ...pageRef("git-rules"), profile: null }] },
    ],
  },
];
const DREAM_BRIEFS: DreamBriefsDay[] = [
  {
    day: TODAY,
    briefs: [
      { id: 1, scope: "shared", version: 4, at: ago(HOUR), reason: "새 노트에서 고침", lines: [{ before: "- 답은 길게 쓴다", after: "- 답은 짧게 쓴다" }, { before: null, after: `- ${LONG}` }] },
      { id: 2, scope: "claude-code", version: 2, at: ago(2 * HOUR), reason: "경로가 바뀌었다", lines: [{ before: "- 옛 경로", after: null }, { before: null, after: "- 새 경로" }] },
    ],
  },
];
const HELD: HeldNotes = {
  limit: 3,
  next_before_id: null,
  notes: [
    { id: 897, body: "배포 창을 금요일로 옮기는 것도 괜찮겠다고 했다", profile: "personal", agent: "laptop", at: ago(HOUR), reason: "unsure", tries: 1, held_at: ago(HOUR), reread: "after", reread_at: new Date(NOW + 23 * HOUR).toISOString(), page: null },
    { id: 896, body: LONG, profile: "personal", agent: null, at: ago(HOUR), reason: "page_full", tries: 2, held_at: ago(HOUR), reread: "next_dream", reread_at: null, page: pageRef("page-2", `아주 긴 제목 ${LONG}`) },
    { id: 895, body: "신호 주소는 나중에 정한다", profile: "work", agent: null, at: ago(90 * HOUR), reason: "unsure", tries: 3, held_at: ago(HOUR), reread: "never", reread_at: null, page: null },
  ],
};

/** `HH:mm` of a day that runs until four in the morning. */
const kst = (day: string, time: string) => `${time < "04:00" ? addDays(day, 1) : day}T${time}:00+09:00`;
const addDays = (day: string, n: number) => new Date(Date.parse(`${day}T00:00:00Z`) + n * 24 * HOUR).toISOString().slice(0, 10);

type Work = Omit<Partial<WorkEntry>, "blocks" | "steps"> & { title: string; blocks: [string, string][]; steps?: [string, string][]; todos?: string[]; decisions?: string[] };
/** Today and yesterday in full. The 23rd is not made yet, nobody talked on the 22nd, and the 21st held no work; the days before are all alike. */
const WORK: Record<string, Work[]> = {
  "2026-12-25": [
    { title: "주문 화면의 느린 조회를 고쳤다", repo: "shop", detail: "색인을 하나 더해 3초 걸리던 목록이 바로 열린다.", blocks: [["10:02", "11:20"]], outputs: ["PR #41 병합"], decisions: ["목록은 한 번에 50개만 읽는다"] },
    {
      title: LONG, repo: "folio", detail: LONG, blocks: [["10:40", "11:05"], ["11:50", "12:30"]], outputs: ["PR #12, #13, #14 병합", "서버 0.2.0 냄", "안내 문서 세 장"],
      sources: [{ tool: "claude-code", agent: "laptop" }, { tool: "codex", agent: "home-server" }],
      steps: [["11:05", "PR #12 병합. 바뀐 줄만 고친다"], ["12:10", LONG], ["12:30", "서버 0.2.0을 냈다"]],
      notes: [{ id: 899, body: "페이지는 바뀐 줄만 고친다" }, { id: 898, body: LONG }],
    },
    { title: "백업이 멈춘 까닭을 찾았다", repo: "infra", detail: "디스크가 차서 멈췄다. 오래된 백업을 지우는 일은 남았다.", blocks: [["12:20", "13:05"]], outputs: ["PR #7 병합 전"], is_done: false, todos: ["PR #7을 병합하고 백업이 도는지 보기", "디스크 알림 걸기"] },
    { title: "다음 달 계획을 이야기했다", detail: "아직 정한 것은 없다.", repo: null, blocks: [["13:10", "13:35"]], is_done: false, todos: ["다음 달 계획 정하기"] },
    { title: "첫 화면의 오타를 고쳤다", repo: "blog", detail: "", blocks: [["13:36", "13:36"]] },
  ],
  "2026-12-24": [
    { title: "배포 안내서를 다시 썼다", repo: "docs", detail: "처음 설치하는 사람이 따라 할 수 있게 차례를 바꿨다.", blocks: [["19:05", "20:34"]], outputs: ["안내서 한 장"], decisions: ["안내서는 설치부터 시작한다"] },
    { title: "결제 시험을 더하고 새 버전을 냈다", repo: "shop", detail: "환불 시험 여섯 개를 더했다.", blocks: [["21:40", "23:15"]], outputs: ["1.4.0 냄"], steps: [["23:15", "1.4.0을 냈다"]] },
    { title: "토큰 화면을 정리했다", repo: "folio", detail: "이름을 바꾸는 단추를 한곳에 모았다.", blocks: [["00:05", "02:07"]], outputs: ["PR #11 병합"], todos: ["토큰 화면 그림 바꾸기"] },
  ],
  "2026-12-23": [{ title: "검색 순서를 바꿨다", repo: "folio", detail: "새 기억이 먼저 나온다.", blocks: [["15:10", "16:57"]], outputs: ["PR #10 병합"] }],
  "2026-12-21": [],
  // Last week: fourteen hours in one day, the most that has a name every two hours, and repositories whose names begin alike.
  "2026-12-17": [
    { title: "주문 화면을 새로 그렸다", repo: "example_admin_front", detail: "표와 거르기를 한 화면에 모았다.", blocks: [["08:10", "11:40"]], outputs: ["PR #21 병합"] },
    { title: "주문 목록 API를 더했다", repo: "example_admin_back", detail: "한 번에 50개씩 읽는다.", blocks: [["12:30", "16:05"]], outputs: ["PR #22 병합"] },
    { title: "밤마다 도는 집계를 고쳤다", repo: "example_admin_batch", detail: "같은 주문을 두 번 세지 않는다.", blocks: [["17:20", "19:00"]], outputs: ["PR #23 병합"] },
    { title: "서버에 새 주소를 붙였다", repo: "folio", detail: "", blocks: [["20:10", "20:40"]] },
    { title: "그림을 줄이는 도구를 살폈다", repo: "example-image-tools", detail: "", blocks: [["20:50", "21:50"]] },
  ],
};
const SAID: Record<string, string> = {
  "2026-12-25": "주문 화면을 빠르게 고치고 서버 0.2.0을 냈다", "2026-12-24": "안내서를 다시 쓰고 shop 1.4.0을 냈다", "2026-12-23": "검색 순서를 바꿨다",
};
const NO_TALK = "2026-12-22";
/** The four repositories that have a colour that week. */
const colorsOf = (day: string) => (day < "2026-12-21" ? ["folio", "example_admin_front", "example_admin_back", "example_admin_batch"] : ["folio", "shop", "infra", "docs"]);

/** Minutes covered by the stretches: an overlap counts once, and any work at all is a minute. */
function covered(blocks: { start: string; end: string }[]): number {
  let [sum, until] = [0, 0];
  for (const [start, end] of blocks.map((b) => [Date.parse(b.start), Date.parse(b.end)]).sort((a, b) => a[0] - b[0])) {
    sum += Math.max(0, end - Math.max(start, until));
    until = Math.max(until, end);
  }
  return blocks.length ? Math.max(1, Math.round(sum / MINUTE)) : 0;
}

function workDay(day: string, isMade: boolean, isMaking: boolean): WorklogDay {
  const talks = day === NO_TALK ? 0 : 4;
  const works = !isMade || !talks ? [] : (WORK[day] ?? [{ title: `${Number(day.slice(8))}일에 서버를 손봤다`, repo: "folio", detail: "지난주의 일이다.", blocks: [["14:20", "15:35"]], outputs: ["PR #1 병합"] }]);
  const entries = works.map(({ blocks, steps = [], ...w }, i): WorkEntry => {
    const all = blocks.map(([start, end]) => ({ start: kst(day, start), end: kst(day, end) }));
    return {
      key: `personal-${Number(day.slice(8)) * 10 + i}`, profile: "personal", title: w.title, detail: w.detail ?? "", repo: w.repo ?? null, sources: w.sources ?? [{ tool: "claude-code", agent: "laptop" }],
      start: all[0].start, end: all.at(-1)!.end, minutes: covered(all), blocks: all, outputs: w.outputs ?? [], is_done: w.is_done ?? true,
      steps: steps.map(([at, text]) => ({ at: kst(day, at), text })), notes: w.notes ?? [],
    };
  });
  const points = (key: "todos" | "decisions") => works.flatMap((w, i) => (w[key] ?? []).map((text) => ({ text, day, key: entries[i].key })));
  return {
    day, today: TODAY, timezone: "Asia/Seoul", starts_at: kst(day, "04:00"), ends_at: kst(addDays(day, 1), "04:00"),
    state: { making: isMaking, failed: false, is_due: false, unread: isMade && day === TODAY ? 2 : 0, conversations: talks, generated_at: isMade && talks ? (day === TODAY ? kst(day, "13:40") : kst(addDays(day, 1), "04:10")) : null },
    summary: entries.length ? [SAID[day] ?? "서버를 손봤다"] : [], minutes: covered(entries.flatMap((e) => e.blocks)), entries, todos: points("todos"), decisions: points("decisions"), colors: colorsOf(day),
  };
}

/** The week that holds `on`, from its Monday to its Sunday, or to today. */
function workWeek(on: string, readDay: (day: string) => WorklogDay): WorklogWeek {
  const week = addDays(on, -((new Date(`${on}T00:00:00Z`).getUTCDay() + 6) % 7));
  const days = Array.from({ length: 7 }, (_, i) => addDays(week, i)).filter((d) => d <= TODAY).map(readDay);
  const entries = days.flatMap((d) => d.entries.map((e) => ({ ...e, day: d.day })));
  const minutes = (all: WorkEntry[]) => covered(all.flatMap((e) => e.blocks));
  const repos = [...new Set(entries.map((e) => e.repo))];
  return {
    week, today: TODAY, timezone: "Asia/Seoul", making: false, summary: ["서버와 가게의 새 버전을 내고 백업을 살폈다"], minutes: minutes(entries), count: entries.length,
    days: days.map((d) => ({
      day: d.day, starts_at: d.starts_at, ends_at: d.ends_at, summary: d.summary, minutes: d.minutes, count: d.entries.length, conversations: d.state.conversations, is_made: d.state.generated_at !== null,
      repos: [...new Set(d.entries.flatMap((e) => e.repo ?? []))], bars: d.entries.flatMap((e) => e.blocks.map((b) => ({ repo: e.repo, ...b }))),
    })),
    projects: repos
      .map((repo) => entries.filter((e) => e.repo === repo))
      .map((some) => ({ repo: some[0].repo, text: some[0].repo ? `${some[0].repo}에서 이번 주에 한 일을 한 문장으로 적었다` : "", minutes: minutes(some), entries: some.map(({ day, key, title }) => ({ day, key, title })) }))
      .sort((a, b) => b.minutes - a.minutes),
    todos: days.flatMap((d) => d.todos), decisions: days.flatMap((d) => d.decisions), colors: colorsOf(week),
  };
}

const QUESTIONS = ["배포는 어떻게 되돌리지?", "맥미니는 어떤 모델을 쓰지?", "드림은 언제 돌지?", `주소가 긴 질문 https://example.com/${"long-".repeat(12)}?`];
const topic = (n: number, title: string): AskSource => ({
  id: `page:${n}`, source_type: "page", source_id: n, page: `work/page-${n}`, title, profile: "personal", date: ago(26 * HOUR), text: "배포는 태그를 달면 나간다",
});
const TOLD: Answer = {
  profile: "personal",
  found: true,
  answer: "아니요, main에 병합해도 바로 배포되지 않습니다. 버전 태그를 단 뒤 서버를 업데이트합니다.",
  detail: `릴리스 태그와 서버 업데이트는 하기 전에 주인에게 묻습니다. ${LONG}`,
  sources: [topic(1, "주제 페이지 1"), topic(2, `아주 긴 제목 ${LONG}`), { ...topic(899, ""), id: "episode:899", source_type: "episode", page: null, title: null }],
  near: [],
};
const NOT_FOUND: Answer = { profile: "personal", found: false, answer: "", detail: "", sources: [], near: [topic(3, "주제 페이지 3")] };

const SPAN_DAYS: Record<TrendSpan, number> = { today: 15, "7d": 7, "30d": 30, all: 8 };

function trend(span: TrendSpan): Trend {
  const n = SPAN_DAYS[span];
  const unit = span === "today" ? "hour" : span === "all" ? "month" : "day";
  const buckets = Array.from({ length: n }, (_, i) => {
    if (unit === "hour") return String(i).padStart(2, "0");
    const at = new Date(Date.UTC(2026, 11, 25));
    if (unit === "month") return `2026-${String(12 - (n - 1 - i)).padStart(2, "0")}`;
    at.setUTCDate(at.getUTCDate() - (n - 1 - i));
    return at.toISOString().slice(0, 10);
  });
  const agents = ["claude-code", "antigravity", "hermes"].map((agent, k) => {
    const counts = buckets.map((_, i) => (i === 1 ? 0 : ((i * 37 + k * 53) % 90) * (3 - k)));
    return { agent, counts, total: counts.reduce((a, b) => a + b, 0) };
  });
  const searches = buckets.map((_, i) => (i === 0 ? 0 : (i * 313) % 1900));
  const sum = (v: number[]) => v.reduce((a, b) => a + b, 0);
  return {
    span, unit, timezone: "Asia/Seoul", buckets, agents, total: sum(agents.map((a) => a.total)), searches, searches_total: sum(searches),
  };
}

const STATS: MemoryStats = {
  episodes: 14838,
  pages: 858,
  by_profile: { personal: 9000, work: 5838 },
  by_kind: { note: 12000, event: 2838 },
  pending_cards: 0,
  last_dream_at: ago(6 * MINUTE),
  held_notes: 0,
  last_review_at: null,
  pages_to_review: 0,
  closed_held_notes: 0,
  skipped_notes_7d: 0,
  failed_jobs: 0,
  stale_dream_runs: 0,
};

const STANDUP: Standup = {
  day: "2026-12-25",
  yesterday: [
    { text: "Folio 0.7.0을 운영에 올리고 문제가 없는지 확인했다.", tags: ["Folio 0.7.0", "PR #58"], episode_ids: [900] },
    { text: "첫 화면을 픽셀 숲으로 바꿨다.", tags: ["PR #57"], episode_ids: [899] },
  ],
  today: [{ text: "로그인한 화면을 디자인 규칙에 맞춘다.", tags: ["web"], episode_ids: [] }],
  blockers: [{ text: "상품 문서의 크기 값이 서로 달라 담당자 확인이 필요하다.", tags: ["문서"], episode_ids: [] }],
  episodes_read: 46,
  model: "claude-sonnet-5-5",
  generated_at: ago(3 * HOUR),
  edited_at: null,
};

function agent(name: string, over: Partial<InboxAgent> = {}): InboxAgent {
  return {
    name, role: "", receives: "unknown", reply_speed: "알 수 없음", token_count: 0,
    last_used_at: ago(HOUR), last_seen_at: ago(HOUR), tool: null, last_token: "노트북", retired: false, registered: true, unread: 0, sent: 3, received: 4, webhook: null, ...over,
  };
}

const letter = (id: number, over: Partial<InboxMessage>): InboxMessage =>
  ({
    id, from_agent: "hermes", to_agent: "research-bot", body: `편지 ${id}`, payload: {}, created_at: ago((200 - id) * 20 * MINUTE),
    read_at: ago(MINUTE), read_via: "pull", ...over,
  });

const run = (hours: number, over: Partial<JobRun> = {}): JobRun => ({
  id: `r${hours}`, job: "folio-backup", status: "ok", overdue: false, scheduled_for: ago(hours * HOUR), started_at: ago(hours * HOUR),
  finished_at: ago(hours * HOUR), duration_seconds: 15, host: "server1", attempts: 1, exit_code: 0, summary: "backup ok 86M", error: null, ...over,
});

const JOBS: JobsOverview = {
  alerts: { enabled: true, unsent: 0 },
  checked_at: ago(0),
  hosts: [
    { key: "server1", name: "서버 1", state: "ok", state_since: null, last_seen_at: ago(3 * MINUTE), version: 2, outdated: false, drift: false },
  ],
  jobs: [
    {
      key: "folio-backup", name: "DB 백업", host: "server1", host_name: "서버 1", schedule: "매일 03:15, 09:15, 15:15, 21:15", state: "ok",
      state_since: null, detail: null, running: false, next_run_at: new Date(NOW + 1.25 * HOUR).toISOString(), last_ok_at: ago(4.75 * HOUR),
      runs: [run(4.75), run(10.75, { status: "failed", error: "disk full", exit_code: 1 }), run(16.75)],
    },
    {
      key: "daily", name: "하루 정리", host: "api", host_name: "folio 서버", schedule: "매일 04:30", state: "ok", state_since: null,
      detail: null, running: false, next_run_at: new Date(NOW + 14.5 * HOUR).toISOString(), last_ok_at: ago(9.5 * HOUR),
      runs: [run(9.5, { id: "d1", job: "daily", summary: null })],
    },
  ],
  judged_at: ago(20_000),
  judging: "ok",
};

/** The last `days` days the fake server has records of, oldest first. */
const usageDays = (days: number) =>
  [...Array(Math.min(days, 12)).keys()].reverse().map((back) => new Date(NOW - back * 24 * HOUR).toLocaleDateString("sv-SE", { timeZone: "Asia/Seoul" }));

function usage(days: number): Usage {
  const names = usageDays(days);
  const row = (day: string, purpose: string, provider: string, model: string, calls: number, read: number, wrote: number, price: [number, number] | null, ms: number) => ({
    day, provider, model, purpose, calls, input_tokens: calls * read, output_tokens: wrote ? calls * wrote : null, rate_limited: 0, avg_latency_ms: ms,
    input_usd: price && (calls * read * price[0]) / 1e6, output_usd: price && wrote ? (calls * wrote * price[1]) / 1e6 : null,
  });
  return {
    usage: names.flatMap((day, i) => {
      const n = 1 + ((i * 5) % 7) / 3;
      return [
        row(day, "recall_embed", "voyage", "voyage-4-lite", Math.round(260 * n), 40, 0, [0.02, 0], 210 + i * 4),
        row(day, "rerank", "voyage", "rerank-2.5-lite", Math.round(250 * n), 1500, 0, [0.02, 0], 460 - i * 6),
        row(day, "embed", "voyage", "voyage-4-lite", Math.round(80 * n), 300, 0, [0.02, 0], 190),
        row(day, "extract", "anthropic", "claude-haiku-5-5", Math.round(30 * n), 4000, 300, [0.1, 0.5], 2400),
        row(day, "dream", "anthropic", "claude-sonnet-5-5", Math.round(8 * n), 60_000, 1500, [2, 10], 21_000),
        row(day, "standup", "openai", "a-model-without-a-price", 1, 9000, 500, null, 6000),
      ];
    }),
    jobs: [
      { kind: "dream", status: "done", n: 194 },
      { kind: "extract", status: "queued", n: 2 },
      { kind: "extract", status: "failed", n: 1 },
    ],
    first_day: usageDays(90)[0],
    dream_by_profile: [
      { profile: "work", calls: 120, usd: 14.2 },
      { profile: "personal", calls: 60, usd: 6.1 },
    ],
  };
}

function usageAgents(days: number): AgentsUsage {
  const names = usageDays(days);
  /** `size` things a day, up and down; `from`: the first day of it. */
  const wave = (size: number, turn: number, from = 0) => names.map((_, i) => (i < from ? 0 : Math.round(size * (0.4 + ((i * turn) % 5) / 4))));
  const total = (values: number[]) => values.reduce((n, v) => n + v, 0);
  const row = (agent: string | null, finds: number, saves: number, sent: number, turn: number, over: Partial<AgentUsage> = {}): AgentUsage => {
    const recalls = wave(finds, turn, Math.max(0, names.length - 6));
    const saved = wave(saves, turn + 1);
    return {
      agent, recalls, saved, tools: ["claude-code"], recalls_auto: Math.round(total(recalls) * 0.7), recalls_found: Math.round(total(recalls) * 0.8),
      sessions: wave(saves ? 3 : 1, turn), sessions_total: total(wave(saves ? 3 : 1, turn)), hours: [...Array(24).keys()].map((h) => (h < 8 ? 0 : (h * turn * (finds + saves)) % 90)),
      notes: { used: Math.round(total(saved) * 0.5), kept: Math.round(total(saved) * 0.3), held: Math.round(total(saved) * 0.1), unread: Math.round(total(saved) * 0.1) },
      repos: saves ? [{ repo: "Folio", n: saves * 6 }, { repo: `example-${LONG}`, n: saves * 2 }] : [],
      letters: wave(sent, turn), tool: null, last_seen_at: ago(turn * HOUR), retired: false, ...over,
    };
  };
  const agents = [
    row("laptop", 90, 40, 4, 3),
    row("hermes", 60, 24, 6, 2, { tools: ["hermes", "claude-code"] }),
    row("research-bot", 30, 12, 1, 4, { tools: ["codex"], recalls_found: 20 }),
    row("home-server", 14, 6, 0, 6, { retired: true }),
    row("reader", 12, 0, 0, 7, { tools: ["mcp"], tool: "mcp" }),
    row(null, 8, 0, 0, 3, { tools: [], last_seen_at: null }),
  ];
  return {
    timezone: "Asia/Seoul", days: names, recalls_since: names[Math.max(0, names.length - 6)], agents,
    letters: [
      { from_agent: "laptop", to_agent: "hermes", n: 31 },
      { from_agent: "hermes", to_agent: "laptop", n: 44 },
      { from_agent: "hermes", to_agent: "research-bot", n: 12 },
      { from_agent: "me", to_agent: "laptop", n: 5 },
      { from_agent: "research-bot", to_agent: "me", n: 1 },
    ],
  };
}

const token = (id: string, name: string, over: Partial<ApiTokenInfo> = {}): ApiTokenInfo =>
  ({ id, name, agent: null, prefix: "folio_exam", scopes: ["memory"], created_at: ago(200 * HOUR), last_used_at: ago(HOUR), inject_briefs: true, profile: null, reads_shared: true, ...over });

const card = (id: string, over: Partial<Card> = {}): Card => ({
  id, profile: "personal", run_id: null, kind: "brief_edit", title: "공용 브리프 고치기", reason: "새 규칙이 생겼습니다",
  payload: { scope: "shared", body: "# 규칙\n- 짧게 답한다" }, base_version: 1, status: "applied", created_at: ago(5 * HOUR), decided_at: ago(5 * HOUR), ...over,
});

export class FakeServer {
  signedIn = true;
  methods: LoginMethods = { google: false, password: true, setup_required: false };
  me = structuredClone(ME);
  tokens = [
    token("t1", "노트북"),
    token("t4", "집 서버", { agent: "home-server" }),
    token("t2", `아주 긴 이름의 토큰 ${LONG}`),
    token("t3", "예약 작업 보고", { scopes: ["jobs:report"] }),
  ];
  briefs: Briefs = {
    limit: 6000,
    scopes: [
      { scope: "shared", body: "## 말하는 방식\n- 짧게 답한다\n\n## 도구\n- 기록은 저장소에 남긴다", version: 3, approved_at: ago(90 * HOUR), edited_by: "person" },
      { scope: "claude-code", body: AGENT_BRIEF, version: 1, approved_at: ago(80 * HOUR), edited_by: "claude-code" },
    ],
  };
  cards: Card[] = [card("c1"), card("c2", { status: "pending", title: "페이지 합치기 제안", kind: "page_merge", payload: { source: "work/a", target: "work/b" } })];
  letters: InboxMessage[] = [
    letter(130, { from_agent: "laptop", to_agent: "hermes", body: "배포가 끝났습니다. 확인 부탁합니다.", read_at: null, read_via: null }),
    letter(100, { from_agent: "codex", to_agent: "laptop", body: "정리를 마쳤습니다." }),
    letter(99, { from_agent: "laptop", to_agent: "codex", body: "고맙습니다.", read_at: null, read_via: null }),
    ...Array.from({ length: 14 }, (_, i) => letter(129 - i, i === 3 ? { body: LONG } : {})),
  ];
  accounts = [
    { id: "u1", handle: "owner", role: "master", disabled: false },
    { id: "u2", handle: "friend", role: "member", disabled: false },
  ];
  ai: AiSettings = {
    fake: false,
    can_save_keys: true,
    providers: [
      { id: "openai", label: "OpenAI", llm: true, embed: true, rerank: false, preset: { extract_model: "openai-model-1", dream_model: "openai-model-2", embed_provider: "openai", embed_model: "openai-embed-1" }, key: { source: "saved", hint: "1234", broken: false }, status: { state: "ok", at: ago(MINUTE) } },
      { id: "anthropic", label: "Anthropic", llm: true, embed: false, rerank: false, preset: { extract_model: "claude-haiku-5-5", dream_model: "claude-sonnet-5-5", embed_provider: "voyage", embed_model: "voyage-4-lite" }, key: { source: "env", hint: "", broken: false }, status: { state: "ok", at: ago(MINUTE) } },
      { id: "gemini", label: "Google Gemini", llm: true, embed: true, rerank: false, preset: { extract_model: "gemini-model-1", dream_model: "gemini-model-2", embed_provider: "gemini", embed_model: "gemini-embed-1" }, key: null, status: null },
      { id: "voyage", label: "Voyage AI", llm: false, embed: true, rerank: true, preset: null, key: { source: "env", hint: "", broken: false }, status: { state: "ok", at: ago(MINUTE) } },
    ],
    llm: { provider: "anthropic", extract_model: "claude-haiku-5-5", dream_provider: "anthropic", dream_model: "claude-sonnet-5-5" },
    embed: { provider: "voyage", model: "voyage-4-lite" },
    rerank: { provider: "voyage", model: "rerank-3-lite" },
    switching: null,
    index: { chunks: 1200, chars: 340000 },
  };
  /** Days whose work is not written down yet, and those being written: the next look at one finds it done. */
  notMade = new Set(["2026-12-23"]);
  making = new Set<string>();

  private workDay(day: string): WorklogDay {
    if (this.making.delete(day)) this.notMade.delete(day);
    return workDay(day, !this.notMade.has(day), false);
  }

  /** Every change a screen sent, for the test to look at. */
  sent: { method: string; path: string; body: unknown }[] = [];
  /** Paths that answer 500. */
  broken = new Set<string>();

  /** The address book. Its unread counts come from the letters. */
  agents: InboxAgent[] = [
    agent("laptop", { role: "코드를 고치고 시험한다", tool: "claude-code" }),
    agent("hermes", { role: LONG, tool: "hermes", last_token: "집 서버" }),
    agent("research-bot", { tool: "codex", receives: "pull", reply_speed: "다음 질문 때 (쉬는 동안에는 보지 못함)", last_seen_at: ago(3 * MINUTE) }),
    agent("home-server", { retired: true, token_count: 1, last_seen_at: ago(400 * HOUR), tool: "cli", last_token: "집 서버" }),
    // No agent any more: only letters still say this name.
    agent("codex", { registered: false, last_used_at: null, last_seen_at: null, last_token: null, sent: 1, received: 1 }),
  ];

  private overview(): InboxAgents {
    const unread = (name: string) => this.letters.filter((m) => m.to_agent === name && !m.read_at).length;
    return { agents: this.agents.map((a) => ({ ...a, unread: unread(a.name) })), links: [] };
  }

  private refuse(status: number, detail: unknown): Response {
    return new Response(JSON.stringify({ detail }), { status });
  }

  /** The 422 for a name of the wrong shape, as the server sends it; null for a good one. */
  private badName(field: string, name: unknown): Response | null {
    if (/^[a-z0-9][a-z0-9-]{0,39}$/.test(String(name)) && name !== "me" && name !== "shared") return null;
    const text = "에이전트 이름은 영어 소문자·숫자·하이픈으로 40자까지입니다 (예: laptop). 'me'와 'shared'는 쓸 수 없습니다";
    return this.refuse(422, [{ type: "value_error", loc: ["body", field], msg: `Value error, ${text}` }]);
  }

  answer(method: string, url: URL, body: Record<string, unknown> | undefined): unknown {
    const path = url.pathname.replace(/^\/memory\/api\/memory/, "mem:").replace("mem:/", "mem:");
    const q = url.searchParams;
    const of = (key: string) => q.get(key);
    if (path === "/api/auth/methods") return this.methods;
    if (path === "/api/auth/logout") return void (this.signedIn = false);
    if (!this.signedIn) return this.refuse(401, "로그인이 필요합니다");
    if (method !== "GET") this.sent.push({ method, path, body });
    let m: RegExpMatchArray | null;
    switch (`${method} ${path}`) {
      case "GET /api/me": return this.me;
      case "GET /api/health": return { status: "ok", version: "0.8.0" };
      case "GET /memory/health": return { ok: true };
      case "GET /api/inbox/agents": return this.overview();
      case "POST /api/inbox/agents": {
        const name = String(body?.name);
        const bad = this.badName("name", name);
        if (bad) return bad;
        if (this.agents.some((a) => a.name === name && a.registered)) return this.refuse(409, `'${name}' 에이전트가 이미 있습니다`);
        this.agents = this.agents.filter((a) => a.name !== name);
        this.agents.push(agent(name, { last_used_at: null, last_seen_at: null, last_token: null, sent: 0, received: 0 }));
        return { name, retired: false };
      }
      case "GET /api/inbox/messages": {
        const who = of("agent");
        return { messages: this.letters.filter((l) => !who || l.from_agent === who || l.to_agent === who), has_more: false };
      }
      case "GET /api/inbox/release":
        return { plugin_version: null, handoff_version: null, released_at: null, released_by: null, latest_plugin_version: "0.7.0" } satisfies InboxRelease;
      case "GET /api/jobs": return JOBS;
      case "GET /api/usage": return usage(Number(of("days")));
      case "GET /api/usage/agents": return usageAgents(Number(of("days")));
      case "GET /api/tokens": return this.tokens;
      case "POST /api/tokens": {
        const bad = body?.agent ? this.badName("agent", body.agent) : null;
        if (bad) return bad;
        if (body?.agent && Array.isArray(body.scopes) && !body.scopes.includes("memory")) {
          const text = "작업 보고만 하는 토큰에는 에이전트를 고정할 수 없습니다. 에이전트 이름은 기억과 우편함에서만 씁니다";
          return this.refuse(422, [{ type: "value_error", loc: ["body"], msg: `Value error, ${text}` }]);
        }
        const made = token(`t${this.tokens.length + 1}`, String(body?.name), { agent: (body?.agent as string) ?? null });
        this.tokens = [made, ...this.tokens];
        return { ...made, token: "folio_example-token-shown-once" };
      }
      case "GET /api/accounts": return this.accounts;
      case "GET mem:stats": return { ...STATS, pending_cards: this.cards.filter((c) => c.status === "pending").length } satisfies MemoryStats;
      case "GET mem:profiles": return { profiles: [{ name: "personal", episodes: 9000, pages: 600 }, { name: "work", episodes: 5838, pages: 258 }] };
      case "GET mem:trend": return trend(of("span") as TrendSpan);
      case "GET mem:standup": return { day: of("day"), standup: STANDUP };
      case "PUT mem:standup": return { day: of("day"), standup: { ...STANDUP, ...body, edited_at: ago(0) } };
      case "GET mem:briefs": return this.briefs;
      case "PUT mem:brief":
        this.briefs.scopes = this.briefs.scopes.map((s) => (s.scope === body?.scope ? { ...s, body: String(body.body), version: s.version + 1 } : s));
        return { status: "applied" };
      case "GET mem:cards": return { cards: this.cards.filter((c) => c.status === of("status")) };
      case "GET mem:dream": return DREAM;
      case "GET mem:dream/pages":
        return of("before")
          ? { days: [dreamPages("2026-12-23", 48 * HOUR, 1)], next_before: null }
          : { days: [dreamPages(TODAY, 6 * MINUTE, 14), dreamPages("2026-12-24", 24 * HOUR, 3)], next_before: "2026-12-24" };
      case "GET mem:dream/cards": return { days: DREAM_CARDS, next_before: null };
      case "GET mem:dream/briefs": return { days: DREAM_BRIEFS, next_before: null };
      case "GET mem:dream/held": return HELD;
      case "GET mem:worklog": return this.workDay(of("day") ?? TODAY);
      case "GET mem:worklog/week": return workWeek(of("day") ?? TODAY, (day) => this.workDay(day));
      case "POST mem:worklog/generate": {
        const day = of("day") ?? TODAY;
        this.making.add(day);
        return workDay(day, !this.notMade.has(day), true);
      }
      case "GET mem:pages": return { profile: of("profile") ?? "personal", pages: PAGES };
      case "GET mem:episodes":
        return {
          episodes: EPISODES.filter(
            (e) => (!of("kind") || e.kind === of("kind")) && (!of("profile") || e.profile === of("profile")) && (!of("q") || e.body.includes(of("q")!)),
          ),
          next_before_id: null,
        };
      case "GET mem:ask/suggestions": return { profile: of("profile") ?? "personal", questions: QUESTIONS };
      case "POST mem:ask": {
        const question = String(body?.question);
        if (question.includes("AI 없음")) return this.refuse(503, "답할 AI가 설정되지 않았습니다. 관리자가 설정 화면에서 회사와 모델을 골라야 합니다");
        if (question.includes("고장")) return this.refuse(502, "Anthropic: 요청이 거절되었습니다 (HTTP 429)");
        return { ...(question.includes("자동차") ? NOT_FOUND : TOLD), profile: (body?.profile as string) ?? "personal" };
      }
      case "GET mem:ai": return this.ai;
      case "PUT mem:ai/setup": {
        const { provider, key, voyage_key } = body as { provider: AiSettings["providers"][number]["id"]; key: string | null; voyage_key: string | null };
        const saved = { source: "saved", hint: "abcd", broken: false };
        const { extract_model, dream_model, embed_provider, embed_model } = this.ai.providers.find((p) => p.id === provider)!.preset!;
        return (this.ai = {
          ...this.ai,
          providers: this.ai.providers.map((p) => ((p.id === provider && key) || (p.id === "voyage" && voyage_key) ? { ...p, key: saved } : p)),
          llm: { provider, extract_model, dream_provider: provider, dream_model },
          embed: this.ai.embed ?? { provider: embed_provider, model: embed_model },
        });
      }
      case "POST mem:ai/check":
        return (this.ai = { ...this.ai, providers: this.ai.providers.map((p) => ({ ...p, status: p.key && { state: "ok" as const, at: ago(0) } })) });
      case "PUT mem:ai/llm": return (this.ai = { ...this.ai, llm: body as AiSettings["llm"] });
    }
    if (method === "PUT" && (m = path.match(/^mem:ai\/keys\/(\w+)$/))) {
      const id = m[1];
      const key = { source: "saved", hint: String(body?.key).slice(-4), broken: false };
      return (this.ai = { ...this.ai, providers: this.ai.providers.map((p) => (p.id === id ? { ...p, key } : p)) });
    }
    if ((m = path.match(/^mem:ai\/models\/(\w+)$/))) {
      const id = m[1];
      return id === "anthropic"
        ? { llm: ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-6"], embed: [] }
        : { llm: Array.from({ length: 40 }, (_, i) => `${id}-model-${i + 1}`), embed: [`${id}-embed-1`, `${id}-embed-2`] };
    }
    if ((m = path.match(/^mem:episodes\/(\d+)$/))) return { ...EPISODES.find((e) => e.id === Number(m![1])), redacted: false };
    if ((m = path.match(/^mem:pages\/\w+\/page-(\d+)$/))) {
      const page = PAGES[Number(m[1]) - 1];
      return {
        page: { ...page, current: "# 지금 내용\n\n- 배포는 태그로 한다\n- 되돌리기는 한 줄이다", merged_into: null, created_at: ago(900 * HOUR) },
        history: [{ version: page.version, change: "배포 방법을 고쳤다", created_at: ago(HOUR) }],
        evidence: [{ id: 900, kind: "note", body: "배포는 태그를 달면 나간다", at: ago(HOUR) }],
      } satisfies PageDetail;
    }
    if ((m = path.match(/^mem:dream\/pages\/(\d+)$/))) return { id: Number(m[1]), day: of("day"), edits: DREAM_EDITS };
    if ((m = path.match(/^mem:cards\/(\w+)\/(approve|reject)$/))) {
      const status = m[2] === "approve" ? "applied" : "rejected";
      this.cards = this.cards.map((c) => (c.id === m![1] ? { ...c, status } : c));
      return { status };
    }
    if ((m = path.match(/^\/api\/inbox\/messages\/(\d+)\/read$/))) {
      this.letters = this.letters.map((l) => (l.id === Number(m![1]) ? { ...l, read_at: ago(0), read_via: "web" as InboxMessage["read_via"] } : l));
      return this.letters.find((l) => l.id === Number(m![1]));
    }
    if ((m = path.match(/^\/api\/inbox\/agents\/([^/]+)\/(retire|restore)$/))) {
      const state = { name: decodeURIComponent(m[1]), retired: m[2] === "retire" };
      if (!this.agents.some((a) => a.name === state.name && a.registered)) return this.refuse(404, `'${state.name}'은(는) 에이전트 목록에 없는 이름이라 끄거나 켤 수 없습니다. 편지에만 남은 이름일 수 있습니다`);
      this.agents = this.agents.map((a) => (a.name === state.name ? { ...a, ...state } : a));
      return state;
    }
    if ((m = path.match(/^\/api\/accounts\/(\w+)\/role$/))) {
      this.accounts = this.accounts.map((a) => (a.id === m![1] ? { ...a, role: String(body?.role) } : a));
      return this.accounts.find((a) => a.id === m![1]);
    }
    if (method === "DELETE" && (m = path.match(/^\/api\/tokens\/(\w+)$/))) {
      this.tokens = this.tokens.filter((t) => t.id !== m![1]);
      return undefined;
    }
    throw new Error(`the fake server has no answer for ${method} ${url.pathname}`);
  }

  /** What the screens asked that no one answers; a test fails on it. */
  unknown: string[] = [];

  handle = async (route: Route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (this.broken.has(url.pathname)) return route.fulfill({ status: 500, json: { detail: "서버가 답하지 못했습니다" } });
    try {
      const raw = request.postData();
      const answer = this.answer(request.method(), url, raw ? JSON.parse(raw) : undefined);
      if (answer instanceof Response) return await route.fulfill({ status: answer.status, json: await answer.json() });
      return await (answer === undefined ? route.fulfill({ status: 204 }) : route.fulfill({ json: answer }));
    } catch (e) {
      this.unknown.push(String(e));
      return route.fulfill({ status: 404, json: { detail: String(e) } });
    }
  };
}

/** Opens a screen and waits until nothing on it is loading. */
export async function open(page: Page, path: string) {
  await page.goto(path);
  await expect(page.locator("#app-main")).toBeVisible();
  await expect(page.getByText("불러오는 중입니다")).toHaveCount(0);
}

/** `server`: the fake server, already behind the page, with a session and a still clock. A script error fails the test. */
export const test = base.extend<{ server: FakeServer }>({
  server: [
    async ({ page, context, baseURL }, use) => {
      const server = new FakeServer();
      const errors: string[] = [];
      page.on("pageerror", (e) => errors.push(e.message));
      page.on("console", (m) => {
        // The browser logs every 4xx and 5xx itself; tests that want those ask for them.
        if (m.type() === "error" && !m.text().startsWith("Failed to load resource")) errors.push(m.text());
      });
      await context.addCookies([{ name: "folio_session", value: "e2e", url: baseURL! }]);
      await page.clock.setFixedTime(NOW);
      await page.route(/^https?:\/\/[^/]+\/(api|memory)\//, server.handle);
      await use(server);
      expect(errors, "script errors on the page").toEqual([]);
      expect(server.unknown, "requests nobody answers").toEqual([]);
    },
    { auto: true },
  ],
});
export { expect };
