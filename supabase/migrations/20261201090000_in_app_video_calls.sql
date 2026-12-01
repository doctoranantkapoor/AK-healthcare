-- In-app video calls (WhatsApp-style ringing), push notifications and owner-only call recordings.
--
-- Rules enforced here (not only in the app):
--  * a patient can start a call only for their own CONFIRMED VIDEO booking, from 10 minutes before
--    the booked time until 60 minutes after it, and only after agreeing to the recording;
--  * once the doctor ends an answered call ("final"), that booking can never ring again;
--  * only the two owner accounts can answer calls and watch or delete recordings;
--  * push targets and reminders are readable only by the server (checked with the server secret).

create or replace function public.is_owner() returns boolean language sql stable set search_path = '' as $$
  select lower(coalesce(auth.jwt() ->> 'email', '')) in ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com')
$$;
revoke all on function public.is_owner() from public, anon;
grant execute on function public.is_owner() to authenticated;

create or replace function public.server_ok(p_secret text) returns boolean language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.app_secret where name = 'pay'
                 and hash = encode(extensions.digest(coalesce(p_secret, ''), 'sha256'), 'hex'))
$$;
revoke all on function public.server_ok(text) from public, anon, authenticated;

-- ---------------------------------------------------------------- calls
create table public.calls (
  id bigint generated always as identity primary key,
  booking_id bigint not null references public.bookings(id) on delete cascade,
  patient_id uuid not null references auth.users(id) on delete cascade,
  patient_name text,
  doctor text not null check (doctor in ('anil', 'sid')),
  status text not null default 'ringing' check (status in ('ringing', 'active', 'ended', 'missed', 'declined', 'cancelled')),
  final boolean not null default false,
  consent_at timestamptz not null,
  created_at timestamptz not null default now(),
  answered_at timestamptz,
  answered_by uuid references auth.users(id),
  ended_at timestamptz,
  ended_by text check (ended_by in ('patient', 'doctor', 'timeout')),
  sdp_ver int not null default 0,
  offer_sdp text check (offer_sdp is null or length(offer_sdp) <= 20000),
  answer_sdp text check (answer_sdp is null or length(answer_sdp) <= 20000),
  rec_mime text,
  rec_chunks int not null default 0,
  rec_bytes bigint not null default 0,
  rec_secs int
);
create index calls_booking_idx on public.calls (booking_id, id desc);
create index calls_status_idx on public.calls (status, created_at desc);
alter table public.calls enable row level security;
create policy calls_read on public.calls for select to authenticated
  using (patient_id = (select auth.uid()) or public.is_staff());
revoke all on public.calls from anon, authenticated;
grant select on public.calls to authenticated;

-- which doctor a booking belongs to
create or replace function public.booking_doctor(p_doctor text) returns text language sql immutable set search_path = '' as $$
  select case when p_doctor ilike '%siddharth%' then 'sid' else 'anil' end
$$;

-- close calls that rang too long or were left open
create or replace function public.call_tidy() returns void language sql security definer set search_path = '' as $$
  update public.calls set status = 'missed', ended_at = now(), ended_by = 'timeout'
   where status = 'ringing' and created_at < now() - interval '60 seconds';
  update public.calls set status = 'ended', ended_at = now(), ended_by = 'timeout'
   where status = 'active' and answered_at < now() - interval '3 hours';
$$;
revoke all on function public.call_tidy() from public, anon, authenticated;

create or replace function public.call_start(p_booking bigint, p_consent boolean) returns json
language plpgsql security definer set search_path = '' as $$
declare b record; c record; nid bigint;
begin
  if auth.uid() is null then return json_build_object('error', 'signin'); end if;
  perform public.call_tidy();
  select * into b from public.bookings where id = p_booking;
  if not found or b.user_id <> auth.uid() then return json_build_object('error', 'notfound'); end if;
  if b.kind <> 'video' or b.status <> 'confirmed' then return json_build_object('error', 'notconfirmed'); end if;
  if now() < b.starts_at - interval '10 minutes' then return json_build_object('error', 'early'); end if;
  if now() > b.starts_at + interval '60 minutes' then return json_build_object('error', 'late'); end if;
  if exists (select 1 from public.calls where booking_id = p_booking and final) then return json_build_object('error', 'done'); end if;
  if not coalesce(p_consent, false) then return json_build_object('error', 'consent'); end if;
  select * into c from public.calls where booking_id = p_booking and status in ('ringing', 'active') order by id desc limit 1;
  if found then return json_build_object('id', c.id, 'status', c.status); end if;
  insert into public.calls (booking_id, patient_id, patient_name, doctor, consent_at)
  values (p_booking, auth.uid(), b.patient_name, public.booking_doctor(b.doctor), now()) returning id into nid;
  return json_build_object('id', nid, 'status', 'ringing', 'new', true);
end $$;

create or replace function public.call_poll(p_call bigint) returns json
language plpgsql security definer set search_path = '' as $$
declare c record;
begin
  perform public.call_tidy();
  select * into c from public.calls where id = p_call;
  if not found or not (c.patient_id = auth.uid() or public.is_owner()) then return json_build_object('error', 'notfound'); end if;
  return json_build_object('id', c.id, 'status', c.status, 'final', c.final, 'ver', c.sdp_ver,
    'offer', c.offer_sdp, 'answer', c.answer_sdp, 'mine', c.answered_by = auth.uid(),
    'patient', c.patient_name, 'doctor', c.doctor, 'booking', c.booking_id);
end $$;

create or replace function public.call_answer(p_call bigint) returns json
language plpgsql security definer set search_path = '' as $$
declare c record;
begin
  if not public.is_owner() then return json_build_object('error', 'notallowed'); end if;
  perform public.call_tidy();
  select * into c from public.calls where id = p_call for update;
  if not found then return json_build_object('error', 'notfound'); end if;
  if c.status = 'active' and c.answered_by = auth.uid() then return json_build_object('ok', true); end if;
  if c.status = 'active' then return json_build_object('error', 'taken'); end if;
  if c.status <> 'ringing' then return json_build_object('error', 'gone'); end if;
  update public.calls set status = 'active', answered_by = auth.uid(), answered_at = now() where id = p_call;
  return json_build_object('ok', true);
end $$;

create or replace function public.call_offer(p_call bigint, p_sdp text) returns int
language plpgsql security definer set search_path = '' as $$
declare v int;
begin
  update public.calls set offer_sdp = p_sdp, answer_sdp = null, sdp_ver = sdp_ver + 1
   where id = p_call and status = 'active' and answered_by = auth.uid() returning sdp_ver into v;
  return v;
end $$;

create or replace function public.call_answer_sdp(p_call bigint, p_sdp text, p_ver int) returns boolean
language plpgsql security definer set search_path = '' as $$
begin
  update public.calls set answer_sdp = p_sdp
   where id = p_call and status = 'active' and patient_id = auth.uid() and sdp_ver = p_ver and offer_sdp is not null;
  return found;
end $$;

-- the patient asks for a fresh connection (after a reload or a network drop)
create or replace function public.call_reset(p_call bigint) returns boolean
language plpgsql security definer set search_path = '' as $$
begin
  update public.calls set offer_sdp = null, answer_sdp = null, sdp_ver = sdp_ver + 1
   where id = p_call and status = 'active' and patient_id = auth.uid();
  return found;
end $$;

create or replace function public.call_end(p_call bigint) returns json
language plpgsql security definer set search_path = '' as $$
declare c record;
begin
  select * into c from public.calls where id = p_call for update;
  if not found then return json_build_object('error', 'notfound'); end if;
  if c.patient_id = auth.uid() then
    update public.calls set status = case when status = 'ringing' then 'cancelled' else 'ended' end,
      ended_at = now(), ended_by = 'patient' where id = p_call and status in ('ringing', 'active');
  elsif public.is_owner() then
    update public.calls set status = case when status = 'ringing' then 'declined' else 'ended' end,
      final = (status = 'active'), ended_at = now(), ended_by = 'doctor' where id = p_call and status in ('ringing', 'active');
  else
    return json_build_object('error', 'notallowed');
  end if;
  return json_build_object('ok', true);
end $$;

create or replace function public.call_rec(p_call bigint, p_mime text, p_chunks int, p_bytes bigint, p_secs int) returns boolean
language plpgsql security definer set search_path = '' as $$
begin
  update public.calls set rec_mime = left(p_mime, 60), rec_chunks = greatest(rec_chunks, p_chunks),
    rec_bytes = greatest(rec_bytes, p_bytes), rec_secs = greatest(coalesce(rec_secs, 0), p_secs)
   where id = p_call and answered_by = auth.uid();
  return found;
end $$;

create or replace function public.call_rec_deleted(p_call bigint) returns boolean
language plpgsql security definer set search_path = '' as $$
begin
  if not public.is_owner() then return false; end if;
  update public.calls set rec_chunks = 0, rec_bytes = 0, rec_secs = null, rec_mime = null where id = p_call;
  return found;
end $$;

do $$ declare f text; begin
  foreach f in array array['call_start(bigint, boolean)', 'call_poll(bigint)', 'call_answer(bigint)', 'call_offer(bigint, text)',
    'call_answer_sdp(bigint, text, integer)', 'call_reset(bigint)', 'call_end(bigint)',
    'call_rec(bigint, text, integer, bigint, integer)', 'call_rec_deleted(bigint)'] loop
    execute format('revoke all on function public.%s from public, anon', f);
    execute format('grant execute on function public.%s to authenticated', f);
  end loop;
end $$;

-- ---------------------------------------------------------------- push subscriptions
create table public.push_subs (
  id bigint generated always as identity primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  email text not null,
  endpoint text not null unique check (endpoint like 'https://%' and length(endpoint) <= 1000),
  p256dh text not null check (length(p256dh) <= 200),
  auth text not null check (length(auth) <= 100),
  created_at timestamptz not null default now()
);
alter table public.push_subs enable row level security;
create policy push_own_read on public.push_subs for select to authenticated using (user_id = (select auth.uid()));
create policy push_own_delete on public.push_subs for delete to authenticated using (user_id = (select auth.uid()));
revoke all on public.push_subs from anon, authenticated;
grant select, delete on public.push_subs to authenticated;

create or replace function public.push_save(p_endpoint text, p_p256dh text, p_auth text) returns boolean
language plpgsql security definer set search_path = '' as $$
begin
  if auth.uid() is null then return false; end if;
  delete from public.push_subs where endpoint = p_endpoint;
  insert into public.push_subs (user_id, email, endpoint, p256dh, auth)
  values (auth.uid(), lower(coalesce(auth.jwt() ->> 'email', '')), p_endpoint, p_p256dh, p_auth);
  return true;
end $$;
revoke all on function public.push_save(text, text, text) from public, anon;
grant execute on function public.push_save(text, text, text) to authenticated;

-- server only: who to notify. p_who = 'owners' or a user id.
create or replace function public.push_targets(p_secret text, p_who text)
returns table (endpoint text, p256dh text, auth text) language plpgsql security definer set search_path = '' as $$
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  if p_who = 'owners' then
    return query select s.endpoint, s.p256dh, s.auth from public.push_subs s
      where s.email in ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com');
  else
    return query select s.endpoint, s.p256dh, s.auth from public.push_subs s where s.user_id::text = p_who;
  end if;
end $$;

create or replace function public.push_gone(p_secret text, p_endpoint text) returns void
language plpgsql security definer set search_path = '' as $$
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  delete from public.push_subs where endpoint = p_endpoint;
end $$;

-- ---------------------------------------------------------------- reminders
create table public.call_reminders (
  booking_id bigint not null references public.bookings(id) on delete cascade,
  kind text not null check (kind in ('soon', 'now')),
  sent_at timestamptz not null default now(),
  primary key (booking_id, kind)
);
alter table public.call_reminders enable row level security;
revoke all on public.call_reminders from anon, authenticated;

-- server only: confirmed video calls starting in ~10 minutes ('soon') or now ('now'); marks them as sent
create or replace function public.due_reminders(p_secret text) returns json
language plpgsql security definer set search_path = '' as $$
declare out json;
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  with due as (
    select b.id, b.user_id, b.patient_name, b.doctor, b.starts_at,
           case when b.starts_at <= now() + interval '1 minute' then 'now' else 'soon' end as kind
      from public.bookings b
     where b.kind = 'video' and b.status = 'confirmed'
       and b.starts_at between now() - interval '5 minutes' and now() + interval '11 minutes'
  ), fresh as (
    insert into public.call_reminders (booking_id, kind)
    select id, kind from due on conflict do nothing returning booking_id, kind
  )
  select coalesce(json_agg(json_build_object('booking', d.id, 'user', d.user_id, 'patient', d.patient_name,
         'doctor', d.doctor, 'starts_at', d.starts_at, 'kind', d.kind)), '[]'::json) into out
    from due d join fresh f on f.booking_id = d.id and f.kind = d.kind;
  return out;
end $$;

do $$ declare f text; begin
  foreach f in array array['push_targets(text, text)', 'push_gone(text, text)', 'due_reminders(text)'] loop
    execute format('revoke all on function public.%s from public', f);
    execute format('grant execute on function public.%s to anon, authenticated', f);
  end loop;
end $$;

-- ---------------------------------------------------------------- recordings (private; owners only)
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('call-recordings', 'call-recordings', false, 10485760, array['video/webm', 'video/mp4', 'audio/webm', 'audio/mp4'])
on conflict (id) do nothing;

create policy "call recording upload by answering owner" on storage.objects for insert to authenticated
  with check (bucket_id = 'call-recordings' and exists (
    select 1 from public.calls c where c.id::text = (storage.foldername(name))[1] and c.answered_by = (select auth.uid())));
create policy "call recordings owners read" on storage.objects for select to authenticated
  using (bucket_id = 'call-recordings' and public.is_owner());
create policy "call recordings owners delete" on storage.objects for delete to authenticated
  using (bucket_id = 'call-recordings' and public.is_owner());
