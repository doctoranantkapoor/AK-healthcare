-- Doctor chat (owner's rules, 1 Dec 2026): a patient can chat only with the doctor(s) they had a paid or confirmed
-- appointment or telehealth video call with: Dr. Anil Kapoor -> only Dr. Anil; Dr. Siddharth Kapoor -> only Dr. Siddharth;
-- both -> both. Text and voice messages. (Tables, bucket and the base policies come from the doctor_chat migrations.)

-- the two owner accounts always count as clinic staff, even if the staff list is edited
create or replace function public.is_staff() returns boolean
language sql stable security definer set search_path = public as $$
  select lower(coalesce(auth.jwt() ->> 'email', '')) in ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com')
      or exists (select 1 from public.staff where email = lower(coalesce(auth.jwt() ->> 'email', '')));
$$;

-- a booking counts once it is paid online OR confirmed by the clinic (UPI payments are confirmed by hand)
create or replace function public.chat_unlocked(p uuid, d text) returns boolean language sql stable security definer set search_path = '' as $$
  select exists (
    select 1 from public.bookings b
    where b.user_id = p and b.kind in ('appointment','video') and b.status <> 'cancelled'
      and (b.paid_at is not null or b.status = 'confirmed')
      and ((d = 'anil' and b.doctor ilike '%anil%') or (d = 'sid' and b.doctor ilike '%siddharth%'))
  )
$$;

-- the patient may send from payment until the end of the booking day (India time); history is always readable
create or replace function public.chat_open(p uuid, d text) returns boolean language sql stable security definer set search_path = '' as $$
  select exists (
    select 1 from public.bookings b
    where b.user_id = p and b.kind in ('appointment','video') and b.status <> 'cancelled'
      and (b.paid_at is not null or b.status = 'confirmed')
      and ((d = 'anil' and b.doctor ilike '%anil%') or (d = 'sid' and b.doctor ilike '%siddharth%'))
      and (b.starts_at at time zone 'Asia/Kolkata')::date >= (now() at time zone 'Asia/Kolkata')::date
  )
$$;

-- server only: notify a doctor's own phones (by account email), not every owner
create or replace function public.push_targets(p_secret text, p_who text)
returns table (endpoint text, p256dh text, auth text) language plpgsql security definer set search_path = '' as $$
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  if p_who = 'owners' then
    return query select s.endpoint, s.p256dh, s.auth from public.push_subs s
      where s.email in ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com');
  elsif p_who like '%@%' then
    return query select s.endpoint, s.p256dh, s.auth from public.push_subs s where s.email = lower(p_who);
  else
    return query select s.endpoint, s.p256dh, s.auth from public.push_subs s where s.user_id::text = p_who;
  end if;
end $$;

-- what each person has read, for unread counts
create table if not exists public.chat_reads (
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  patient_id uuid not null,
  doctor text not null check (doctor in ('anil', 'sid')),
  last_id bigint not null default 0,
  primary key (user_id, patient_id, doctor)
);
alter table public.chat_reads enable row level security;
create policy chat_reads_own on public.chat_reads for all to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
revoke all on public.chat_reads from anon, authenticated;
grant select, insert, update on public.chat_reads to authenticated;
