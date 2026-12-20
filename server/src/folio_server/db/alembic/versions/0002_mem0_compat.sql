-- mem0 호환 계층(mem0_compat, 없앨 예정)의 표. 옛 mem0 클라이언트가 쓰는 동안만 둔다.

-- 기억 추가 한 번 = 사건 하나. 클라이언트가 GET /v1/event/{id}/ 로 묻는 번호가 실제로 있게 한다.
-- memory가 에피소드를 받아 적은 뒤에만 줄을 만든다 (받지 못하면 추가 요청 자체가 오류로 끝난다).
create table app.mem0_events (
  id uuid primary key default gen_random_uuid(),
  account_id uuid not null references app.accounts(id) on delete cascade,
  token_id uuid references app.api_tokens(id) on delete set null,
  -- memory가 돌려준 것: {"episode_id", "created", "profile"}
  result jsonb not null default '{}'::jsonb check (jsonb_typeof(result) = 'object'),
  created_at timestamptz not null default now()
);
create index mem0_events_account_idx on app.mem0_events(account_id, created_at desc);

-- 하루·주소·에이전트마다 몇 번 불렸나. 0이 이어지면 이 계층을 지울 수 있다.
create table app.mem0_compat_calls (
  day date not null,
  route text not null check (route in ('ping', 'add', 'event', 'search')),
  agent text not null check (char_length(agent) between 1 and 60),
  calls integer not null default 0 check (calls >= 0),
  last_at timestamptz not null default now(),
  primary key (day, route, agent)
);
