-- 예약 작업: 정해진 때에 도는 작업의 실행 기록, 작업별 상태, 컴퓨터별 상태.
-- 어떤 작업이 있는지는 표가 아니라 코드(api/folio_server/jobs.py)가 정한다.
-- folio-api 만 secret 키로 읽고 쓴다. RLS 를 켜고 허용 규칙을 두지 않는다.
-- 추가만 하는 변경이다 (expand). 새 코드를 배포하기 전에 먼저 실행한다.
begin;

-- 토큰 권한에 "작업 보고"를 더한다. 이 권한만 가진 토큰은 기억을 읽거나 쓸 수 없다.
alter table public.api_tokens drop constraint api_tokens_scopes_check;
alter table public.api_tokens add constraint api_tokens_scopes_check
  check (cardinality(scopes) >= 1
         and scopes <@ array['memory', 'sessions:write', 'jobs:report']);

-- 실행 한 번이 한 줄. 돌아야 할 때 안 돈 것도 한 줄(missed)로 남긴다.
create table public.job_runs (
  id uuid primary key default gen_random_uuid(),
  job text not null check (job ~ '^[a-z0-9][a-z0-9-]{0,39}$'),
  status text not null default 'running'
    check (status in ('running', 'ok', 'failed', 'missed')),
  -- 이 줄이 맡은 예정 시각. 예정 밖의 실행(늦은 실행, 같은 예정의 두 번째 실행)은 null.
  scheduled_for timestamptz,
  started_at timestamptz not null default now(),
  finished_at timestamptz,
  host text check (char_length(host) <= 64),
  attempts integer not null default 1 check (attempts between 1 and 20),
  exit_code integer,
  summary text check (char_length(summary) <= 500),
  error text check (char_length(error) <= 2000),
  check (status <> 'missed' or scheduled_for is not null)
);
-- 예정 시각 하나에 살아 있는 줄은 하나뿐이다. 실패한 줄은 세지 않아, 같은 예정을 다시 돌릴 수 있다.
create unique index job_runs_one_per_slot
  on public.job_runs (job, scheduled_for) where status <> 'failed';
create index job_runs_job_started_idx on public.job_runs (job, started_at desc);
create index job_runs_started_idx on public.job_runs (started_at);
alter table public.job_runs enable row level security;

-- 작업마다 한 줄: 지금 상태와, 그 상태를 메일로 알렸는지.
create table public.job_states (
  job text primary key check (job ~ '^[a-z0-9][a-z0-9-]{0,39}$'),
  state text not null default 'ok' check (state in ('ok', 'failed', 'missed', 'stuck')),
  state_since timestamptz not null default now(),
  notified_state text not null default 'ok'
    check (notified_state in ('ok', 'failed', 'missed', 'stuck')),
  detail text check (char_length(detail) <= 2500),
  -- 마감(예정 시각 + 여유 시간)이 이때까지인 예정은 판단을 마쳤다.
  judged_until timestamptz not null default now()
);
alter table public.job_states enable row level security;

-- 작업이 도는 컴퓨터마다 한 줄: 마지막으로 연락 온 때와 설치된 것.
create table public.job_hosts (
  host text primary key check (host ~ '^[a-z0-9][a-z0-9-]{0,39}$'),
  -- 처음 연락 온 때. 그 전의 예정 시각은 이 컴퓨터에 약속된 적이 없으므로 판단하지 않는다.
  first_seen_at timestamptz,
  last_seen_at timestamptz,
  -- 지금 돌고 있는데 시작을 알리지 못한 작업들. 끝났다는 소식이 올 때까지 판단을 미룬다.
  busy text[] not null default '{}' check (cardinality(busy) <= 50),
  version integer,
  manifest text check (char_length(manifest) <= 64),
  state text not null default 'ok' check (state in ('ok', 'lost')),
  state_since timestamptz not null default now(),
  notified_state text not null default 'ok' check (notified_state in ('ok', 'lost')),
  detail text check (char_length(detail) <= 2500)
);
alter table public.job_hosts enable row level security;

commit;
