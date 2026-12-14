-- Tap-a-time booking (2026-12-14, after comparing with Practo, Apollo 24|7, Zocdoc and Doctolib, which all show a
-- row of days and free times instead of a date box).
--
-- 1. busy_times(): the times the doctors are already booked, so the app can grey them out and show "Next free".
--    Only the doctor and the start time come back: never who booked, the kind, the fee or the booking's id.
--    A booking waiting for payment holds its time for 30 minutes after it was made; after that the time is free again.
--    p_except leaves one booking out (the one being moved, or the one being paid).
create or replace function public.busy_times(p_except bigint default null)
 returns table (doctor text, starts_at timestamptz)
 language sql stable security definer set search_path to ''
as $function$
  select b.doctor, b.starts_at
  from public.bookings b
  where b.status <> 'cancelled'
    and (b.status <> 'awaiting_payment' or b.created_at > now() - interval '30 minutes')
    and b.starts_at > now() - interval '15 minutes'
    and b.starts_at < now() + interval '92 days'
    and (p_except is null or b.id <> p_except)
  order by b.starts_at
$function$;
revoke all on function public.busy_times(bigint) from public;
grant execute on function public.busy_times(bigint) to anon, authenticated;

-- 2. No double booking: a doctor can't have two bookings that start less than 15 minutes apart (video calls are
--    10 minutes). And (owner 2026-12-14) a patient can book only today, tomorrow or the day after, and only at
--    11:00, 11:30 AM, 12:00, 12:30, 1:00, 3:00, 3:30, 4:00, 4:30 or 5:00 PM India time.
--    Checked when a booking is made or moved to a new time; paying or confirming never checks again,
--    so a payment can't fail here. Staff (reception, owners) may still put two bookings together on purpose.
--    The advisory lock makes two patients pressing "Book" at the same moment wait for each other.
create or replace function public.bookings_no_clash()
 returns trigger language plpgsql security definer set search_path to ''
as $function$
begin
  if new.status = 'cancelled' then return new; end if;
  if tg_op = 'UPDATE' and new.starts_at = old.starts_at and new.doctor = old.doctor then return new; end if;
  if public.is_staff() then return new; end if;
  -- owner 2026-12-14: patients book only today, tomorrow or the day after (India dates)
  if (new.starts_at at time zone 'Asia/Kolkata')::date > (now() at time zone 'Asia/Kolkata')::date + 2 then
    raise exception 'You can book only today, tomorrow or the day after.';
  end if;
  -- owner 2026-12-14: only 10 times a day, 11 AM to 1 PM and 3 to 5 PM (India time); same list as ak_slots.TIMES
  if to_char(new.starts_at at time zone 'Asia/Kolkata', 'HH24:MI') not in
     ('11:00', '11:30', '12:00', '12:30', '13:00', '15:00', '15:30', '16:00', '16:30', '17:00') then
    raise exception 'Please tap one of the times shown: today, tomorrow or the day after, 11 AM to 1 PM or 3 to 5 PM.';
  end if;
  perform pg_advisory_xact_lock(hashtext('ak-booking:' || new.doctor));
  if exists (
    select 1 from public.bookings b
    where b.doctor = new.doctor and b.id <> new.id and b.status <> 'cancelled'
      and (b.status <> 'awaiting_payment' or b.created_at > now() - interval '30 minutes')
      and b.starts_at > new.starts_at - interval '15 minutes'
      and b.starts_at < new.starts_at + interval '15 minutes'
  ) then
    raise exception 'That time is already booked. Please pick another time.';
  end if;
  return new;
end $function$;
revoke all on function public.bookings_no_clash() from public, anon, authenticated;
drop trigger if exists bookings_no_clash on public.bookings;
create trigger bookings_no_clash before insert or update of starts_at, doctor on public.bookings
  for each row execute function public.bookings_no_clash();

create index if not exists bookings_doctor_starts_idx on public.bookings (doctor, starts_at);
