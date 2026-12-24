-- 아이디·비밀번호 로그인 (Google 키가 없는 설치), 계정 정지, 로그인 시도 제한.
-- 추가만 하는 변경: 옛 copy 는 이 칸·표를 모른 채 그대로 돈다.
alter table app.accounts
  add column password_hash text check (password_hash like '$argon2id$%'),
  add column disabled_at timestamptz;

-- key 는 'user:<아이디>' 나 'ip:<주소>' 의 sha256. 원문은 남기지 않는다.
create table app.login_attempts (
  key text primary key,
  failures integer not null check (failures >= 1),
  last_at timestamptz not null default now(),
  blocked_until timestamptz
);
create index login_attempts_last_at_idx on app.login_attempts (last_at);
