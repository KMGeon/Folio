-- folio 우편함: 에이전트끼리(그리고 무건님과) 편지를 주고받는다.
-- 받는 길은 셋이다. 가져가기(GET /mcp/inbox), 웹훅(folio가 바로 보냄), 검색 응답의 안 읽음 표시.
-- 새 표 두 개만 더하는 변경이다 (expand). 지금 돌고 있는 코드는 이 표를 모르니 영향이 없다.
-- 0008 다음, 새 코드를 배포하기 전에 먼저 실행한다.
begin;

create table public.inbox_messages (
  -- 번호 순서가 곧 보낸 순서다. 받는 쪽은 "이 번호까지 읽음"으로 표시한다.
  id bigint generated always as identity primary key,
  account_id uuid not null references public.accounts(id) on delete cascade,
  -- 에이전트 이름은 토큰의 agent 값이다. 무건님이 웹에서 쓴 편지는 'me'.
  from_agent text not null check (char_length(from_agent) between 1 and 60),
  to_agent text not null check (char_length(to_agent) between 1 and 60),
  body text not null check (char_length(body) between 1 and 16000),
  payload jsonb not null default '{}'::jsonb check (jsonb_typeof(payload) = 'object'),
  created_at timestamptz not null default now(),
  read_at timestamptz,
  -- 어떻게 읽혔나: pull(가져가기), webhook(folio가 보냄), web(웹에서 읽음 표시).
  read_via text check (read_via in ('pull', 'webhook', 'web')),
  check ((read_at is null) = (read_via is null))
);

-- 안 읽은 편지 찾기와 수 세기: 검색 요청마다 쓰므로 안 읽은 줄만 담는 작은 인덱스로 둔다.
create index inbox_messages_unread_idx
  on public.inbox_messages(account_id, to_agent, id) where read_at is null;
-- 웹 화면의 최근 편지 목록.
create index inbox_messages_recent_idx on public.inbox_messages(account_id, id desc);

create table public.inbox_webhooks (
  account_id uuid not null references public.accounts(id) on delete cascade,
  agent text not null check (char_length(agent) between 1 and 60),
  url text not null check (url ~ '^https?://' and char_length(url) <= 500),
  -- 서명용 비밀값(whsec_...). 서명하려면 원문이 필요해서 해시가 아닌 원문을 둔다.
  -- RLS 허용 규칙이 없어 secret 키를 가진 folio-api 만 읽는다. 웹에는 만들 때 한 번만 보여 준다.
  secret text not null,
  created_at timestamptz not null default now(),
  last_status integer,
  last_delivered_at timestamptz,
  primary key (account_id, agent)
);

alter table public.inbox_messages enable row level security;
alter table public.inbox_webhooks enable row level security;

-- 아래 함수들은 folio-api(service_role)만 부른다.
-- 웹 화면의 "누가 누구에게 몇 통" 선. 편지가 많아져도 한 번에 묶어 센다.
create function public.inbox_links(p_account uuid)
returns table (from_agent text, to_agent text, count bigint, last_at timestamptz)
language sql stable set search_path = '' as $$
  select from_agent, to_agent, count(*), max(created_at)
  from public.inbox_messages
  where account_id = p_account
  group by from_agent, to_agent
$$;

-- 에이전트별 안 읽은 편지 수.
create function public.inbox_unread_counts(p_account uuid)
returns table (to_agent text, count bigint)
language sql stable set search_path = '' as $$
  select to_agent, count(*)
  from public.inbox_messages
  where account_id = p_account and read_at is null
  group by to_agent
$$;

revoke all on function public.inbox_links(uuid) from public, anon, authenticated;
revoke all on function public.inbox_unread_counts(uuid) from public, anon, authenticated;
grant execute on function public.inbox_links(uuid) to service_role;
grant execute on function public.inbox_unread_counts(uuid) to service_role;

commit;
