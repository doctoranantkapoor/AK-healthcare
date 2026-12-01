-- Owner's rule: the doctor chat appears only AFTER the appointment (in-person or telehealth video call) has taken
-- place AND it is paid (paid online, or confirmed by the clinic). Only with that appointment's doctor.
-- The patient can send messages for 7 days after the appointment time; the history stays readable; the doctor can reply.

create or replace function public.chat_unlocked(p uuid, d text) returns boolean language sql stable security definer set search_path = '' as $$
  select exists (
    select 1 from public.bookings b
    where b.user_id = p and b.kind in ('appointment','video') and b.status <> 'cancelled'
      and (b.paid_at is not null or b.status = 'confirmed')
      and b.starts_at <= now()
      and ((d = 'anil' and b.doctor ilike '%anil%') or (d = 'sid' and b.doctor ilike '%siddharth%'))
  )
$$;

create or replace function public.chat_open(p uuid, d text) returns boolean language sql stable security definer set search_path = '' as $$
  select exists (
    select 1 from public.bookings b
    where b.user_id = p and b.kind in ('appointment','video') and b.status <> 'cancelled'
      and (b.paid_at is not null or b.status = 'confirmed')
      and b.starts_at <= now() and now() <= b.starts_at + interval '7 days'
      and ((d = 'anil' and b.doctor ilike '%anil%') or (d = 'sid' and b.doctor ilike '%siddharth%'))
  )
$$;
