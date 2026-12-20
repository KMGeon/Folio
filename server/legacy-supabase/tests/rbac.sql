-- Isolated PostgreSQL fixture only. Never run this file against Supabase.
create role anon;
create role authenticated;
create role service_role;
create schema auth;
create table auth.users (id uuid primary key);
create table auth.identities (user_id uuid references auth.users, provider text, identity_data jsonb);
\i /work/migrations/0001_accounts_tokens.sql
\i /work/migrations/0002_rbac.sql
insert into auth.users values
 ('00000000-0000-4000-8000-000000000001'),
 ('00000000-0000-4000-8000-000000000002'),
 ('00000000-0000-4000-8000-000000000003');
insert into public.accounts (id, auth_user_id, handle, role) values
 ('00000000-0000-4000-8000-000000000011', '00000000-0000-4000-8000-000000000001', 'existingowner', 'admin'),
 ('00000000-0000-4000-8000-000000000012', '00000000-0000-4000-8000-000000000002', 'member', 'member');
insert into auth.identities values
 ('00000000-0000-4000-8000-000000000001', 'google', '{"email":"owner@example.com","email_verified":true}'),
 ('00000000-0000-4000-8000-000000000003', 'google', '{"email":"unverified@example.com","email_verified":false}');
do $$
declare result public.accounts;
begin
  if has_function_privilege('authenticated', 'public.bootstrap_master(text)', 'execute')
    or has_function_privilege('service_role', 'public.bootstrap_master(text)', 'execute')
    or has_function_privilege('anon', 'public.change_account_role(uuid,uuid,text)', 'execute') then
    raise exception 'function exposed';
  end if;
  begin
    perform public.bootstrap_master('unverified@example.com');
    raise exception 'unverified identity accepted';
  exception when raise_exception then
    if sqlerrm <> 'Exactly one verified Google identity is required' then raise; end if;
  end;
  select * into result from public.bootstrap_master('OWNER@EXAMPLE.COM');
  if result.handle <> 'existingowner' or result.role <> 'master' or result.id <> '00000000-0000-4000-8000-000000000011' then
    raise exception 'existing account changed';
  end if;
  perform public.bootstrap_master('owner@example.com'); -- idempotent
  if exists(select 1 from public.change_account_role(
      '00000000-0000-4000-8000-000000000012','00000000-0000-4000-8000-000000000012','admin')) then
    raise exception 'member elevated itself';
  end if;
  if exists(select 1 from public.change_account_role(
      '00000000-0000-4000-8000-000000000011','00000000-0000-4000-8000-000000000011','member')) then
    raise exception 'master demoted';
  end if;
  if exists(select 1 from public.change_account_role(
      '00000000-0000-4000-8000-000000000011','00000000-0000-4000-8000-000000000012','master')) then
    raise exception 'second master promoted';
  end if;
  select * into result from public.change_account_role(
      '00000000-0000-4000-8000-000000000011','00000000-0000-4000-8000-000000000012','admin');
  if result.role is distinct from 'admin' then raise exception 'role change failed'; end if;
  if not (select relrowsecurity from pg_class where oid = 'public.accounts'::regclass) then raise exception 'RLS disabled'; end if;
end;
$$;
