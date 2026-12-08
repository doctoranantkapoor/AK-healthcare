-- Patients outside India (owner 2026-12-08: "some patients are international, from Nepal, Russia ..."). Medicine times
-- are clock times ("08:00"), and the reminder functions used to read them as India time, so a patient in Moscow got the
-- 8 AM dose alert at 5:30 AM. Now each patient's phone tells the app its time zone (profiles.tz, set by /api/tz) and the
-- reminders use it. tz stays empty for every phone on India time (the app never saves a +5:30 zone), so for patients in
-- India nothing changes: coalesce(tz, 'Asia/Kolkata') is exactly the old behaviour.

alter table public.profiles add column if not exists tz text
  constraint profiles_tz_check check (tz is null or (char_length(tz) between 3 and 64 and tz ~ '^[A-Za-z]+(/[A-Za-z0-9_+-]+){1,2}$'));

create or replace function public.profiles_tz_known()
 returns trigger language plpgsql set search_path to ''
as $function$
begin
  if new.tz is not null and not exists (select 1 from pg_catalog.pg_timezone_names z where z.name = new.tz) then
    raise exception 'unknown time zone';
  end if;
  return new;
end $function$;
drop trigger if exists profiles_tz_known on public.profiles;
create trigger profiles_tz_known before insert or update of tz on public.profiles
  for each row execute function public.profiles_tz_known();

-- the patient's time zone, India time when not set (only the server-side reminder functions below call it)
create or replace function public.user_tz(p_user uuid)
 returns text language sql stable security definer set search_path to ''
as $function$
  select coalesce((select p.tz from public.profiles p where p.user_id = p_user), 'Asia/Kolkata')
$function$;
revoke all on function public.user_tz(uuid) from public, anon, authenticated;

-- dose reminders: at the dose time and again 30 minutes later, on the patient's own clock
create or replace function public.due_doses(p_secret text)
 returns json language plpgsql security definer set search_path to ''
as $function$
declare out json;
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  with slots as (
    select m.id, m.user_id, m.name, m.dose, s.slot, z.t, z.t::date as d, z.t::date + s.slot::time as at
      from public.medicines m cross join lateral unnest(m.times) as s(slot)
      cross join lateral (select now() at time zone public.user_tz(m.user_id) as t) z
     where m.active and s.slot ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'
       and exists (select 1 from public.push_subs p where p.user_id = m.user_id)
  ), due as (
    select x.*, case when x.at > x.t - interval '15 minutes' then 'now' else 'again' end as kind
      from slots x
     where x.at <= x.t
       and (x.at > x.t - interval '15 minutes' or (x.at <= x.t - interval '30 minutes' and x.at > x.t - interval '45 minutes'))
       and not exists (select 1 from public.medicine_logs l where l.medicine_id = x.id and l.slot = x.slot and l.taken_on = x.d)
  ), fresh as (
    insert into public.dose_reminders (medicine_id, slot, day, kind)
    select id, slot, d, kind from due on conflict do nothing
    returning medicine_id, slot, kind
  )
  select coalesce(json_agg(json_build_object('user', u.user_id, 'id', u.id, 'name', u.name, 'dose', u.dose,
                                             'slot', u.slot, 'kind', u.kind)), '[]'::json)
    into out from due u join fresh f on f.medicine_id = u.id and f.slot = u.slot and f.kind = u.kind;
  delete from public.dose_reminders where day < (now() at time zone 'Asia/Kolkata')::date - 3;
  return out;
end $function$;
revoke all on function public.due_doses(text) from public;
grant execute on function public.due_doses(text) to anon, authenticated;

-- "running low" once a day, in the 9 o'clock hour of the patient's own clock
create or replace function public.due_refills(p_secret text)
 returns json language plpgsql security definer set search_path to ''
as $function$
declare out json;
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  with low as (
    select m.id, m.user_id, m.name, m.stock, cardinality(m.times) as per_day, z.t::date as d
      from public.medicines m
      cross join lateral (select now() at time zone public.user_tz(m.user_id) as t) z
     where m.active and m.stock is not null and cardinality(m.times) > 0
       and m.stock <= cardinality(m.times) * 3
       and extract(hour from z.t) = 9
       and exists (select 1 from public.push_subs p where p.user_id = m.user_id)
  ), fresh as (
    insert into public.dose_reminders (medicine_id, slot, day, kind)
    select id, 'refill', d, 'refill' from low on conflict do nothing
    returning medicine_id
  )
  select coalesce(json_agg(json_build_object('user', l.user_id, 'id', l.id, 'name', l.name, 'stock', l.stock,
                                             'per_day', l.per_day)), '[]'::json)
    into out from low l join fresh f on f.medicine_id = l.id;
  return out;
end $function$;
revoke all on function public.due_refills(text) from public;
grant execute on function public.due_refills(text) to anon, authenticated;

-- family alert: a dose still not ticked 60-75 minutes after its time, on the patient's own clock
create or replace function public.due_missed(p_secret text)
 returns json language plpgsql security definer set search_path to ''
as $function$
declare out json;
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  with slots as (
    select m.id, m.user_id, m.name, s.slot, z.t, z.t::date as d, z.t::date + s.slot::time as at,
           m.created_at at time zone z.tz as added
      from public.medicines m cross join lateral unnest(m.times) as s(slot)
      cross join lateral (select public.user_tz(m.user_id) as tz, now() at time zone public.user_tz(m.user_id) as t) z
     where m.active and s.slot ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'
       and exists (select 1 from public.med_buddies b where b.user_id = m.user_id)
  ), due as (
    select x.* from slots x
     where x.at <= x.t - interval '60 minutes' and x.at > x.t - interval '75 minutes'
       and x.added < x.at  -- the medicine was on the list before that dose was due
       and not exists (select 1 from public.medicine_logs l where l.medicine_id = x.id and l.slot = x.slot and l.taken_on = x.d)
  ), fresh as (
    insert into public.dose_reminders (medicine_id, slot, day, kind)
    select id, slot, d, 'missed' from due on conflict do nothing
    returning medicine_id, slot
  )
  select coalesce(json_agg(json_build_object('buddy', b.buddy_email, 'who', b.my_name, 'name', u.name, 'slot', u.slot)), '[]'::json)
    into out
    from due u join fresh f on f.medicine_id = u.id and f.slot = u.slot
    join public.med_buddies b on b.user_id = u.user_id;
  return out;
end $function$;
revoke all on function public.due_missed(text) from public;
grant execute on function public.due_missed(text) to anon, authenticated;

-- follow-up reminder: from 9 am on the follow-up date, on the patient's own clock
create or replace function public.due_followups(p_secret text)
 returns json language plpgsql security definer set search_path to ''
as $function$
declare out json;
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  with due as (
    update public.visit_notes v set follow_up_sent = true
     where not v.follow_up_sent and v.follow_up is not null
       and exists (select 1 from (select now() at time zone public.user_tz(v.user_id) as t) z
                    where extract(hour from z.t) >= 9 and v.follow_up between z.t::date - 2 and z.t::date)
    returning v.booking_id, v.user_id, v.doctor, v.follow_up
  )
  select coalesce(json_agg(json_build_object('booking', booking_id, 'user', user_id, 'doctor', doctor, 'date', follow_up)), '[]'::json)
    into out from due;
  return out;
end $function$;
revoke all on function public.due_followups(text) from public;
grant execute on function public.due_followups(text) to anon, authenticated;
