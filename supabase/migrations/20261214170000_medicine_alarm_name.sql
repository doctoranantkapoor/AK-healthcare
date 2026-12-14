-- Owner 2026-12-14: "2 p.m. metformin reminder ... it will give the notification ... and with the patient's name",
-- then an alarm "like the ambulance ... or the police car" so the patient knows it is AK Healthcare, medicine time.
-- due_doses() now also returns the patient's own name ('who', from their account) for the notification title
-- ("💊 Riya, medicine time"). Everything else is unchanged from 20261208100000_patient_time_zone.
-- The siren itself is played by the app (ALARM_JS) and is a sound file the patient can set on Android.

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
                                             'slot', u.slot, 'kind', u.kind,
                                             'who', (select btrim(au.raw_user_meta_data ->> 'full_name') from auth.users au
                                                      where au.id = u.user_id))), '[]'::json)
    into out from due u join fresh f on f.medicine_id = u.id and f.slot = u.slot and f.kind = u.kind;
  delete from public.dose_reminders where day < (now() at time zone 'Asia/Kolkata')::date - 3;
  return out;
end $function$;
revoke all on function public.due_doses(text) from public;
grant execute on function public.due_doses(text) to anon, authenticated;
