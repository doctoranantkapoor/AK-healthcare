-- Pay later (owner 2026-12-15): "in appointments there should be cash on clinic visit", and video calls are booked
-- without paying in the app: the patient phones the clinic, the clinic confirms.
-- bookings.pay_later = the booking was confirmed before any payment. Set only by
--   * choose_cash(): the patient picks "Pay cash at the clinic" for a clinic visit (confirmed at once), or
--   * clinic staff confirming a booking that has no payment (a video call confirmed on the phone).
-- Such a booking counts as paid (doctor chat, stars, receipt) only after staff tap "Payment received" (paid_at).

alter table public.bookings add column if not exists pay_later boolean not null default false;

-- a new booking never starts as "pay later"
create or replace function public.bookings_insert_guard()
 returns trigger
 language plpgsql
 security definer
 set search_path to ''
as $function$
begin
  if not ((new.kind = 'video' and new.doctor = 'Dr. Anil Kapoor' and new.amount in (1500, 2500))
       or (new.kind = 'video' and new.doctor = 'Dr. Siddharth Kapoor' and new.amount in (500, 2500))
       or (new.kind = 'appointment' and new.doctor = 'Dr. Anil Kapoor' and new.amount = 1000)
       or (new.kind = 'appointment' and new.doctor = 'Dr. Siddharth Kapoor' and new.amount = 250)) then
    raise exception 'That fee is not right for this booking';
  end if;
  new.pay_id := null; new.pay_order_id := null; new.paid_at := null; new.pay_later := false;
  new.member_discount := public.member_discount(new.user_id);
  if new.member_discount > 0 then
    new.amount := round(new.amount * (100 - new.member_discount) / 100.0);
  end if;
  return new;
end $function$;

-- patients may not set pay_later themselves (only through choose_cash)
create or replace function public.bookings_guard()
 returns trigger
 language plpgsql
 set search_path to 'public'
as $function$
begin
  new.updated_at := now();
  if current_setting('app.pay_ok', true) = 'on' then return new; end if;
  if public.is_staff() then return new; end if;
  if new.user_id <> old.user_id or new.amount <> old.amount or new.kind <> old.kind or new.doctor <> old.doctor or new.room is distinct from old.room
     or new.pay_id is distinct from old.pay_id or new.pay_order_id is distinct from old.pay_order_id or new.paid_at is distinct from old.paid_at
     or new.member_discount <> old.member_discount or new.pay_later is distinct from old.pay_later then
    raise exception 'That change is not allowed';
  end if;
  if new.status = 'confirmed' and old.status <> 'confirmed' then
    raise exception 'A booking is confirmed only after the payment is verified';
  end if;
  if old.status = 'cancelled' and new.status <> 'cancelled' then
    raise exception 'This booking is cancelled';
  end if;
  if new.status = 'awaiting_confirmation' and old.status not in ('awaiting_payment','awaiting_confirmation') then
    raise exception 'That change is not allowed';
  end if;
  if new.status = 'awaiting_payment' and old.status <> 'awaiting_payment' then
    raise exception 'That change is not allowed';
  end if;
  if old.status = 'confirmed' and new.utr is distinct from old.utr then
    raise exception 'That change is not allowed';
  end if;
  return new;
end $function$;

-- The patient picks "Pay cash at the clinic" for an own, unpaid clinic visit: confirmed now, paid at reception.
-- Returns 'ok', 'taken' (someone else booked this time while it waited unpaid), 'past', or 'no'.
create or replace function public.choose_cash(p_booking bigint)
 returns text
 language plpgsql
 security definer
 set search_path to ''
as $function$
declare b public.bookings;
begin
  select * into b from public.bookings where id = p_booking for update;
  if not found or b.user_id is distinct from (select auth.uid()) or b.kind <> 'appointment' then return 'no'; end if;
  if b.status = 'confirmed' and b.pay_later then return 'ok'; end if;
  if b.status <> 'awaiting_payment' then return 'no'; end if;
  if b.starts_at <= now() then return 'past'; end if;
  -- the same check as bookings_no_clash: an unpaid booking holds its time only 30 minutes
  perform pg_advisory_xact_lock(hashtext('ak-booking:' || b.doctor));
  if exists (
    select 1 from public.bookings o
    where o.doctor = b.doctor and o.id <> b.id and o.status <> 'cancelled'
      and (o.status <> 'awaiting_payment' or o.created_at > now() - interval '30 minutes')
      and o.starts_at > b.starts_at - interval '15 minutes'
      and o.starts_at < b.starts_at + interval '15 minutes'
  ) then
    return 'taken';
  end if;
  perform set_config('app.pay_ok', 'on', true);
  update public.bookings set status = 'confirmed', pay_later = true where id = b.id;
  perform set_config('app.pay_ok', 'off', true);
  return 'ok';
end $function$;
revoke all on function public.choose_cash(bigint) from public, anon;
grant execute on function public.choose_cash(bigint) to authenticated;

-- "paid" everywhere = paid online/at reception (paid_at), or confirmed by the clinic without a pay-later promise
create or replace function public.chat_unlocked(p uuid, d text)
 returns boolean
 language sql
 stable security definer
 set search_path to ''
as $function$
  select exists (
    select 1 from public.bookings b
    where b.user_id = p and b.kind in ('appointment','video') and b.status <> 'cancelled'
      and (b.paid_at is not null or (b.status = 'confirmed' and not b.pay_later))
      and b.starts_at <= now()
      and ((d = 'anil' and b.doctor ilike '%anil%') or (d = 'sid' and b.doctor ilike '%siddharth%'))
  )
$function$;

create or replace function public.chat_open(p uuid, d text)
 returns boolean
 language sql
 stable security definer
 set search_path to ''
as $function$
  select exists (
    select 1 from public.bookings b
    where b.user_id = p and b.kind in ('appointment','video') and b.status <> 'cancelled'
      and (b.paid_at is not null or (b.status = 'confirmed' and not b.pay_later))
      and b.starts_at <= now() and now() <= b.starts_at + make_interval(days => public.member_chat_days(p))
      and ((d = 'anil' and b.doctor ilike '%anil%') or (d = 'sid' and b.doctor ilike '%siddharth%'))
  )
$function$;

create or replace function public.due_rate_asks(p_secret text)
 returns json
 language plpgsql
 security definer
 set search_path to ''
as $function$
declare out json;
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  with due as (
    select b.id, b.user_id, b.kind as bkind, b.doctor, b.starts_at
      from public.bookings b
     where b.status <> 'cancelled'
       and (b.paid_at is not null or (b.status = 'confirmed' and not b.pay_later))
       and b.starts_at > now() - interval '48 hours'
       and b.starts_at <= now() - case when b.kind = 'video' then interval '70 minutes' else interval '2 hours' end
       and extract(hour from now() at time zone public.user_tz(b.user_id)) between 9 and 20
       and not exists (select 1 from public.visit_ratings r where r.booking_id = b.id)
       and (b.kind <> 'video'
            or exists (select 1 from public.calls c where c.booking_id = b.id and c.answered_at is not null)
            or exists (select 1 from public.visit_notes n where n.booking_id = b.id))
  ), fresh as (
    insert into public.call_reminders (booking_id, kind)
    select id, 'rate' from due on conflict do nothing returning booking_id
  )
  select coalesce(json_agg(json_build_object('booking', d.id, 'user', d.user_id, 'bkind', d.bkind, 'doctor', d.doctor,
                                             'starts_at', d.starts_at)), '[]'::json)
    into out from due d join fresh f on f.booking_id = d.id;
  return out;
end $function$;

drop policy if exists "patient rates own paid consultation once its time has come" on public.visit_ratings;
create policy "patient rates own paid consultation once its time has come" on public.visit_ratings
  for insert to authenticated
  with check ((user_id = (select auth.uid())) and exists (
    select 1 from public.bookings b
    where b.id = visit_ratings.booking_id and b.user_id = (select auth.uid()) and b.status <> 'cancelled'
      and (b.paid_at is not null or (b.status = 'confirmed' and not b.pay_later))
      and b.starts_at <= now()));
