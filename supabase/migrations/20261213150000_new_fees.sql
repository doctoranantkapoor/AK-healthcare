-- New fees (owner 2026-12-13): Dr. Anil Kapoor video call 1500, clinic appointment 1000;
-- Dr. Siddharth Kapoor video call 500 (video calls with him are new), clinic appointment 250.
-- A video call booked from outside India stays 2500 with either doctor.
--
-- 1. Every NEW booking must carry one of today's fees (checked before the member discount is taken off).
--    The app always sends the full fee; the database picks nothing itself, it only refuses a wrong one.
create or replace function public.bookings_insert_guard() returns trigger language plpgsql security definer set search_path = '' as $$
begin
  if not ((new.kind = 'video' and new.doctor = 'Dr. Anil Kapoor' and new.amount in (1500, 2500))
       or (new.kind = 'video' and new.doctor = 'Dr. Siddharth Kapoor' and new.amount in (500, 2500))
       or (new.kind = 'appointment' and new.doctor = 'Dr. Anil Kapoor' and new.amount = 1000)
       or (new.kind = 'appointment' and new.doctor = 'Dr. Siddharth Kapoor' and new.amount = 250)) then
    raise exception 'That fee is not right for this booking';
  end if;
  new.pay_id := null; new.pay_order_id := null; new.paid_at := null;
  new.member_discount := public.member_discount(new.user_id);
  if new.member_discount > 0 then
    new.amount := round(new.amount * (100 - new.member_discount) / 100.0);
  end if;
  return new;
end $$;
revoke all on function public.bookings_insert_guard() from public, anon, authenticated;

-- 2. The row check allows today's fees and the old ones (video 1200, Dr. Siddharth clinic 900), so bookings made
--    before 13 Dec 2026 stay valid when they are paid, moved or cancelled. Patients can't change an amount
--    (bookings_guard), so the old fees can't be used for a new booking.
alter table public.bookings drop constraint bookings_amount_check;
alter table public.bookings add constraint bookings_amount_check check (
  (kind = 'video' and doctor = 'Dr. Anil Kapoor'
    and amount in (round(1500 * (100 - member_discount) / 100.0), round(2500 * (100 - member_discount) / 100.0),
                   round(1200 * (100 - member_discount) / 100.0)))
  or (kind = 'video' and doctor = 'Dr. Siddharth Kapoor'
    and amount in (round(500 * (100 - member_discount) / 100.0), round(2500 * (100 - member_discount) / 100.0)))
  or (kind = 'appointment' and doctor = 'Dr. Anil Kapoor' and amount = round(1000 * (100 - member_discount) / 100.0))
  or (kind = 'appointment' and doctor = 'Dr. Siddharth Kapoor'
    and amount in (round(250 * (100 - member_discount) / 100.0), round(900 * (100 - member_discount) / 100.0)))
);
