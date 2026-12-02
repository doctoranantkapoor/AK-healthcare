-- Medicine reminders that arrive even when the app is closed (owner's report 2026-12-02: "the reminders are not coming").
-- Before this, a dose alert was shown only while the app was open on the phone. Now /api/cron/reminders (called every
-- minute by the pg_cron job ak-call-reminders) asks due_doses() for doses that are due and sends a web push to the
-- patient's phones: once at the dose time, and once more 30 minutes later if the dose is still not marked taken.
-- dose_reminders remembers what was sent so nothing is sent twice; only the function below uses it (no policies).

create table public.dose_reminders (
  medicine_id bigint not null references public.medicines (id) on delete cascade,
  slot text not null,
  day date not null,
  kind text not null check (kind in ('now', 'again')),
  sent_at timestamptz not null default now(),
  primary key (medicine_id, slot, day, kind)
);
alter table public.dose_reminders enable row level security;
revoke all on public.dose_reminders from anon, authenticated;

create or replace function public.due_doses(p_secret text)
 returns json language plpgsql security definer set search_path to ''
as $function$
declare
  t timestamp := now() at time zone 'Asia/Kolkata';
  d date := (now() at time zone 'Asia/Kolkata')::date;
  out json;
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  with slots as (
    select m.id, m.user_id, m.name, m.dose, s.slot, d + s.slot::time as at
      from public.medicines m cross join lateral unnest(m.times) as s(slot)
     where m.active and s.slot ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'
       and exists (select 1 from public.push_subs p where p.user_id = m.user_id)
  ), due as (
    select x.*, case when x.at > t - interval '15 minutes' then 'now' else 'again' end as kind
      from slots x
     where x.at <= t
       and (x.at > t - interval '15 minutes' or (x.at <= t - interval '30 minutes' and x.at > t - interval '45 minutes'))
       and not exists (select 1 from public.medicine_logs l where l.medicine_id = x.id and l.slot = x.slot and l.taken_on = d)
  ), fresh as (
    insert into public.dose_reminders (medicine_id, slot, day, kind)
    select id, slot, d, kind from due on conflict do nothing
    returning medicine_id, slot, kind
  )
  select coalesce(json_agg(json_build_object('user', u.user_id, 'id', u.id, 'name', u.name, 'dose', u.dose,
                                             'slot', u.slot, 'kind', u.kind)), '[]'::json)
    into out from due u join fresh f on f.medicine_id = u.id and f.slot = u.slot and f.kind = u.kind;
  delete from public.dose_reminders where day < d - 3;
  return out;
end $function$;
revoke all on function public.due_doses(text) from public;
grant execute on function public.due_doses(text) to anon, authenticated;

-- Clinic visits had no reminders at all, and video calls only had "in 10 minutes" and "now". Now every confirmed booking
-- also gets a reminder about 24 hours before ('day'), and clinic visits one hour before ('hour').
alter table public.call_reminders drop constraint call_reminders_kind_check;
alter table public.call_reminders add constraint call_reminders_kind_check check (kind in ('soon', 'now', 'day', 'hour'));

create or replace function public.due_visit_reminders(p_secret text)
 returns json language plpgsql security definer set search_path to ''
as $function$
declare out json;
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  with due as (
    select b.id, b.user_id, b.kind as bkind, b.doctor, b.starts_at,
           case when b.starts_at > now() + interval '2 hours' then 'day' else 'hour' end as kind
      from public.bookings b
     where b.status = 'confirmed'
       and ((b.starts_at between now() + interval '23 hours' and now() + interval '24 hours')
         or (b.kind = 'appointment' and b.starts_at between now() + interval '1 minute' and now() + interval '60 minutes'))
  ), fresh as (
    insert into public.call_reminders (booking_id, kind)
    select id, kind from due on conflict do nothing returning booking_id, kind
  )
  select coalesce(json_agg(json_build_object('booking', d.id, 'user', d.user_id, 'bkind', d.bkind, 'doctor', d.doctor,
                                             'starts_at', d.starts_at, 'kind', d.kind)), '[]'::json)
    into out from due d join fresh f on f.booking_id = d.id and f.kind = d.kind;
  return out;
end $function$;
revoke all on function public.due_visit_reminders(text) from public;
grant execute on function public.due_visit_reminders(text) to anon, authenticated;
