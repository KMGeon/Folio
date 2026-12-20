-- Run as database owner after 0002_rbac.sql and a verified Google sign-in.
-- Retains an existing account's id, handle, memories and tokens.
begin;
select id, handle, role from public.bootstrap_master('owner@example.com');
commit;
