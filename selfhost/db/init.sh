#!/usr/bin/env bash
# DB 첫 준비. db 컨테이너가 처음 뜰 때 한 번 실행한다 (여러 번 돌려도 안전).
# 비밀번호는 환경 변수(SERVER_DB_PASSWORD, MEMORY_DB_PASSWORD)로만 받는다.
set -euo pipefail
: "${SERVER_DB_PASSWORD:?}" "${MEMORY_DB_PASSWORD:?}"
psql -v ON_ERROR_STOP=1 -U postgres -d folio \
  -v server_pw="$SERVER_DB_PASSWORD" -v memory_pw="$MEMORY_DB_PASSWORD" <<'SQL'
create extension if not exists vector;
create extension if not exists pg_bigm;
select format('create role folio_server login password %L', :'server_pw')
  where not exists (select 1 from pg_roles where rolname = 'folio_server') \gexec
select format('create role folio_memory login password %L', :'memory_pw')
  where not exists (select 1 from pg_roles where rolname = 'folio_memory') \gexec
select format('alter role folio_server password %L', :'server_pw') \gexec
select format('alter role folio_memory password %L', :'memory_pw') \gexec
create schema if not exists app authorization folio_server;
create schema if not exists memory authorization folio_memory;
revoke all on schema app from public;
revoke all on schema memory from public;
revoke create on schema public from public;
grant usage on schema public to folio_server, folio_memory;
alter role folio_server set search_path = app, public;
alter role folio_memory set search_path = memory, public;
revoke all on database folio from public;
grant connect on database folio to folio_server, folio_memory;
SQL
