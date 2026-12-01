-- chat with a doctor is unlocked by any PAID, not-cancelled booking (physical appointment OR video call) with THAT doctor only
create or replace function public.chat_unlocked(p uuid, d text) returns boolean language sql stable security definer set search_path = '' as $$
  select exists (
    select 1 from public.bookings b
    where b.user_id = p and b.kind in ('appointment','video') and b.paid_at is not null and b.status <> 'cancelled'
      and ((d = 'anil' and b.doctor ilike '%anil%') or (d = 'sid' and b.doctor ilike '%siddharth%'))
  )
$$;

-- patient may SEND from payment until the end of the booking day (India time); history is always readable
create or replace function public.chat_open(p uuid, d text) returns boolean language sql stable security definer set search_path = '' as $$
  select exists (
    select 1 from public.bookings b
    where b.user_id = p and b.kind in ('appointment','video') and b.paid_at is not null and b.status <> 'cancelled'
      and ((d = 'anil' and b.doctor ilike '%anil%') or (d = 'sid' and b.doctor ilike '%siddharth%'))
      and (b.starts_at at time zone 'Asia/Kolkata')::date >= (now() at time zone 'Asia/Kolkata')::date
  )
$$;