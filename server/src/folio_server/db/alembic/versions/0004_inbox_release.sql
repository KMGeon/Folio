-- 우편함 버전 동기화: 계정마다 "원하는 판" 한 줄, 에이전트 줄에 스스로 보고한 판·점검 결과.
-- 추가만 하는 변경: 옛 copy 는 이 표·칸을 모른 채 그대로 돈다.
create table app.inbox_release (
  account_id uuid primary key references app.accounts(id) on delete cascade,
  plugin_version text not null check (char_length(plugin_version) between 1 and 40),
  handoff_version integer not null check (handoff_version >= 1),
  released_at timestamptz not null default now(),
  released_by text not null check (char_length(released_by) between 1 and 60)
);

alter table app.inbox_agent_profiles
  add column version text check (version is null or char_length(version) between 1 and 40),
  add column handoff_version integer check (handoff_version is null or handoff_version >= 1),
  add column checked_at timestamptz,
  add column check_ok boolean,
  add column check_detail text check (check_detail is null or char_length(check_detail) <= 500);
