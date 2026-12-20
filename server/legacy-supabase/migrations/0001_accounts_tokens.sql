-- folio: 계정과 에이전트 토큰. folio-api 만 secret 키로 읽고 쓴다.
-- RLS 를 켜고 허용 규칙을 두지 않아서 publishable 키로는 아무것도 보이지 않는다.

create table public.accounts (
  id uuid primary key default gen_random_uuid(),
  auth_user_id uuid unique not null references auth.users(id) on delete cascade,
  -- 하이픈 금지: 기억 묶음 규칙이 "handle" 또는 "handle-..." 이라서 접두어 충돌을 막는다.
  handle text unique not null check (handle ~ '^[a-z0-9]{2,32}$'),
  role text not null check (role in ('admin', 'member')),
  created_at timestamptz not null default now()
);

create table public.api_tokens (
  id uuid primary key default gen_random_uuid(),
  account_id uuid not null references public.accounts(id) on delete cascade,
  name text not null check (char_length(name) between 1 and 60),
  agent text,
  prefix text not null,
  token_hash text unique not null,
  created_at timestamptz not null default now(),
  last_used_at timestamptz,
  revoked_at timestamptz
);

create index api_tokens_account_id_idx on public.api_tokens(account_id);

alter table public.accounts enable row level security;
alter table public.api_tokens enable row level security;
