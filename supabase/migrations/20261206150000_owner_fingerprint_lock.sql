-- Fingerprint / face lock for the clinic's owner accounts (owner's request; opt-in, 2026-12-06).
--
-- A doctor turns it on at /security. From then on, a sign-in with the password alone is NOT enough to act as a
-- doctor: is_owner(), is_staff() and staff_doctor() (used by every doctor rule in the database) are true only in a
-- sign-in session that was unlocked with the fingerprint/face in the last 12 hours. The app server checks the
-- WebAuthn signature and then records the session with lock_verified() (needs APP_PAY_SECRET), so someone who
-- only knows the password cannot unlock, add their own fingerprint, or remove the lock.
-- Another owner (unlocked) can switch a doctor's lock off if that doctor loses their phone (lock_reset).

create table public.owner_locks (
  id bigint generated always as identity primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  cred_id text not null unique check (length(cred_id) between 16 and 1400),
  public_key text not null check (length(public_key) between 40 and 2000),
  alg int not null check (alg in (-7, -8, -257)),
  sign_count bigint not null default 0,
  label text not null default 'Phone' check (length(label) between 1 and 60),
  created_at timestamptz not null default now(),
  last_used_at timestamptz
);
create index owner_locks_user_idx on public.owner_locks (user_id);
alter table public.owner_locks enable row level security;
revoke all on public.owner_locks from anon, authenticated;
grant select on public.owner_locks to authenticated;
create policy "owner locks: read own" on public.owner_locks for select to authenticated
  using (user_id = (select auth.uid()));
-- no insert/update/delete grants: only the functions below change this table

create table public.owner_lock_sessions (
  session_id uuid primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  verified_at timestamptz not null default now()
);
create index owner_lock_sessions_user_idx on public.owner_lock_sessions (user_id);
alter table public.owner_lock_sessions enable row level security;  -- no policies: only the functions below
revoke all on public.owner_lock_sessions from anon, authenticated;

-- true when this account has no lock, or this sign-in session was unlocked in the last 12 hours
create or replace function public.lock_ok() returns boolean language sql stable security definer set search_path = '' as $$
  select not exists (select 1 from public.owner_locks l where l.user_id = auth.uid())
      or exists (select 1 from public.owner_lock_sessions s
                  where s.user_id = auth.uid()
                    and s.session_id = nullif(auth.jwt() ->> 'session_id', '')::uuid
                    and s.verified_at > now() - interval '12 hours')
$$;
revoke all on function public.lock_ok() from public;
grant execute on function public.lock_ok() to anon, authenticated;

create or replace function public.owner_account() returns boolean language sql stable set search_path = '' as $$
  select lower(coalesce(auth.jwt() ->> 'email', '')) in
    ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com', 'doctorsiddharthkapoor@gmail.com')
$$;

-- the three doctor checks now also need an unlocked session when the doctor has turned the lock on
create or replace function public.is_owner() returns boolean language sql stable set search_path = '' as $$
  select lower(coalesce(auth.jwt() ->> 'email', '')) in
    ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com', 'doctorsiddharthkapoor@gmail.com')
    and public.lock_ok()
$$;

create or replace function public.is_staff() returns boolean language sql stable security definer set search_path = 'public' as $$
  select case when lower(coalesce(auth.jwt() ->> 'email', '')) in
      ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com', 'doctorsiddharthkapoor@gmail.com')
    then public.lock_ok()
    else exists (select 1 from public.staff where email = lower(coalesce(auth.jwt() ->> 'email', ''))) end;
$$;

create or replace function public.staff_doctor() returns text language sql stable set search_path = '' as $$
  select case when not public.lock_ok() then null else
    case lower(coalesce(auth.jwt() ->> 'email', ''))
      when 'doctoranantkapoor@gmail.com' then 'anil'
      when 'doctorsiddarthkapoor@gmail.com' then 'sid'
      when 'doctorsiddharthkapoor@gmail.com' then 'sid'
      else null end end
$$;

-- Dr. Anant's feedback and app-report rules check the email directly: they need the unlock too
drop policy "owner updates reports" on public.app_reports;
create policy "owner updates reports" on public.app_reports for update
  using (((select auth.jwt()) ->> 'email') = 'doctoranantkapoor@gmail.com' and (select public.lock_ok()))
  with check (((select auth.jwt()) ->> 'email') = 'doctoranantkapoor@gmail.com' and (select public.lock_ok()));
drop policy "read own or owner reads all" on public.app_reports;
create policy "read own or owner reads all" on public.app_reports for select
  using (user_id = (select auth.uid()) or (((select auth.jwt()) ->> 'email') = 'doctoranantkapoor@gmail.com' and (select public.lock_ok())));
drop policy "feedback owner update" on public.feedback;
create policy "feedback owner update" on public.feedback for update
  using (((select auth.jwt()) ->> 'email') = 'doctoranantkapoor@gmail.com' and (select public.lock_ok()))
  with check (((select auth.jwt()) ->> 'email') = 'doctoranantkapoor@gmail.com' and (select public.lock_ok()));
drop policy "feedback read own or owner" on public.feedback;
create policy "feedback read own or owner" on public.feedback for select
  using (user_id = (select auth.uid()) or (((select auth.jwt()) ->> 'email') = 'doctoranantkapoor@gmail.com' and (select public.lock_ok())));

-- a locked doctor account can't register a phone for doctor alerts (patient names) until it is unlocked
create or replace function public.push_save(p_endpoint text, p_p256dh text, p_auth text) returns boolean
language plpgsql security definer set search_path = '' as $$
begin
  if auth.uid() is null then return false; end if;
  if public.owner_account() and not public.lock_ok() then return false; end if;
  delete from public.push_subs where endpoint = p_endpoint;
  insert into public.push_subs (user_id, email, endpoint, p256dh, auth)
  values (auth.uid(), lower(coalesce(auth.jwt() ->> 'email', '')), p_endpoint, p_p256dh, p_auth);
  return true;
end $$;

-- {on, until}: is the lock on for this account, and until when this session is unlocked
create or replace function public.lock_state() returns json language sql stable security definer set search_path = '' as $$
  select json_build_object(
    'on', exists (select 1 from public.owner_locks where user_id = auth.uid()),
    'until', (select max(s.verified_at) + interval '12 hours' from public.owner_lock_sessions s
               where s.user_id = auth.uid() and s.session_id = nullif(auth.jwt() ->> 'session_id', '')::uuid))
$$;

create or replace function public.lock_check_secret(p_secret text) returns void
language plpgsql security definer set search_path = 'public', 'extensions' as $$
declare h text;
begin
  select hash into h from public.app_secret where name = 'pay';
  if h is null or encode(digest(coalesce(p_secret, ''), 'sha256'), 'hex') <> h then
    raise exception 'not allowed';
  end if;
end $$;
revoke all on function public.lock_check_secret(text) from public, anon, authenticated;

-- the server checked a new fingerprint/face key (WebAuthn registration); a lock that is already on needs an unlocked session
create or replace function public.lock_add(p_secret text, p_cred text, p_key text, p_alg int, p_label text) returns text
language plpgsql security definer set search_path = '' as $$
declare sid uuid := nullif(auth.jwt() ->> 'session_id', '')::uuid;
begin
  perform public.lock_check_secret(p_secret);
  if auth.uid() is null or sid is null or not public.owner_account() then return 'not_owner'; end if;
  if not public.lock_ok() then return 'locked'; end if;
  if (select count(*) from public.owner_locks where user_id = auth.uid()) >= 5 then return 'full'; end if;
  insert into public.owner_locks (user_id, cred_id, public_key, alg, label)
  values (auth.uid(), p_cred, p_key, p_alg, left(coalesce(nullif(btrim(p_label), ''), 'Phone'), 60))
  on conflict (cred_id) do nothing;
  if not found then return 'exists'; end if;
  insert into public.owner_lock_sessions (session_id, user_id) values (sid, auth.uid())
  on conflict (session_id) do update set verified_at = now() where public.owner_lock_sessions.user_id = excluded.user_id;
  return 'ok';
end $$;

-- the server checked a fingerprint/face signature (WebAuthn assertion): unlock this sign-in session
create or replace function public.lock_verified(p_secret text, p_cred text, p_count bigint) returns text
language plpgsql security definer set search_path = '' as $$
declare sid uuid := nullif(auth.jwt() ->> 'session_id', '')::uuid; r record;
begin
  perform public.lock_check_secret(p_secret);
  if auth.uid() is null or sid is null then return 'no_session'; end if;
  select * into r from public.owner_locks where cred_id = p_cred and user_id = auth.uid() for update;
  if not found then return 'unknown'; end if;
  if r.sign_count > 0 and coalesce(p_count, 0) <= r.sign_count then return 'replay'; end if;
  update public.owner_locks set sign_count = greatest(r.sign_count, coalesce(p_count, 0)), last_used_at = now() where id = r.id;
  insert into public.owner_lock_sessions (session_id, user_id) values (sid, auth.uid())
  on conflict (session_id) do update set verified_at = now() where public.owner_lock_sessions.user_id = excluded.user_id;
  delete from public.owner_lock_sessions where verified_at < now() - interval '3 days';
  return 'ok';
end $$;

-- remove one of my own keys (needs an unlocked session); removing the last one switches the lock off
create or replace function public.lock_remove(p_id bigint) returns text
language plpgsql security definer set search_path = '' as $$
begin
  if auth.uid() is null or not public.lock_ok() then return 'locked'; end if;
  delete from public.owner_locks where id = p_id and user_id = auth.uid();
  if not found then return 'missing'; end if;
  if not exists (select 1 from public.owner_locks where user_id = auth.uid()) then
    delete from public.owner_lock_sessions where user_id = auth.uid();
  end if;
  return 'ok';
end $$;

-- for an unlocked owner: the other owner accounts that have the lock on
create or replace function public.lock_others() returns json
language sql stable security definer set search_path = '' as $$
  select case when not public.is_owner() then '[]'::json else coalesce((
    select json_agg(json_build_object('user', u.id,
             'name', case when lower(u.email) = 'doctorsiddharthkapoor@gmail.com' then 'Dr. Siddharth Kapoor (second account)'
                          else public.owner_name(u.email) end,
             'keys', (select count(*) from public.owner_locks l where l.user_id = u.id)) order by lower(u.email))
      from auth.users u
     where u.id <> auth.uid()
       and lower(u.email) in ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com', 'doctorsiddharthkapoor@gmail.com')
       and exists (select 1 from public.owner_locks l where l.user_id = u.id)), '[]'::json) end
$$;

-- an unlocked owner switches off another owner's lock (lost or changed phone)
create or replace function public.lock_reset(p_user uuid) returns text
language plpgsql security definer set search_path = '' as $$
begin
  if not public.is_owner() then return 'not_allowed'; end if;
  if p_user = auth.uid() then return 'self'; end if;
  if not exists (select 1 from auth.users where id = p_user and lower(email) in
      ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com', 'doctorsiddharthkapoor@gmail.com')) then
    return 'not_allowed'; end if;
  delete from public.owner_locks where user_id = p_user;
  delete from public.owner_lock_sessions where user_id = p_user;
  return 'ok';
end $$;

revoke all on function public.owner_account(), public.lock_state(), public.lock_add(text, text, text, int, text),
  public.lock_verified(text, text, bigint), public.lock_remove(bigint), public.lock_others(), public.lock_reset(uuid) from public;
grant execute on function public.owner_account() to anon, authenticated;
grant execute on function public.lock_state(), public.lock_add(text, text, text, int, text), public.lock_verified(text, text, bigint),
  public.lock_remove(bigint), public.lock_others(), public.lock_reset(uuid) to authenticated;
-- Supabase grants new functions to anon directly (not through PUBLIC): signed-out visitors can't call these
-- (applied in Supabase as a second step, owner_fingerprint_lock_no_anon)
revoke execute on function public.lock_state(), public.lock_add(text, text, text, int, text), public.lock_verified(text, text, bigint),
  public.lock_remove(bigint), public.lock_others(), public.lock_reset(uuid) from anon;
