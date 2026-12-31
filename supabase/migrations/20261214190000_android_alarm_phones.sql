-- Owner 2026-12-14: "whatever I am doing, the phone is locked, I am watching a movie or YouTube, the alarm should come
-- at once ... the page should open by itself; I should not have to open AK Healthcare". A website cannot ring or open
-- itself over other apps, so the Android app (android/, site.akhealthcare.app) now keeps its own alarm clock: it reads
-- the patient's medicine times with a private key made for that phone, sets real alarms on the phone, rings a siren on
-- the alarm volume and shows the red alarm screen by itself (also over other apps, if the patient allows that).
--
-- alarm_devices: one row per phone that has the alarm on. Only a SHA-256 hash of the phone's key is stored; the key
-- itself (64 hex characters) lives only on that phone. The patient can see and remove their own phones; rows are made
-- only by alarm_new() for the signed-in patient. The phone talks to these functions with the public anon key + its own
-- key: alarm_schedule (names, doses and times of their active medicines, what was ticked today, their first name and
-- time zone), alarm_taken (tick a dose), alarm_off (remove this phone). A deleted or banned account gets nothing and
-- its phones are removed. alarm_live() tells the server (APP_PAY_SECRET) which patients have a working alarm phone, so
-- the web push for the same dose is not sent twice.

create table if not exists public.alarm_devices (
  id bigint generated always as identity primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  token_hash text not null unique check (token_hash ~ '^[0-9a-f]{64}$'),
  label text check (label is null or char_length(label) <= 60),
  made_at timestamptz not null default now(),
  seen_at timestamptz
);
create index if not exists alarm_devices_user_idx on public.alarm_devices (user_id);
alter table public.alarm_devices enable row level security;
revoke all on public.alarm_devices from public, anon, authenticated;
grant select (id, label, made_at, seen_at), delete on public.alarm_devices to authenticated;
drop policy if exists "own alarm phones read" on public.alarm_devices;
create policy "own alarm phones read" on public.alarm_devices for select to authenticated
  using (user_id = (select auth.uid()));
drop policy if exists "own alarm phones remove" on public.alarm_devices;
create policy "own alarm phones remove" on public.alarm_devices for delete to authenticated
  using (user_id = (select auth.uid()));

-- a new key for this phone (the signed-in patient only); keeps the newest 5 phones
create or replace function public.alarm_new(p_label text)
 returns text language plpgsql security definer set search_path to ''
as $function$
declare uid uuid := auth.uid(); tok text;
begin
  if uid is null then raise exception 'Please sign in first.'; end if;
  tok := encode(extensions.gen_random_bytes(32), 'hex');
  insert into public.alarm_devices (user_id, token_hash, label)
  values (uid, encode(extensions.digest(tok, 'sha256'), 'hex'), nullif(left(btrim(coalesce(p_label, '')), 60), ''));
  delete from public.alarm_devices a where a.user_id = uid and a.id not in
    (select b.id from public.alarm_devices b where b.user_id = uid order by b.made_at desc, b.id desc limit 5);
  return tok;
end $function$;
revoke all on function public.alarm_new(text) from public, anon, authenticated;
grant execute on function public.alarm_new(text) to authenticated;

-- the account behind a phone key (null when unknown); remembers when the phone last asked
create or replace function public.alarm_user(p_token text)
 returns uuid language plpgsql security definer set search_path to ''
as $function$
declare did bigint; uid uuid;
begin
  if p_token is null or p_token !~ '^[0-9a-f]{64}$' then return null; end if;
  select a.id, a.user_id into did, uid from public.alarm_devices a
   where a.token_hash = encode(extensions.digest(p_token, 'sha256'), 'hex');
  if did is null then return null; end if;
  if exists (select 1 from auth.users u where u.id = uid and (u.deleted_at is not null or u.banned_until > now())) then
    delete from public.alarm_devices where id = did;
    return null;
  end if;
  update public.alarm_devices set seen_at = now() where id = did;
  return uid;
end $function$;
revoke all on function public.alarm_user(text) from public, anon, authenticated;

-- what the phone needs to set its alarms
create or replace function public.alarm_schedule(p_token text)
 returns json language plpgsql security definer set search_path to ''
as $function$
declare uid uuid := public.alarm_user(p_token); tz text; today date;
begin
  if uid is null then return null; end if;
  tz := public.user_tz(uid);
  today := (now() at time zone tz)::date;
  return json_build_object(
    'who', (select btrim(au.raw_user_meta_data ->> 'full_name') from auth.users au where au.id = uid),
    'tz', tz, 'today', today,
    'meds', coalesce((select json_agg(json_build_object(
                        'id', m.id, 'name', m.name, 'dose', coalesce(m.dose, ''),
                        'times', (select coalesce(json_agg(s.slot order by s.slot), '[]'::json) from unnest(m.times) s(slot)
                                   where s.slot ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$')) order by m.id)
                        from public.medicines m where m.user_id = uid and m.active), '[]'::json),
    'taken', coalesce((select json_agg(json_build_object('m', l.medicine_id, 's', l.slot))
                         from public.medicine_logs l where l.user_id = uid and l.taken_on = today), '[]'::json));
end $function$;
revoke all on function public.alarm_schedule(text) from public;
grant execute on function public.alarm_schedule(text) to anon, authenticated;

-- "✓ I took it" on the phone's alarm. p_day lets a tick made without internet be sent later (today or yesterday only).
create or replace function public.alarm_taken(p_token text, p_med bigint, p_slot text, p_day date default null)
 returns boolean language plpgsql security definer set search_path to ''
as $function$
declare uid uuid := public.alarm_user(p_token); today date;
begin
  if uid is null then return false; end if;
  today := (now() at time zone public.user_tz(uid))::date;
  if p_day is not null and p_day between today - 1 and today then today := p_day; end if;
  if not exists (select 1 from public.medicines m where m.id = p_med and m.user_id = uid and p_slot = any (m.times)) then
    return false;
  end if;
  insert into public.medicine_logs (user_id, medicine_id, slot, taken_on) values (uid, p_med, p_slot, today)
    on conflict (medicine_id, slot, taken_on) do nothing;
  return true;
end $function$;
revoke all on function public.alarm_taken(text, bigint, text, date) from public;
grant execute on function public.alarm_taken(text, bigint, text, date) to anon, authenticated;

-- "Turn off the alarm on this phone"
create or replace function public.alarm_off(p_token text)
 returns boolean language plpgsql security definer set search_path to ''
as $function$
begin
  if p_token is null or p_token !~ '^[0-9a-f]{64}$' then return false; end if;
  delete from public.alarm_devices where token_hash = encode(extensions.digest(p_token, 'sha256'), 'hex');
  return found;
end $function$;
revoke all on function public.alarm_off(text) from public;
grant execute on function public.alarm_off(text) to anon, authenticated;

-- patients whose alarm phone asked in the last 26 hours (the server then skips the web push at the dose time)
create or replace function public.alarm_live(p_secret text)
 returns json language plpgsql security definer set search_path to ''
as $function$
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  return coalesce((select json_agg(distinct a.user_id) from public.alarm_devices a
                    where a.seen_at > now() - interval '26 hours'), '[]'::json);
end $function$;
revoke all on function public.alarm_live(text) from public;
grant execute on function public.alarm_live(text) to anon, authenticated;
