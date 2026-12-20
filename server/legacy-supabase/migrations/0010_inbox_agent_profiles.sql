-- folio 우편함 주소록: 에이전트마다 "무슨 일을 하는지" 한 줄 소개와 편지를 받는 방식.
-- 에이전트는 시작할 때 GET /mcp/inbox/agents 로 주소록을 받아, 누구에게 무엇을 맡길지 고른다.
-- 새 표 하나와 함수 하나만 더하는 변경이다 (expand). 0009 다음, 새 코드를 배포하기 전에 먼저 실행한다.
begin;

create table public.inbox_agent_profiles (
  account_id uuid not null references public.accounts(id) on delete cascade,
  -- 토큰의 agent 값, 또는 무건님 'me'.
  agent text not null check (char_length(agent) between 1 and 60),
  -- 한 줄 소개: 이 에이전트에게 무엇을 맡기면 되는지.
  role text not null default '' check (char_length(role) <= 300),
  -- 에이전트가 스스로 밝힌 받는 방식. 웹훅이 걸려 있으면 그쪽이 먼저다.
  receives text check (receives in ('pull', 'search')),
  updated_at timestamptz not null default now(),
  -- 누가 고쳤나: 'me'(웹) 또는 에이전트 자신.
  updated_by text not null check (char_length(updated_by) between 1 and 60),
  primary key (account_id, agent)
);

alter table public.inbox_agent_profiles enable row level security;

-- 에이전트마다 마지막으로 편지를 읽은 방법(pull/webhook/web). 소개에 받는 방식이 없을 때 짐작에 쓴다.
create function public.inbox_last_read_via(p_account uuid)
returns table (to_agent text, read_via text)
language sql stable set search_path = '' as $$
  select distinct on (to_agent) to_agent, read_via
  from public.inbox_messages
  where account_id = p_account and read_at is not null
  order by to_agent, read_at desc
$$;

revoke all on function public.inbox_last_read_via(uuid) from public, anon, authenticated;
grant execute on function public.inbox_last_read_via(uuid) to service_role;

commit;
