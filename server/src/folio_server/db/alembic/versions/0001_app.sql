-- schema app: server 전용 표. 옛 Supabase 표(legacy-supabase/migrations 0001·0002·0005·0006·0007·0009·0010)를 옮겼다.
-- 드림·세션 조각 표(0003·0004·0008·0011)는 옮기지 않는다. RLS 대신 DB 계정(folio_server)과 GRANT로 막는다.

-- ── 계정 ──
create table app.accounts (
  id uuid primary key default gen_random_uuid(),
  -- 하이픈 금지: memory 계정 문자열 규칙이 "handle" 또는 "handle-..." 이라 접두어 충돌을 막는다.
  handle text unique not null check (handle ~ '^[a-z0-9]{2,32}$'),
  role text not null default 'member' check (role in ('master', 'admin', 'member')),
  google_sub text unique check (char_length(google_sub) between 1 and 255),
  email text check (char_length(email) <= 320),
  memory_account text not null check (char_length(memory_account) between 1 and 64),
  legacy_auth_user_id uuid unique,
  created_at timestamptz not null default now()
);
-- 마스터는 한 명뿐이다.
create unique index accounts_single_master on app.accounts ((role)) where role = 'master';
create index accounts_email_idx on app.accounts (lower(email));

-- ── API 토큰 (sha256 해시만, 옛 해시 그대로) ──
create table app.api_tokens (
  id uuid primary key default gen_random_uuid(),
  account_id uuid not null references app.accounts(id) on delete cascade,
  name text not null check (char_length(name) between 1 and 60),
  agent text check (char_length(agent) <= 60),
  prefix text not null,
  token_hash text unique not null,
  -- sessions:write 는 옛 토큰에만 남아 있고 아무 권한도 주지 않는다.
  scopes text[] not null default '{memory}'
    check (cardinality(scopes) >= 1 and scopes <@ array['memory', 'sessions:write', 'jobs:report']),
  profile text check (profile ~ '^[a-z0-9][a-z0-9-]{0,39}$'),
  reads_shared boolean not null default true,
  inject_briefs boolean not null default true,
  created_at timestamptz not null default now(),
  last_used_at timestamptz,
  revoked_at timestamptz
);
create index api_tokens_account_id_idx on app.api_tokens(account_id);

-- ── 로그인 ──
create table app.login_sessions (
  token_hash text primary key,
  account_id uuid not null references app.accounts(id) on delete cascade,
  created_at timestamptz not null default now(),
  expires_at timestamptz not null,
  last_seen_at timestamptz not null default now()
);
create index login_sessions_account_id_idx on app.login_sessions(account_id);
create index login_sessions_expires_idx on app.login_sessions(expires_at);

create table app.login_states (
  state_hash text primary key,
  verifier text not null,
  nonce text not null,
  next_path text not null check (char_length(next_path) <= 500),
  created_at timestamptz not null default now(),
  expires_at timestamptz not null
);

-- ── 서재 ──
create table app.library_docs (
  id uuid primary key default gen_random_uuid(),
  account_id uuid not null references app.accounts(id) on delete cascade,
  title text not null check (char_length(title) between 1 and 120),
  kind text not null constraint library_docs_kind_check check (kind in ('skill', 'principle', 'guide', 'note', 'book')),
  summary text not null default '' check (char_length(summary) <= 300),
  tags text[] not null default '{}' check (cardinality(tags) <= 12),
  files jsonb not null check (jsonb_typeof(files) = 'array' and jsonb_array_length(files) between 1 and 40),
  author text not null default '' check (char_length(author) <= 120),
  reading_status text check (reading_status in ('todo', 'reading', 'done')),
  finished_on date,
  source_id uuid references app.library_docs(id) on delete set null,
  source_note text not null default '' check (char_length(source_note) <= 200),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint library_docs_reading_status_is_for_books check ((kind = 'book') = (reading_status is not null)),
  constraint library_docs_finished_on_needs_done check (finished_on is null or reading_status = 'done'),
  constraint library_docs_source_is_for_principles check (source_id is null or kind = 'principle')
);
create index library_docs_account_updated_idx on app.library_docs(account_id, updated_at desc);
create index library_docs_source_idx on app.library_docs(source_id) where source_id is not null;

-- ── 예약 작업 ──
create table app.job_runs (
  id uuid primary key default gen_random_uuid(),
  job text not null check (job ~ '^[a-z0-9][a-z0-9-]{0,39}$'),
  status text not null default 'running' check (status in ('running', 'ok', 'failed', 'missed')),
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
create unique index job_runs_one_per_slot on app.job_runs (job, scheduled_for) where status <> 'failed';
create index job_runs_job_started_idx on app.job_runs (job, started_at desc);
create index job_runs_started_idx on app.job_runs (started_at);

create table app.job_states (
  job text primary key check (job ~ '^[a-z0-9][a-z0-9-]{0,39}$'),
  state text not null default 'ok' check (state in ('ok', 'failed', 'missed', 'stuck')),
  state_since timestamptz not null default now(),
  notified_state text not null default 'ok' check (notified_state in ('ok', 'failed', 'missed', 'stuck')),
  detail text check (char_length(detail) <= 2500),
  judged_until timestamptz not null default now()
);

create table app.job_hosts (
  host text primary key check (host ~ '^[a-z0-9][a-z0-9-]{0,39}$'),
  first_seen_at timestamptz,
  last_seen_at timestamptz,
  busy text[] not null default '{}' check (cardinality(busy) <= 50),
  version integer,
  manifest text check (char_length(manifest) <= 64),
  state text not null default 'ok' check (state in ('ok', 'lost')),
  state_since timestamptz not null default now(),
  notified_state text not null default 'ok' check (notified_state in ('ok', 'lost')),
  detail text check (char_length(detail) <= 2500)
);

-- ── 우편함 ──
create table app.inbox_messages (
  -- 옛 번호를 그대로 옮길 수 있게 by default. 옮긴 뒤 순번을 max(id)로 맞춘다.
  id bigint generated by default as identity primary key,
  account_id uuid not null references app.accounts(id) on delete cascade,
  from_agent text not null check (char_length(from_agent) between 1 and 60),
  to_agent text not null check (char_length(to_agent) between 1 and 60),
  body text not null check (char_length(body) between 1 and 16000),
  payload jsonb not null default '{}'::jsonb check (jsonb_typeof(payload) = 'object'),
  created_at timestamptz not null default now(),
  read_at timestamptz,
  read_via text check (read_via in ('pull', 'webhook', 'web')),
  check ((read_at is null) = (read_via is null))
);
create index inbox_messages_unread_idx on app.inbox_messages(account_id, to_agent, id) where read_at is null;
create index inbox_messages_recent_idx on app.inbox_messages(account_id, id desc);

create table app.inbox_webhooks (
  account_id uuid not null references app.accounts(id) on delete cascade,
  agent text not null check (char_length(agent) between 1 and 60),
  url text not null check (url ~ '^https?://' and char_length(url) <= 500),
  -- 서명용 비밀값(whsec_...). 서명하려면 원문이 필요해서 해시가 아닌 원문을 둔다.
  secret text not null,
  created_at timestamptz not null default now(),
  last_status integer,
  last_delivered_at timestamptz,
  primary key (account_id, agent)
);

create table app.inbox_agent_profiles (
  account_id uuid not null references app.accounts(id) on delete cascade,
  agent text not null check (char_length(agent) between 1 and 60),
  role text not null default '' check (char_length(role) <= 300),
  receives text check (receives in ('pull', 'search')),
  updated_at timestamptz not null default now(),
  updated_by text not null check (char_length(updated_by) between 1 and 60),
  primary key (account_id, agent)
);
