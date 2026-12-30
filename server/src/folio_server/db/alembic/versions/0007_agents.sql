-- 에이전트 표: 계정 안에서 이름으로 구별되는 일하는 이. 이름이 우편함 주소이자 브리프 칸 이름이다.
-- 추가만 하는 변경: 옛 copy 는 이 표를 모른 채 그대로 돈다.
create table app.agents (
  account_id uuid not null references app.accounts(id) on delete cascade,
  name text not null check (name <> ''),
  tool text,
  created_at timestamptz not null default now(),
  last_seen_at timestamptz,
  last_token_id uuid references app.api_tokens(id) on delete set null,
  retired_at timestamptz,
  primary key (account_id, name)
);
create index agents_last_token_id_idx on app.agents (last_token_id);

-- 처음 채우기: 살아 있고 memory 권한이 있는 토큰에 적힌 이름 ('me' 는 주인이라 뺀다).
-- 권한 목록이 없는 토큰은 memory 로 친다 (auth/tokens.py 의 normalize_scopes).
-- 이름은 Python 의 str.strip() 이 떼는 공백을 똑같이 뗀 것이다.
insert into app.agents (account_id, name, last_seen_at, last_token_id)
select distinct on (account_id, name) account_id, name, last_used_at, case when last_used_at is not null then id end
from (
  select
    id,
    account_id,
    last_used_at,
    btrim(
      agent,
      E' \t\n\x0b\f\r\x1c\x1d\x1e\x1f\u0085\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000'
    ) as name
  from app.api_tokens
  where revoked_at is null and agent is not null and 'memory' = any (coalesce(scopes, '{memory}'))
) as named
where name not in ('', 'me')
order by account_id, name, last_used_at desc nulls last, id;
