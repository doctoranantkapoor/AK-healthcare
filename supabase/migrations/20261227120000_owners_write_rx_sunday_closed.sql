-- Owner 2026-12-27, two answers ("1 yes and 2 yes"):
-- 1. Every owner account may write a prescription. A doctor writes it as themselves and changes only their own (as
--    before). An owner who is not a doctor (Dr. Anant Kapoor, Chandni Kapoor) writes it in the booked doctor's name and
--    may change it. The database keeps who typed it last (written_by, writer); the patient sees the doctor's name.
-- 2. The clinic is closed on Sunday (its paper pad says "रविवार बन्द"): patients can't book, or move a booking, X-ray or
--    ultrasound to a Sunday (India date). Staff still can (owner 2026-12-14: reception may book any day and any time).
--    Bookings already made for a Sunday stay as they are.

-- ------------------------------------------------------------------ 1. prescriptions
alter table public.visit_notes
  add column written_by uuid,                                    -- the account that typed it last (auth.uid())
  add column writer text check (char_length(writer) <= 80);      -- that account's name (owner_name)

create or replace function public.visit_notes_stamp()
 returns trigger language plpgsql set search_path to ''
as $function$
declare
  me text := public.staff_doctor();
  bdoc text;
begin
  if tg_op = 'INSERT' then
    select b.user_id, case when b.doctor ilike '%siddharth%' then 'sid' when b.doctor ilike '%anil%' then 'anil' end
      into new.user_id, bdoc
      from public.bookings b where b.id = new.booking_id;
    -- a doctor writes as themselves; an owner who is not a doctor writes in the booked doctor's name
    new.doctor := coalesce(me, case when public.is_owner() then bdoc end);
    if new.doctor is null then raise exception 'Only the clinic doctors can write visit notes'; end if;
    if new.user_id is null then raise exception 'Booking not found'; end if;
    new.created_at := now();
    new.updated_at := now();
    new.follow_up_sent := false;
    new.written_by := auth.uid();
    new.writer := public.owner_name(auth.jwt() ->> 'email');
  else
    new.booking_id := old.booking_id; new.user_id := old.user_id; new.doctor := old.doctor; new.created_at := old.created_at;
    if new.follow_up is distinct from old.follow_up then new.follow_up_sent := false; end if;
    -- marking a follow-up reminder as sent is not an edit of the notes
    if (new.complaint, new.diagnosis, new.medicines, new.tests, new.advice, new.follow_up, new.care)
       is distinct from (old.complaint, old.diagnosis, old.medicines, old.tests, old.advice, old.follow_up, old.care) then
      new.updated_at := now();
      new.written_by := auth.uid();
      new.writer := public.owner_name(auth.jwt() ->> 'email');
    else
      new.updated_at := old.updated_at;
      new.written_by := old.written_by;
      new.writer := old.writer;
    end if;
  end if;
  return new;
end $function$;

drop policy "clinic doctors write notes" on public.visit_notes;
create policy "clinic owners write notes" on public.visit_notes
  for insert to authenticated
  with check ((select public.is_owner()) and (doctor = (select public.staff_doctor()) or (select public.staff_doctor()) is null));
drop policy "the writing doctor changes them" on public.visit_notes;
create policy "the doctor or an owner who is not a doctor changes them" on public.visit_notes
  for update to authenticated
  using (doctor = (select public.staff_doctor()) or ((select public.is_owner()) and (select public.staff_doctor()) is null))
  with check (doctor = (select public.staff_doctor()) or ((select public.is_owner()) and (select public.staff_doctor()) is null));

-- ------------------------------------------------------------------ 2. closed on Sunday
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
  -- owner 2026-12-27: the clinic is closed on Sunday (same rule as ak_slots.CLOSED)
  if extract(isodow from (new.starts_at at time zone 'Asia/Kolkata')) = 7 then
    raise exception 'The clinic is closed on Sunday. Please pick another day.';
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

create or replace function public.scan_bookings_guard()
 returns trigger language plpgsql security definer set search_path to ''
as $function$
declare
  ist timestamp := new.starts_at at time zone 'Asia/Kolkata';
  today date := (now() at time zone 'Asia/Kolkata')::date;
  staff boolean := public.is_staff();
begin
  if tg_op = 'INSERT' then
    new.user_id := auth.uid();
    new.status := 'requested';
    new.clinic_note := null;
    new.created_at := now();
    new.updated_at := now();
    if new.kind <> 'ultrasound' then new.pregnancy := false; end if;
    if ist::date > today + 2 then
      raise exception 'You can book only today, tomorrow or the day after.';
    end if;
    -- owner 2026-12-27: the clinic is closed on Sunday
    if extract(isodow from ist) = 7 and not staff then
      raise exception 'The clinic is closed on Sunday. Please pick another day.';
    end if;
    if new.starts_at < now() + interval '10 minutes'
       or to_char(ist, 'HH24:MI') not in ('11:00', '11:30', '12:00', '12:30', '13:00', '15:00', '15:30', '16:00', '16:30', '17:00') then
      raise exception 'Please tap one of the times shown: today, tomorrow or the day after, 11 AM to 1 PM or 3 to 5 PM.';
    end if;
    if (select count(*) from public.scan_bookings s
         where s.user_id = new.user_id and s.status = 'requested' and s.starts_at > now()) >= 3 then
      raise exception 'You already have 3 times waiting for the clinic. Please wait until the clinic confirms them.';
    end if;
  else
    new.updated_at := now();
    if not staff then
      -- a patient may only cancel their own time, before it is done
      if new.status <> 'cancelled' or old.status not in ('requested', 'confirmed')
         or new.starts_at <> old.starts_at or new.clinic_note is distinct from old.clinic_note then
        raise exception 'Only the clinic can change this.';
      end if;
      return new;
    end if;
  end if;
  if new.status in ('requested', 'confirmed') then
    perform pg_advisory_xact_lock(hashtext('scan:' || new.kind));
    if exists (select 1 from public.scan_bookings s
                where s.kind = new.kind and s.starts_at = new.starts_at and s.status in ('requested', 'confirmed')
                  and s.id is distinct from new.id) then
      raise exception 'That time is already taken. Please pick another time.';
    end if;
  end if;
  return new;
end $function$;
-- scan_bookings_guard stays callable only as a trigger (as in 20261215090000)
revoke execute on function public.scan_bookings_guard() from public, anon, authenticated;
