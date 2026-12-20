-- folio 드림: 토큰 권한, 모은 세션 기록 목록, 분석 실행 기록, 제안 카드.
-- 추가만 하는 변경이다 (expand). 옛 코드는 새 열과 새 표를 보지 않으므로 그대로 동작한다.
-- 새 코드를 배포하기 전에 먼저 실행한다.
begin;

-- 토큰 권한. 기존 토큰은 기억(memory)만 갖고, 업로드 권한은 자동으로 얻지 않는다.
alter table public.api_tokens
  add column scopes text[] not null default '{memory}'
  constraint api_tokens_scopes_check
    check (cardinality(scopes) >= 1 and scopes <@ array['memory', 'sessions:write']);

-- 서버에 저장한 세션 기록 조각 한 개가 한 줄. 내용은 파일(/data/sessions)에 있다.
create table public.session_chunks (
  id uuid primary key default gen_random_uuid(),
  account_id uuid not null references public.accounts(id) on delete cascade,
  device text not null check (device ~ '^[A-Za-z0-9-]{1,64}$'),
  session_id text not null check (session_id ~ '^[A-Za-z0-9-]{1,64}$'),
  parent_session_id text,
  generation integer not null check (generation >= 0),
  start_offset bigint not null check (start_offset >= 0),
  end_offset bigint not null,
  sha256 text not null,
  size bigint not null,
  lines integer not null,
  repo text,
  first_at timestamptz,
  last_at timestamptz,
  redacted_on_server boolean not null default false,
  superseded_at timestamptz,
  received_at timestamptz not null default now(),
  check (end_offset > start_offset),
  unique (account_id, device, session_id, generation, start_offset)
);
create index session_chunks_account_received_idx
  on public.session_chunks (account_id, received_at);
create index session_chunks_received_idx on public.session_chunks (received_at);
alter table public.session_chunks enable row level security;

-- 분석 한 번이 한 줄. 예약 실행은 주마다 계정당 한 번(실패한 것은 세지 않아 다시 돌릴 수 있다),
-- 동시에 도는 실행은 계정당 하나.
create table public.dream_runs (
  id uuid primary key default gen_random_uuid(),
  account_id uuid not null references public.accounts(id) on delete cascade,
  triggered_by text not null check (triggered_by in ('schedule', 'manual')),
  status text not null default 'running'
    check (status in ('running', 'done', 'failed', 'skipped')),
  window_start timestamptz not null,
  window_end timestamptz not null,
  started_at timestamptz not null default now(),
  finished_at timestamptz,
  sessions_read integer not null default 0,
  cards_created integer not null default 0,
  input_tokens bigint not null default 0,
  output_tokens bigint not null default 0,
  summary text,
  error text,
  check (window_end > window_start)
);
create unique index dream_runs_one_scheduled_per_window
  on public.dream_runs (account_id, window_end)
  where triggered_by = 'schedule' and status <> 'failed';
create unique index dream_runs_one_running
  on public.dream_runs (account_id) where status = 'running';
create index dream_runs_account_started_idx on public.dream_runs (account_id, started_at desc);
alter table public.dream_runs enable row level security;

-- 제안 카드. 사람이 웹에서 승인해야만 반영된다.
create table public.dream_cards (
  id uuid primary key default gen_random_uuid(),
  account_id uuid not null references public.accounts(id) on delete cascade,
  run_id uuid not null references public.dream_runs(id) on delete cascade,
  kind text not null check (kind in (
    'memory_add', 'memory_update', 'memory_delete',
    'harness_rule', 'harness_hook', 'harness_skill', 'harness_agent')),
  title text not null,
  reason text not null,
  payload jsonb not null,
  evidence jsonb not null default '[]',
  status text not null default 'pending'
    check (status in ('pending', 'approved', 'applied', 'rejected')),
  created_at timestamptz not null default now(),
  decided_at timestamptz
);
create index dream_cards_account_status_idx
  on public.dream_cards (account_id, status, created_at desc);
alter table public.dream_cards enable row level security;

-- 아래 함수들은 folio-api(service_role)만 부른다.
create function public.session_bytes_since(p_account uuid, p_since timestamptz)
returns bigint
language sql stable set search_path = '' as $$
  select coalesce(sum(c.size), 0)::bigint
  from public.session_chunks c
  where c.account_id = p_account and c.received_at >= p_since;
$$;

create function public.session_overview(p_account uuid)
returns table (
  device text, sessions bigint, chunks bigint, bytes bigint,
  first_at timestamptz, last_at timestamptz, last_received_at timestamptz
)
language sql stable set search_path = '' as $$
  select c.device, count(distinct c.session_id), count(*),
         coalesce(sum(c.size), 0)::bigint, min(c.first_at), max(c.last_at), max(c.received_at)
  from public.session_chunks c
  where c.account_id = p_account and c.superseded_at is null
  group by c.device
  order by max(c.received_at) desc;
$$;

revoke all on function public.session_bytes_since(uuid, timestamptz) from public, anon, authenticated;
revoke all on function public.session_overview(uuid) from public, anon, authenticated;
grant execute on function public.session_bytes_since(uuid, timestamptz) to service_role;
grant execute on function public.session_overview(uuid) to service_role;

commit;
