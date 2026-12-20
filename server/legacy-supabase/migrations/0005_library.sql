-- folio 서재: 계정마다 스킬·원칙·지침·메모 글을 원문 그대로 보관한다.
-- folio-api 만 secret 키로 읽고 쓴다. RLS 를 켜고 허용 규칙을 두지 않는다.

begin;

create table public.library_docs (
  id uuid primary key default gen_random_uuid(),
  account_id uuid not null references public.accounts(id) on delete cascade,
  title text not null check (char_length(title) between 1 and 120),
  kind text not null check (kind in ('skill', 'principle', 'guide', 'note')),
  summary text not null default '' check (char_length(summary) <= 300),
  tags text[] not null default '{}' check (cardinality(tags) <= 12),
  -- [{"name": "SKILL.md", "body": "..."}], 첫 항목이 본문. 형식 검사는 folio-api 가 한다.
  files jsonb not null check (jsonb_typeof(files) = 'array' and jsonb_array_length(files) between 1 and 40),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index library_docs_account_updated_idx on public.library_docs(account_id, updated_at desc);

alter table public.library_docs enable row level security;

commit;
