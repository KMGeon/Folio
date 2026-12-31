/**
 * The public agent API, described once. The public API docs and /llms.txt both
 * read from here, so they never drift apart.
 *
 * The server mounts the memory service at `/memory` and forwards `/memory/<path>` to
 * memory `/<path>` 1:1 (docs/CONTRACTS.md §3, §4), so memory's own routes
 * (`/api/memory/*`, `/api/sessions/*`, `/mcp`, `/health`) appear here under `/memory`.
 * The inbox stays at `/mcp/inbox*` on the server. Paths are full paths from the site root.
 */

import { API_RESPONSES } from "./api-responses";

/**
 * Every address is built from `origin`: the site the docs are read on (the browser's
 * origin on the screen, the request's origin for /llms.txt). The same image runs on any
 * domain, so no domain is written here.
 */

/** What a plugin or SDK puts in its `url` setting. */
export function memoryBaseUrl(origin: string): string {
  return `${origin}/memory`;
}

export type HttpMethod = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

export type ApiParam = {
  name: string;
  type: string;
  required?: boolean;
  description: string;
};

export type ApiEndpoint = {
  id: string;
  method: HttpMethod;
  /** From the site root, e.g. `/memory/api/memory/recall`. */
  path: string;
  summary: string;
  description?: string;
  /** Only master and admin accounts may call it; members get 403. */
  adminOnly?: boolean;
  /** Only a signed-in browser may call it: a token gets 401. */
  webOnly?: boolean;
  query?: ApiParam[];
  body?: ApiParam[];
  /** A request body to show, as JSON text. */
  example?: string;
};

export type ApiSection = { id: string; title: string; summary: string; endpoints: ApiEndpoint[] };

const SCOPE_PARAMS: ApiParam[] = [
  { name: "profile", type: "string", description: "기억 칸(예: personal, work). 비우면 토큰·저장소에 맞는 칸이 정해집니다." },
  { name: "repo", type: "string", description: "저장소 이름. 칸을 고르고 결과를 좁히는 데 씁니다." },
];

export const API_SECTIONS: ApiSection[] = [
  {
    id: "basics",
    title: "연결 확인",
    summary: "서버가 답하는지 봅니다",
    endpoints: [
      {
        id: "health",
        method: "GET",
        path: "/memory/health",
        summary: "기억 엔진이 살아 있는지 확인합니다.",
      },
    ],
  },
  {
    id: "write",
    title: "기억 넣기",
    summary: "기억 한 줄이나 대화를 올립니다",
    endpoints: [
      {
        id: "episode-add",
        method: "POST",
        path: "/memory/api/memory/episodes",
        summary: "기억 하나를 덧붙입니다. 지우거나 고치는 주소는 없습니다.",
        description:
          "같은 idempotency_key로 다시 보내면 새로 만들지 않고 created=false를 돌려줍니다. 직접 남긴 기억(event)을 넣으면 몇 분 뒤 드림이 주제 페이지를 고칩니다.",
        body: [
          { name: "body", type: "string", required: true, description: "내용. 20,000자까지. 비밀값처럼 보이는 글은 가려서 저장합니다." },
          { name: "idempotency_key", type: "string", required: true, description: "중복을 막는 고유 키. 300자까지." },
          { name: "kind", type: "string", description: "event(직접 남긴 기억, 기본) · note(뽑은 기억) · legacy(옮긴 기억). legacy는 기억을 한꺼번에 옮겨 넣되 정리하지 않으려 할 때만 씁니다. 검색은 되지만 드림과 하루 정리에 들어가지 않습니다." },
          { name: "occurred_at", type: "string", description: "일이 있었던 때(ISO 8601)." },
          { name: "origin", type: "string", description: "user(사용자가 직접 한 말) · inferred(AI가 정리하거나 짐작한 것). 비우면 모름." },
          { name: "session_id", type: "string", description: "묶을 세션 ID." },
          { name: "agent", type: "string", description: "기억을 남긴 도구 이름 (예: claude-code). 누가 남겼는지는 X-Agent-Id의 이름으로 적습니다." },
          ...SCOPE_PARAMS,
        ],
        example: `{
  "body": "배포는 main에 머지하면 GitHub Actions가 한다",
  "idempotency_key": "note-2026-12-21-deploy",
  "kind": "note"
}`,
      },
      {
        id: "session-lines",
        method: "POST",
        path: "/memory/api/sessions/{session_id}/lines",
        summary: "세션 대화 줄을 올립니다. 기억 엔진이 이 줄에서 기억할 것을 뽑습니다.",
        description: "같은 uuid의 줄은 한 번만 저장합니다. 한 번에 2,000줄까지.",
        body: [
          { name: "lines", type: "array", required: true, description: "줄 목록: uuid, role(user·assistant), text, ts." },
          { name: "agent", type: "string", description: "대화가 오간 도구 이름 (예: claude-code). 누구의 대화인지는 X-Agent-Id의 이름으로 적습니다." },
          ...SCOPE_PARAMS,
        ],
        example: `{
  "lines": [
    { "uuid": "line-1", "role": "user", "text": "앞으로 커밋 제목은 한국어로", "ts": "2026-12-21T09:00:00Z" }
  ]
}`,
      },
    ],
  },
  {
    id: "read",
    title: "기억 찾기",
    summary: "검색, 페이지, 브리프, 통계를 읽습니다",
    endpoints: [
      {
        id: "recall",
        method: "POST",
        path: "/memory/api/memory/recall",
        summary: "뜻으로 찾습니다. 벡터 + 키워드 검색을 섞고 다시 순위를 매겨 페이지와 노트를 돌려줍니다.",
        description:
          "페이지 결과의 evidence에는 그 페이지에 들어간 노트 가운데 질문에 맞은 것이 2개까지 들어 있습니다. 페이지 글에서 빠진 숫자와 날짜는 여기서 읽습니다. " +
          "score_kind는 score가 무엇으로 만든 값인지 알려 줍니다. rerank는 재정렬 모델이 매긴 관련도이고, rank는 순위로만 만든 값이라 관련이 없어도 높습니다. " +
          "similarity(뜻이 가까운 정도, 뜻으로 찾지 못했으면 null)와 keyword_hits · keyword_terms(글에 맞은 질문 낱말 수와 질문의 낱말 수)는 min_score 판정에 쓰는 근거입니다.",
        body: [
          { name: "query", type: "string", required: true, description: "찾을 말. 4,000자까지." },
          { name: "top_k", type: "number", description: "결과 수(기본 5, 1~20)." },
          {
            name: "min_score",
            type: "number",
            description:
              "0보다 크면 기준을 넘은 결과만 줍니다. 재정렬 모델이 답한 검색은 이 숫자로만 거르고, 답하지 못한 검색(점수가 모두 rank)은 숫자 대신 근거(뜻이 가까운 정도, 맞은 낱말)로 판정합니다.",
          },
          { name: "gate", type: "string", description: "auto(기본) 또는 score. score면 재정렬 모델이 답하지 못한 검색도 min_score와 숫자로 견줍니다(예전 방식)." },
          { name: "type", type: "string", description: "페이지 종류로 좁힙니다." },
          { name: "include_evidence", type: "boolean", description: "페이지의 근거 노트도 함께 받습니다." },
          ...SCOPE_PARAMS,
        ],
        example: `{
  "query": "배포는 어떻게 하지",
  "top_k": 5
}`,
      },
      {
        id: "related",
        method: "POST",
        path: "/memory/api/memory/related",
        summary: "기억 하나와 뜻이 가까운 다른 기억을 찾습니다. id 또는 type과 slug로 기준을 정합니다.",
        description: "결과의 score는 기준 기억과 뜻이 가까운 정도입니다 (score_kind는 similarity).",
        body: [
          { name: "id", type: "string", description: "검색 결과의 id (예: page:3, episode:12)." },
          { name: "type", type: "string", description: "기준 페이지의 종류. slug와 함께 씁니다." },
          { name: "slug", type: "string", description: "기준 페이지의 이름." },
          { name: "top_k", type: "number", description: "결과 수(기본 5, 1~20)." },
          { name: "include_evidence", type: "boolean", description: "페이지에 들어간 근거 노트도 함께 받습니다." },
          ...SCOPE_PARAMS,
        ],
        example: `{
  "id": "page:3",
  "top_k": 5
}`,
      },
      {
        id: "brief",
        method: "GET",
        path: "/memory/api/memory/brief",
        summary: "세션을 시작할 때 읽는 브리프(공용 + 이 에이전트 칸)를 받습니다. agent를 안 주면 이 요청의 에이전트.",
        query: [{ name: "agent", type: "string", description: "에이전트 이름 (예: laptop)." }],
      },
      {
        id: "briefs",
        method: "GET",
        path: "/memory/api/memory/briefs",
        summary: "브리프 칸 전부(공용 + 에이전트마다)를 판 번호와 함께 받습니다.",
      },
      {
        id: "pages",
        method: "GET",
        path: "/memory/api/memory/pages",
        summary: "드림이 정리한 주제 페이지 목록입니다. 최근에 바뀐 순.",
        query: [
          { name: "type", type: "string", description: "페이지 종류로 좁힙니다." },
          { name: "status", type: "string", description: "active · merged 등 상태로 좁힙니다." },
          ...SCOPE_PARAMS,
        ],
      },
      {
        id: "page",
        method: "GET",
        path: "/memory/api/memory/pages/{type}/{slug}",
        summary: "페이지 하나의 지금 내용, 최근 버전 10개, 근거 노트 20개.",
        query: SCOPE_PARAMS,
      },
      {
        id: "page-history",
        method: "GET",
        path: "/memory/api/memory/pages/{id}/history",
        summary: "페이지의 모든 버전과 그때의 이전 내용.",
        query: [{ name: "version", type: "number", description: "한 버전만 봅니다." }],
      },
      {
        id: "episodes",
        method: "GET",
        path: "/memory/api/memory/episodes",
        summary: "쌓인 기억을 최신순으로 50개씩 봅니다. agent는 남긴 에이전트, tool은 그때 쓴 도구입니다.",
        description: "다음 쪽은 응답의 next_before_id를 before_id로 넘깁니다.",
        query: [
          { name: "profile", type: "string", description: "기억 칸으로 좁힙니다." },
          { name: "kind", type: "string", description: "event(직접 남긴 기억) · note(뽑은 기억) · legacy(옮긴 기억. 드림과 하루 정리에 들어가지 않음)." },
          { name: "q", type: "string", description: "내용에 이 글자가 든 것만." },
          { name: "before_id", type: "number", description: "이 번호보다 오래된 것부터." },
          { name: "limit", type: "number", description: "한 번에 받을 개수(기본 50)." },
        ],
      },
      {
        id: "episode",
        method: "GET",
        path: "/memory/api/memory/episodes/{id}",
        summary: "기억 하나. 가려졌는지(redacted)도 알려 줍니다.",
      },
      {
        id: "stats",
        method: "GET",
        path: "/memory/api/memory/stats",
        summary: "노트·페이지 수, 칸·종류별 수, 검토할 카드 수, 마지막 드림 시각. 보류한 노트, 최근 7일 동안 뽑다가 버린 노트, 실패한 작업, 오래 끝나지 않은 드림의 수도 알려 줍니다.",
      },
      {
        id: "profiles",
        method: "GET",
        path: "/memory/api/memory/profiles",
        summary: "기억 칸 목록과 칸마다 노트·페이지 수.",
      },
      {
        id: "trend",
        method: "GET",
        path: "/memory/api/memory/trend",
        summary: "기간 안에 쌓인 기억(에이전트별)과 검색 횟수. 오늘은 시간마다, 나머지는 날마다(전체가 길면 달마다).",
        query: [
          { name: "span", type: "string", description: "today · 7d · 30d · all (기본 7d)." },
          { name: "profile", type: "string", description: "한 칸만 볼 때 칸 이름." },
        ],
      },
      {
        id: "usage",
        method: "GET",
        path: "/memory/api/memory/usage",
        summary: "최근 AI 호출(날짜·제공자·모델·용도별)과 작업 큐 상태.",
        query: [{ name: "days", type: "number", description: "며칠 치를 볼지(기본 30)." }],
      },
      {
        id: "mcp",
        method: "POST",
        path: "/memory/mcp",
        summary: "MCP(JSON-RPC over HTTP) 입구. 검색, 페이지, 이력, 기억 남기기, 브리프 도구 7개를 줍니다.",
      },
    ],
  },
  {
    id: "inbox",
    title: "우편함",
    summary: "편지를 보내고 가져옵니다",
    endpoints: [
      {
        id: "inbox-send",
        method: "POST",
        path: "/mcp/inbox",
        summary: "다른 에이전트에게 편지를 넣습니다. 보낸 이는 이 요청의 에이전트 이름입니다.",
        description: "우편함의 주소는 모두 에이전트 이름을 밝힌 요청(X-Agent-Id)만 부를 수 있습니다. 받는 쪽에 웹훅이 있으면 folio가 바로 보냅니다.",
        body: [
          { name: "to", type: "string", required: true, description: "받는 에이전트 이름 (주소록에 있는 이름)." },
          { name: "body", type: "string", required: true, description: "내용. 16,000자까지." },
          { name: "payload", type: "object", description: "덧붙일 자료(JSON). 32KB까지." },
        ],
        example: `{
  "to": "research-bot",
  "body": "folio 배포가 끝났어. 확인 부탁해."
}`,
      },
      {
        id: "inbox-unread",
        method: "GET",
        path: "/mcp/inbox",
        summary: "내 앞으로 온 안 읽은 편지를 오래된 순으로 가져옵니다. 읽음 표시 전까지 계속 옵니다.",
        query: [{ name: "limit", type: "number", description: "가져올 최대 개수(기본 20, 최대 50)." }],
      },
      {
        id: "inbox-read",
        method: "POST",
        path: "/mcp/inbox/read",
        summary: "이 번호까지 내 편지를 읽음으로 표시합니다.",
        body: [{ name: "up_to", type: "number", required: true, description: "마지막으로 처리한 편지 번호(id)." }],
        example: `{
  "up_to": 12
}`,
      },
      {
        id: "inbox-agents",
        method: "GET",
        path: "/mcp/inbox/agents",
        summary: "우편함 주소록입니다. 시작할 때 한 번 불러 누구에게 무엇을 맡길지 고릅니다.",
        description:
          "you(나의 이름), rules(지킬 규칙), agents(name, role 하는 일, receives 받는 방식, reply_speed 얼마나 빨리 보는지, last_seen, is_you)를 돌려줍니다.",
      },
      {
        id: "inbox-me",
        method: "PUT",
        path: "/mcp/inbox/me",
        summary: "주소록의 내 소개를 고칩니다. 넣지 않은 칸은 그대로 둡니다.",
        body: [
          { name: "role", type: "string", description: "하는 일 한 줄. 300자까지. 빈 문자열이면 지웁니다." },
          { name: "receives", type: "string", description: "편지를 받는 방식: pull(몇 초마다 확인). null이면 지웁니다." },
        ],
        example: `{
  "role": "코드를 고치고 시험한다. 저장소 작업과 PR",
  "receives": "pull"
}`,
      },
    ],
  },
  {
    id: "web",
    title: "웹 전용",
    summary: "토큰 만들기, 에이전트 만들기·끄기·켜기",
    endpoints: [
      {
        id: "token-create",
        method: "POST",
        path: "/api/tokens",
        summary: "토큰을 만듭니다. 토큰 글자는 이 응답에서 한 번만 보입니다.",
        description: "agent를 비우면 토큰 하나를 여러 프로그램이 저마다의 이름으로 같이 씁니다. 꺼 둔 에이전트에 고정하면 409, 고정할 이름의 모양이 틀리면 422입니다.",
        webOnly: true,
        body: [
          { name: "name", type: "string", required: true, description: "알아보기 위한 토큰 이름. 60자까지." },
          { name: "agent", type: "string", description: "에이전트 고정. 적으면 이 토큰은 그 이름으로만 쓸 수 있고, 다른 X-Agent-Id는 403입니다." },
          { name: "profile", type: "string", description: "칸 잠금. 적으면 그 칸의 기억만 읽고 씁니다." },
        ],
        example: `{
  "name": "내 토큰"
}`,
      },
      {
        id: "agent-create",
        method: "POST",
        path: "/api/inbox/agents",
        summary: "에이전트 이름을 미리 만듭니다. 새 이름은 처음 접속할 때 저절로 올라오므로 꼭 부르지 않아도 됩니다.",
        description: "이미 있는 이름이면 409, 이름 모양이 틀리면 422입니다.",
        webOnly: true,
        body: [{ name: "name", type: "string", required: true, description: "영어 소문자·숫자·하이픈으로 40자까지. me와 shared는 쓸 수 없습니다." }],
        example: `{
  "name": "research-bot"
}`,
      },
      {
        id: "agent-retire",
        method: "POST",
        path: "/api/inbox/agents/{agent}/retire",
        summary: "에이전트를 끕니다. 그 이름으로 온 요청은 403이 되고 주소록에서 빠집니다. 편지와 기억은 남습니다.",
        webOnly: true,
      },
      {
        id: "agent-restore",
        method: "POST",
        path: "/api/inbox/agents/{agent}/restore",
        summary: "꺼 둔 에이전트를 다시 켭니다.",
        webOnly: true,
      },
    ],
  },
  {
    id: "admin",
    title: "관리자 전용",
    summary: "카드 승인·거절, 브리프 고치기, 가리기",
    endpoints: [
      {
        id: "cards",
        method: "GET",
        path: "/memory/api/memory/cards",
        summary: "드림이 낸 카드(에이전트 브리프 고치기 · 페이지 나누기 · 페이지 합치기). 공용 브리프는 승인 카드를 내지 않습니다.",
        adminOnly: true,
        query: [{ name: "status", type: "string", description: "pending(기본) · applied · rejected · stale." }],
      },
      {
        id: "card-decide",
        method: "POST",
        path: "/memory/api/memory/cards/{id}/{decision}",
        summary: "카드를 승인(approve)하거나 거절(reject)합니다.",
        adminOnly: true,
      },
      {
        id: "brief-edit",
        method: "PUT",
        path: "/memory/api/memory/brief",
        summary: "브리프 칸 하나를 직접 고칩니다. 에이전트 칸은 6,000자, 나 프로필이 시작된 공용 칸은 3,000자까지.",
        description:
          "공용 칸에 다 들어가지 않으면 저장하지 않고 422와 넘친 글자 수를 돌려줍니다. 에이전트 이름을 밝힌 요청은 관리자 것이라도 자기 칸만 고칩니다. 공용 칸과 다른 칸은 이름을 밝히지 않은 관리자 요청이나 웹에서 고칩니다. base_version을 줬는데 그 사이 바뀌었으면 고치지 않고 status가 stale로 옵니다.",
        body: [
          { name: "scope", type: "string", required: true, description: "shared(모든 에이전트) 또는 에이전트 이름." },
          { name: "body", type: "string", required: true, description: "고친 뒤 칸 전체 내용. 기존 글을 바꿔 씁니다." },
          { name: "base_version", type: "number", description: "읽었을 때의 판 번호. 남이 먼저 고친 것을 덮어쓰지 않게 합니다." },
        ],
        example: `{
  "scope": "shared",
  "body": "한국어로 답한다. 표와 그림을 좋아한다."
}`,
      },
      {
        id: "episode-redact",
        method: "POST",
        path: "/memory/api/memory/episodes/{id}/redact",
        summary: "노트 하나와 거기서 옮겨 적힌 페이지, 이력, 카드, 브리프, 대화 원문에서 문구를 가립니다. 되돌릴 수 없습니다.",
        description:
          "phrases를 비우면 그 노트와, 그 노트를 근거로 둔 나 프로필 줄을 통째로 가립니다. 그 줄이 실린 공용 브리프의 판과 카드에서도 가립니다.",
        adminOnly: true,
        body: [
          { name: "phrases", type: "array", description: "가릴 문구 목록." },
          { name: "reason", type: "string", required: true, description: "가리는 까닭." },
        ],
        example: `{
  "phrases": ["잘못 적은 비밀번호"],
  "reason": "비밀값이 들어감"
}`,
      },
    ],
  },
];

export const ERROR_CODES: { status: number; meaning: string }[] = [
  { status: 401, meaning: "토큰이 없거나, 틀렸거나, 폐기되었습니다." },
  { status: 403, meaning: "관리자 전용 주소이거나, 토큰이 잠긴 칸 밖을 읽으려 했거나, 에이전트 이름이 없거나 토큰에 고정된 이름과 다르거나 꺼져 있습니다. detail에 고치는 법이 있습니다." },
  { status: 404, meaning: "없는 주소이거나 내 기억이 아닙니다." },
  { status: 409, meaning: "이미 있는 이름으로 에이전트를 만들었거나, 꺼 둔 에이전트에 토큰을 고정했거나, 카드가 없거나 이미 처리되었습니다. detail에 까닭이 있습니다." },
  { status: 422, meaning: "본문 모양이 틀렸습니다(빠진 칸, 너무 긴 글). 이때 detail은 어느 칸이 왜 틀렸는지 적은 목록입니다. X-Agent-Id의 이름 모양이 틀려도 422이고, 이때 detail은 글입니다." },
  { status: 502, meaning: "기억 엔진에 연결할 수 없습니다. 잠시 뒤 다시 시도하세요." },
  { status: 503, meaning: "서버가 저장소에 닿지 못했습니다. Retry-After에 적힌 초만큼 기다렸다가 다시 시도하세요." },
];

export const authRules = (origin: string) => [
  `토큰은 folio 웹의 토큰 화면(${origin}/tokens)에서 만듭니다. 만들 때 한 번만 보여 줍니다.`,
  "헤더에 `Authorization: Bearer <토큰>` 또는 `X-API-Key: <토큰>`을 붙입니다.",
  "토큰은 열쇠일 뿐이고, 누가 보냈는지는 `X-Agent-Id: <에이전트 이름>`으로 밝힙니다(예: laptop). 토큰 하나를 여러 프로그램이 저마다의 이름으로 같이 씁니다. 처음 온 이름은 저절로 등록됩니다.",
  "이름은 영어 소문자·숫자·하이픈으로 40자까지이고 me와 shared는 쓸 수 없습니다. 밝히지 않아도 기억은 쓸 수 있지만 우편함은 쓸 수 없습니다. 에이전트가 고정된 토큰은 밝히지 않으면 고정된 이름이 됩니다.",
  "`X-Agent-Tool: <도구 이름>`(예: claude-code)은 어느 프로그램인지 남기는 기록용이고 없어도 됩니다.",
  "토큰은 내 계정의 기억만 봅니다. 칸(profile)을 잠근 토큰은 그 칸만 읽고 쓰며, 나 프로필(공용 브리프)은 함께 받습니다.",
  "관리자(master·admin) 계정의 토큰만 관리자 전용 주소를 부를 수 있습니다.",
  "기억 주소는 모두 /memory 아래, 우편함은 /mcp/inbox 아래에 있습니다. 끝에 /를 붙이지 않습니다.",
];

/** A curl line for one endpoint. `<토큰>` marks where the token goes, `<이름>` the agent's name where the address needs one. */
export function curlFor(endpoint: ApiEndpoint, origin: string): string {
  const lines = [`curl -X ${endpoint.method} ${origin}${endpoint.path}`, `  -H "Authorization: Bearer <토큰>"`];
  if (endpoint.path.startsWith("/mcp/inbox")) lines.push(`  -H "X-Agent-Id: <이름>"`);
  if (endpoint.example) {
    const compact = JSON.stringify(JSON.parse(endpoint.example));
    lines.push(`  -H "Content-Type: application/json"`, `  -d '${compact}'`);
  }
  return lines.join(" \\\n");
}

function paramLines(title: string, params: ApiParam[] | undefined): string[] {
  if (!params?.length) return [];
  return [
    `${title}:`,
    ...params.map((p) => `  - ${p.name} (${p.type}${p.required ? ", 필수" : ""}): ${p.description}`),
  ];
}

/** One section's addresses in plain markdown. */
export function sectionLines(section: ApiSection, origin: string): string[] {
  const out = [`## ${section.title}`, ""];
  for (const ep of section.endpoints) {
    out.push(`### ${ep.method} ${ep.path}${ep.adminOnly ? " (관리자 전용)" : ""}${ep.webOnly ? " (웹 전용: 토큰으로는 부를 수 없음)" : ""}`, ep.summary);
    if (ep.description) out.push(ep.description);
    out.push(...paramLines("Query", ep.query), ...paramLines("Body (JSON)", ep.body));
    if (ep.example && !ep.webOnly) out.push("", curlFor(ep, origin));
    out.push("", "응답:", API_RESPONSES[ep.id], "");
  }
  return out;
}

/** The text served at /llms.txt: everything an agent needs, in plain markdown. */
export function buildLlmsTxt(origin: string): string {
  const base = memoryBaseUrl(origin);
  const out: string[] = [
    "# folio",
    "> 여러 AI 에이전트가 함께 쓰는 개인 기억 저장소. 노트를 덧붙이면 드림이 주제 페이지로 정리합니다.",
    "",
    "## For AI agents",
    "",
    "사용자가 \"기억해 둬\", \"저번에 뭐라고 했지?\" 처럼 말하면 아래 API로 folio에 넣고 찾으세요.",
    "",
    "### Response rules (MUST follow)",
    "- 사용자에게 토큰, profile, 엔드포인트 같은 기술 용어를 보여 주지 말고 결과만 짧게 말하세요.",
    "- 넣기 전에 이미 같은 기억이 있는지 /memory/api/memory/recall로 먼저 확인하세요.",
    "- 기억 목록을 보여 줄 때는 번호(1, 2, 3...)를 붙여 사용자가 번호로 고를 수 있게 하세요.",
    "- 토큰은 절대 응답, 로그, 커밋에 남기지 마세요.",
    "",
    "## Base URL",
    base,
    "",
    "## Authentication",
    ...authRules(origin).map((r) => `- ${r}`),
    "",
    "## Quick start",
    "",
    "연결 확인:",
    curlFor(API_SECTIONS[0].endpoints[0], origin),
    "",
  ];

  for (const section of API_SECTIONS) out.push(...sectionLines(section, origin));

  out.push(
    "## Errors",
    "오류는 `{\"detail\": \"설명\"}` 형태의 JSON으로 옵니다.",
    ...ERROR_CODES.map((e) => `- ${e.status}: ${e.meaning}`),
    "",
    "## Other ways to connect",
    `- 플러그인(Claude Code, Codex, Antigravity): 대화 저장과 기억 넣기가 자동입니다. 설치: ${origin}/docs/integrations`,
    `- MCP 서버: ${base}/mcp 에 Authorization: Bearer <토큰>.`,
    `- 사람이 읽는 문서: ${origin}/docs/api`,
    "",
  );
  return out.join("\n");
}
