-- 예전 배치(public.memory_*)를 목표 스키마(MEMORY_DB_SCHEMA, 보통 memory)로 옮긴다. 운영 데이터를 한 번 옮길 때 쓴다.
--   folio-memory-server move-to-schema        (MEMORY_DATABASE_URL · MEMORY_DB_SCHEMA 대상)
--   psql로 직접: 같은 세션에서 먼저 `set folio.target_schema = 'memory';` 를 하고 이 파일을 -1 -f 로 실행
-- 표를 옮기면 그 표의 색인·제약·트리거·소유 시퀀스(bigserial)가 같이 옮겨진다.
-- 함수·도메인·Alembic 기록표는 따로 옮긴다. 확장(vector·pg_bigm)은 public에 그대로 둔다.
-- 이미 옮긴 것은 건너뛰므로 다시 실행해도 안전하다. 권한(GRANT)은 deploy 쪽에서 준다.
do $$
declare
  r record;
  target text := nullif(current_setting('folio.target_schema', true), '');
begin
  if target is null or target = 'public' then
    raise exception 'set folio.target_schema to the destination schema first';
  end if;
  if not exists (select 1 from pg_namespace where nspname = target) then
    execute format('create schema %I', target);
  end if;

  -- 표 (memory_* + Alembic·예전 기록표)
  for r in
    select c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relkind in ('r', 'p')
      and (c.relname like 'memory\_%' or c.relname in ('alembic_version', 'schema_migrations'))
  loop
    if to_regclass(format('%I.%I', target, r.relname)) is not null then
      raise exception '%.% already exists; refusing to overwrite', target, r.relname;
    end if;
    execute format('alter table public.%I set schema %I', r.relname, target);
  end loop;

  -- 표에 딸리지 않은 시퀀스 (있다면)
  for r in
    select c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relkind = 'S' and c.relname like 'memory\_%'
  loop
    execute format('alter sequence public.%I set schema %I', r.relname, target);
  end loop;

  -- 함수 (트리거 함수 포함, 확장이 만든 함수는 제외)
  for r in
    select p.proname, pg_get_function_identity_arguments(p.oid) as args from pg_proc p join pg_namespace n on n.oid = p.pronamespace
    where n.nspname = 'public' and p.proname like 'memory\_%'
      and not exists (select 1 from pg_depend d where d.classid = 'pg_proc'::regclass and d.objid = p.oid and d.deptype = 'e')
  loop
    execute format('alter function public.%I(%s) set schema %I', r.proname, r.args, target);
    -- 0002 이후 함수는 search_path가 고정돼 있다 → 옮긴 자리로 다시 고정
    execute format('alter function %I.%I(%s) set search_path = %I, public', target, r.proname, r.args, target);
  end loop;

  -- 도메인
  if exists (select 1 from pg_type t join pg_namespace n on n.oid = t.typnamespace where n.nspname = 'public' and t.typname = 'profile_name') then
    execute format('alter domain public.profile_name set schema %I', target);
  end if;
end $$;
