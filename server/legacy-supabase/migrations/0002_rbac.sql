begin;

alter table public.accounts drop constraint accounts_role_check;
alter table public.accounts add constraint accounts_role_check
  check (role in ('master', 'admin', 'member'));
alter table public.accounts alter column role set default 'member';
create unique index accounts_single_master on public.accounts ((role)) where role = 'master';

-- Called only by the trusted API. Actor is obtained from the verified session,
-- never from the request body. Locking makes concurrent role changes serialize.
create function public.change_account_role(p_actor uuid, p_target uuid, p_role text)
returns setof public.accounts
language plpgsql security definer set search_path = '' as $$
begin
  lock table public.accounts in share row exclusive mode;
  if not exists (select 1 from public.accounts where id = p_actor and role = 'master') then
    return;
  end if;
  if p_role not in ('admin', 'member') then return; end if;
  return query update public.accounts set role = p_role
    where id = p_target and role <> 'master' returning *;
end;
$$;
revoke all on function public.change_account_role(uuid, uuid, text) from public, anon, authenticated;
grant execute on function public.change_account_role(uuid, uuid, text) to service_role;

-- Explicit operator action, not automatic elevation on every login. Trust only
-- Google identity data, not editable user_metadata or a matching display name.
create function public.bootstrap_master(p_email text)
returns setof public.accounts
language plpgsql security definer set search_path = '' as $$
declare
  target uuid;
  matches integer;
begin
  lock table public.accounts in share row exclusive mode;
  select count(distinct user_id) into matches from auth.identities
    where provider = 'google'
      and lower(identity_data ->> 'email') = lower(trim(p_email))
      and identity_data ->> 'email_verified' = 'true';
  if matches <> 1 then
    raise exception 'Exactly one verified Google identity is required';
  end if;
  select user_id into target from auth.identities
    where provider = 'google'
      and lower(identity_data ->> 'email') = lower(trim(p_email))
      and identity_data ->> 'email_verified' = 'true';
  if exists (select 1 from public.accounts where role = 'master' and auth_user_id <> target) then
    raise exception 'A different master already exists';
  end if;
  return query insert into public.accounts (auth_user_id, handle, role)
    values (target, 'owner', 'master')
    on conflict (auth_user_id) do update set role = 'master'
    returning *;
end;
$$;
revoke all on function public.bootstrap_master(text) from public, anon, authenticated, service_role;
-- Only the database owner/operator can bootstrap. The API cannot promote masters.
commit;
