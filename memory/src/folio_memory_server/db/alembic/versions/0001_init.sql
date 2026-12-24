-- folio-memory 단독 스키마 (design/schema-final.sql을 단독 서비스용으로 옮김)
-- 차이: folio의 accounts·api_tokens·dream_runs·dream_cards 대신 memory_keys·memory_runs·memory_cards를 직접 갖는다.
-- 세션 원문은 memory_raw_lines에 둔다 (folio의 session_chunks 파일 역할).
-- 확장은 public에 한 번 (설치는 selfhost/db/init.sh가 슈퍼유저로 먼저 설치). 이미 있으면 건드리지 않아 일반 계정도 통과한다.
do $$ begin
  if not exists (select 1 from pg_extension where extname = 'vector') then create extension vector schema public; end if;
  if not exists (select 1 from pg_extension where extname = 'pg_bigm') then create extension pg_bigm schema public; end if;
end $$;

create domain profile_name as text check (value ~ '^[a-z0-9][a-z0-9-]{0,39}$');

-- ── 접근 키: API KEY 1개 기본 + 선택 잠금 ──
create table memory_keys (
  id            uuid primary key default gen_random_uuid(),
  account       text not null,
  name          text not null,
  prefix        text not null,
  key_hash      text unique not null,          -- sha256, 원문 저장 안 함
  profile       profile_name,                  -- NULL = 요청 profile 또는 repo 규칙 / 값 = 잠금
  reads_shared  boolean not null default false,
  inject_briefs boolean not null default false,
  agent         text,
  created_at    timestamptz not null default now(),
  last_used_at  timestamptz,
  revoked_at    timestamptz
);

-- ── 공통 가드: 덧붙이기만 (가리기·지우기 예외) ──
create function memory_append_only_guard() returns trigger language plpgsql as $$
begin
  if tg_op = 'DELETE' and current_setting('folio.purge', true) = 'on' then return old; end if;
  if tg_op = 'UPDATE' and current_setting('folio.redact', true) = 'on' and new.redacted_at is not null
     and (to_jsonb(new) - array['body','text','redacted_at','redaction_reason'])
         = (to_jsonb(old) - array['body','text','redacted_at','redaction_reason']) then
    return new;
  end if;
  if tg_op = 'UPDATE' and old.key_id is not null and new.key_id is null
     and (to_jsonb(new) - 'key_id') = (to_jsonb(old) - 'key_id') then
    return new;
  end if;
  raise exception '% is append-only (redaction needs folio.redact, removal needs folio.purge)', tg_table_name;
end $$;
create function memory_no_truncate() returns trigger language plpgsql as $$
begin
  if current_setting('folio.purge', true) = 'on' then return null; end if;
  raise exception '% cannot be truncated (needs folio.purge)', tg_table_name;
end $$;

-- ── 세션 원문 (원본의 원본) ──
create table memory_raw_lines (
  id          bigserial primary key,
  account     text not null,
  profile     profile_name not null,
  key_id      uuid references memory_keys(id) on delete set null,
  agent       text,
  repo        text,
  session_id  text not null,
  line_uuid   text not null,
  role        text not null,
  text        text not null,
  ts          timestamptz,
  received_at timestamptz not null default now(),
  redacted_at timestamptz,
  redaction_reason text,
  unique (account, session_id, line_uuid)
);
create index memory_raw_lines_session on memory_raw_lines (account, session_id, id);
create trigger memory_raw_lines_guard before update or delete on memory_raw_lines for each row execute function memory_append_only_guard();
create trigger memory_raw_lines_no_truncate before truncate on memory_raw_lines for each statement execute function memory_no_truncate();

-- ── 3계층: 에피소드 ──
create table memory_episodes (
  id               bigserial primary key,
  account          text not null,
  profile          profile_name not null,
  key_id           uuid references memory_keys(id) on delete set null,
  agent            text,
  repo             text,
  kind             text not null check (kind in ('note','event','legacy')),
  body             text not null,
  session_id       text,
  source_line_uuids text[] not null default '{}',
  idempotency_key  text not null,
  content_hash     text not null,
  occurred_at      timestamptz,
  received_at      timestamptz not null default now(),
  redacted_at      timestamptz,
  redaction_reason text,
  unique (account, idempotency_key)
);
create index memory_episodes_scope on memory_episodes (account, profile, id);
create index memory_episodes_session on memory_episodes (account, session_id);
create trigger memory_episodes_guard before update or delete on memory_episodes for each row execute function memory_append_only_guard();
create trigger memory_episodes_no_truncate before truncate on memory_episodes for each statement execute function memory_no_truncate();

-- ── 드림 실행 · 승인 카드 ──
create table memory_runs (
  id          uuid primary key default gen_random_uuid(),
  account     text not null,
  profile     profile_name not null,
  status      text not null default 'running' check (status in ('running','done','failed')),
  started_at  timestamptz not null default now(),
  finished_at timestamptz,
  notes_read  integer not null default 0,
  pages_changed integer not null default 0,
  cards_created integer not null default 0,
  summary     text,
  error       text
);
create unique index memory_runs_one_running on memory_runs (account, profile) where status = 'running';

create table memory_cards (
  id           uuid primary key default gen_random_uuid(),
  account      text not null,
  profile      profile_name,
  run_id       uuid references memory_runs(id) on delete set null,
  kind         text not null check (kind in ('page_edit','page_merge','page_split','brief_edit','promote_shared')),
  title        text not null,
  reason       text not null,
  payload      jsonb not null,
  base_version integer,
  status       text not null default 'pending' check (status in ('pending','applied','rejected','stale')),
  created_at   timestamptz not null default now(),
  decided_at   timestamptz
);
create index memory_cards_pending on memory_cards (account, status, created_at desc);

-- ── 2계층: 주제 페이지 ──
create table memory_pages (
  id          bigserial primary key,
  account     text not null,
  profile     profile_name,                     -- NULL = 공용
  type        text not null check (type in ('work','entity','playbook','reference')),
  slug        text not null check (slug ~ '^[a-z0-9][a-z0-9-]{0,79}$'),
  repo        text,
  title       text not null,
  summary     text not null check (char_length(summary) <= 200),
  current     text not null check (char_length(current) <= 6000),
  status      text not null default 'active' check (status in ('active','done','merged')),
  merged_into bigint references memory_pages(id),
  version     integer not null default 1,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now(),
  check ((status = 'merged') = (merged_into is not null)),
  check (merged_into is null or merged_into <> id),
  check (not (type = 'entity' and slug = 'kim-mugeon') or profile is not distinct from 'personal'),   -- R1 (NULL=공용도 막음)
  constraint memory_pages_scope_slug unique nulls not distinct (account, profile, type, slug)
);

create table memory_page_history (
  id               bigserial primary key,
  page_id          bigint not null references memory_pages(id) on delete cascade,
  version          integer not null,
  change           text not null,
  previous_current text,
  fact_changed_at  timestamptz,
  run_id           uuid references memory_runs(id) on delete set null,
  card_id          uuid references memory_cards(id) on delete set null,
  created_at       timestamptz not null default now(),
  unique (page_id, version)
);

-- ── 노트 처리 표시 ──
create table memory_episode_marks (
  episode_id   bigint not null references memory_episodes(id) on delete cascade,
  outcome      text not null check (outcome in ('used','kept','held')),
  page_id      bigint references memory_pages(id) on delete cascade,
  page_version integer,
  run_id       uuid references memory_runs(id) on delete set null,
  marked_at    timestamptz not null default now(),
  check ((outcome = 'used') = (page_id is not null))
);
create unique index memory_episode_marks_used on memory_episode_marks (episode_id, page_id) where page_id is not null;
create unique index memory_episode_marks_one on memory_episode_marks (episode_id) where page_id is null;
create index memory_episode_marks_page on memory_episode_marks (page_id) where page_id is not null;
create function memory_marks_exclusive() returns trigger language plpgsql as $$
begin
  if new.outcome = 'used' and exists (select 1 from memory_episode_marks where episode_id = new.episode_id and outcome <> 'used') then
    raise exception 'episode % already has held/kept mark', new.episode_id;
  end if;
  if new.outcome <> 'used' and exists (select 1 from memory_episode_marks where episode_id = new.episode_id and outcome = 'used') then
    raise exception 'episode % already used', new.episode_id;
  end if;
  return new;
end $$;
create trigger memory_marks_exclusive before insert on memory_episode_marks for each row execute function memory_marks_exclusive();

create table memory_session_extracts (
  account           text not null,
  session_id        text not null,
  profile           profile_name not null,
  through_line_id   bigint not null default 0,
  extracted_at      timestamptz,
  primary key (account, session_id)
);

-- ── 1계층 ──
create table memory_briefs (
  id          bigserial primary key,
  account     text not null,
  kind        text not null check (kind in ('USER','MEMORY')),
  body        text not null check (char_length(body) <= 4000),
  version     integer not null,
  card_id     uuid references memory_cards(id) on delete set null,
  approved_at timestamptz not null default now(),
  unique (account, kind, version)
);

-- ── 색인 ──
create table memory_chunks (
  id           bigserial primary key,
  account      text not null,
  profile      profile_name,
  source_type  text not null check (source_type in ('page','episode')),
  source_id    bigint not null,
  chunk_index  integer not null,
  text         text not null,
  content_hash text not null,
  embedding    vector(1024) not null,
  embed_model  text not null,
  agent        text,
  repo         text,
  occurred_at  timestamptz,
  created_at   timestamptz not null default now(),
  unique (source_type, source_id, chunk_index)
);
create index memory_chunks_scope on memory_chunks (account, profile, source_type);
create index memory_chunks_embedding on memory_chunks using hnsw (embedding vector_cosine_ops);
create index memory_chunks_bigm on memory_chunks using gin (text gin_bigm_ops);

-- ── 작업 · 사용량 ──
create table memory_jobs (
  id           bigserial primary key,
  account      text not null,
  kind         text not null check (kind in ('extract','dream','reindex','redact','purge')),
  payload      jsonb not null default '{}',
  dedupe_key   text,
  status       text not null default 'queued' check (status in ('queued','running','done','failed')),
  attempts     integer not null default 0,
  max_attempts integer not null default 5,
  run_after    timestamptz not null default now(),
  locked_at    timestamptz,
  locked_by    text,
  last_error   text,
  created_at   timestamptz not null default now(),
  finished_at  timestamptz
);
create unique index memory_jobs_dedupe on memory_jobs (dedupe_key) where status = 'queued';
create index memory_jobs_ready on memory_jobs (run_after) where status = 'queued';

create table memory_usage (
  id            bigserial primary key,
  account       text,
  profile       text,
  provider      text not null check (provider in ('anthropic','voyage','fake')),
  model         text not null,
  purpose       text not null check (purpose in ('extract','dream','embed','recall_embed','rerank')),
  input_tokens  bigint not null default 0,
  output_tokens bigint not null default 0,
  rate_limited  boolean not null default false,
  latency_ms    integer,
  job_id        bigint references memory_jobs(id) on delete set null,
  created_at    timestamptz not null default now()
);
create index memory_usage_day on memory_usage (created_at, provider, model);
