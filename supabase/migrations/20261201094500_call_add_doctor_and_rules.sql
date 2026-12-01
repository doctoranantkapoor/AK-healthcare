-- Owner's call rules (1 Dec 2026):
--  * only the doctor can end a call (the patient has no end button; an answered call can't be ended by the patient);
--  * the doctor's End ends the consultation for good, the call also ends by itself at 10 minutes;
--  * only the answering doctor can add another doctor (the other owner account) as a third person in the call.
-- Connections: doctor <-> patient uses the calls row; the added doctor connects to both of them (call_guests row,
-- the added doctor makes both offers: *_p = with the patient, *_d = with the answering doctor).

create table if not exists public.call_guests (
  id bigint generated always as identity primary key,
  call_id bigint not null references public.calls(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  name text,
  status text not null default 'invited' check (status in ('invited', 'joined', 'left', 'declined')),
  invited_at timestamptz not null default now(),
  joined_at timestamptz,
  seen timestamptz,
  ver_p int not null default 0,
  offer_p text check (offer_p is null or length(offer_p) <= 20000),
  answer_p text check (answer_p is null or length(answer_p) <= 20000),
  ver_d int not null default 0,
  offer_d text check (offer_d is null or length(offer_d) <= 20000),
  answer_d text check (answer_d is null or length(answer_d) <= 20000),
  unique (call_id, user_id)
);
alter table public.call_guests enable row level security;
revoke all on public.call_guests from anon, authenticated;

create or replace function public.owner_name(p_email text) returns text language sql immutable set search_path = '' as $$
  select case lower(coalesce(p_email, '')) when 'doctoranantkapoor@gmail.com' then 'Dr. Anil Kapoor'
    when 'doctorsiddarthkapoor@gmail.com' then 'Dr. Siddharth Kapoor' else 'Doctor' end
$$;

create or replace function public.call_tidy() returns void language sql security definer set search_path = '' as $$
  update public.calls set status = 'missed', ended_at = now(), ended_by = 'timeout'
   where status = 'ringing' and created_at < now() - interval '60 seconds';
  update public.calls c set status = 'ended', final = true, ended_at = now(), ended_by = 'timeout'
   where c.status = 'active' and public.consult_start(c.booking_id) <= now() - interval '10 minutes';
  update public.calls set status = 'ended', ended_at = now(), ended_by = 'timeout'
   where status = 'active' and (coalesce(doctor_seen, answered_at) < now() - interval '45 seconds'
                                or coalesce(patient_seen, answered_at) < now() - interval '45 seconds');
  update public.call_guests g set status = 'left'
   where g.status in ('invited', 'joined') and (
     (g.status = 'joined' and g.seen < now() - interval '45 seconds')
     or (g.status = 'invited' and g.invited_at < now() - interval '60 seconds')
     or not exists (select 1 from public.calls c where c.id = g.call_id and c.status = 'active'));
$$;
revoke all on function public.call_tidy() from public, anon, authenticated;

create or replace function public.call_poll(p_call bigint) returns json
language plpgsql security definer set search_path = '' as $$
declare c record; cs timestamptz; me record; role text; guests json;
begin
  select * into c from public.calls where id = p_call;
  if not found or not (c.patient_id = auth.uid() or public.is_owner()) then return json_build_object('error', 'notfound'); end if;
  select * into me from public.call_guests where call_id = p_call and user_id = auth.uid();
  if c.status = 'active' and c.patient_id = auth.uid() then
    update public.calls set patient_seen = now() where id = p_call;
  elsif c.status = 'active' and c.answered_by = auth.uid() then
    update public.calls set doctor_seen = now() where id = p_call;
  elsif me.id is not null and me.status = 'joined' then
    update public.call_guests set seen = now() where id = me.id;
  end if;
  perform public.call_tidy();
  select * into c from public.calls where id = p_call;
  select * into me from public.call_guests where call_id = p_call and user_id = auth.uid();
  role := case when c.patient_id = auth.uid() then 'patient' when c.answered_by = auth.uid() then 'doctor'
               when me.id is not null then 'guest' else 'owner' end;
  select coalesce(json_agg(json_build_object('id', g.id, 'name', g.name,
           'ver', case when role = 'patient' then g.ver_p else g.ver_d end,
           'offer', case when role = 'patient' then g.offer_p else g.offer_d end,
           'answer', case when role = 'patient' then g.answer_p else g.answer_d end) order by g.id), '[]'::json)
    into guests from public.call_guests g
   where g.call_id = p_call and g.status = 'joined' and role in ('patient', 'doctor');
  cs := public.consult_start(c.booking_id);
  return json_build_object('id', c.id, 'status', c.status, 'final', c.final, 'ver', c.sdp_ver,
    'offer', case when role in ('patient', 'doctor') then c.offer_sdp end,
    'answer', case when role in ('patient', 'doctor') then c.answer_sdp end,
    'role', role, 'mine', c.answered_by = auth.uid(),
    'patient', c.patient_name, 'doctor', c.doctor, 'booking', c.booking_id, 'guests', guests,
    'me', case when me.id is null then null else json_build_object('status', me.status, 'ver_p', me.ver_p, 'answer_p', me.answer_p,
                                                                     'ver_d', me.ver_d, 'answer_d', me.answer_d) end,
    'left', case when cs is null then null else greatest(0, ceil(extract(epoch from cs + interval '10 minutes' - now())))::int end);
end $$;

-- only the doctor ends a call; the patient can only cancel while it is still ringing
create or replace function public.call_end(p_call bigint) returns json
language plpgsql security definer set search_path = '' as $$
declare c record;
begin
  select * into c from public.calls where id = p_call for update;
  if not found then return json_build_object('error', 'notfound'); end if;
  if c.patient_id = auth.uid() then
    update public.calls set status = 'cancelled', ended_at = now(), ended_by = 'patient' where id = p_call and status = 'ringing';
  elsif public.is_owner() then
    update public.calls set status = case when status = 'ringing' then 'declined' else 'ended' end,
      final = (status = 'active'), ended_at = now(), ended_by = 'doctor' where id = p_call and status in ('ringing', 'active');
  else
    return json_build_object('error', 'notallowed');
  end if;
  return json_build_object('ok', true);
end $$;

-- the answering doctor adds the other owner (doctor) to the call
create or replace function public.call_invite(p_call bigint) returns json
language plpgsql security definer set search_path = '' as $$
declare c record; u record;
begin
  select * into c from public.calls where id = p_call;
  if not found or c.status <> 'active' or c.answered_by <> auth.uid() or not public.is_owner() then
    return json_build_object('error', 'notallowed'); end if;
  select id, email into u from auth.users
   where lower(email) in ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com') and id <> auth.uid() limit 1;
  if not found then return json_build_object('error', 'nobody'); end if;
  insert into public.call_guests (call_id, user_id, name) values (p_call, u.id, public.owner_name(u.email))
  on conflict (call_id, user_id) do update set status = 'invited', invited_at = now(), joined_at = null, seen = null,
    ver_p = public.call_guests.ver_p + 1, offer_p = null, answer_p = null, ver_d = public.call_guests.ver_d + 1, offer_d = null, answer_d = null;
  return json_build_object('ok', true, 'user', u.id, 'name', public.owner_name(u.email));
end $$;

-- calls I am being asked to join right now
create or replace function public.call_invites() returns json
language sql security definer set search_path = '' as $$
  select coalesce(json_agg(json_build_object('id', c.id, 'patient', c.patient_name, 'doctor', c.doctor)), '[]'::json)
    from public.call_guests g join public.calls c on c.id = g.call_id
   where g.user_id = auth.uid() and g.status = 'invited' and g.invited_at > now() - interval '60 seconds' and c.status = 'active'
$$;

create or replace function public.call_join(p_call bigint) returns json
language plpgsql security definer set search_path = '' as $$
declare g record;
begin
  perform public.call_tidy();
  select * into g from public.call_guests where call_id = p_call and user_id = auth.uid() for update;
  if not found or g.status not in ('invited', 'joined') then return json_build_object('error', 'gone'); end if;
  update public.call_guests set status = 'joined', joined_at = coalesce(joined_at, now()), seen = now() where id = g.id;
  return json_build_object('ok', true);
end $$;

create or replace function public.call_guest_decline(p_call bigint) returns boolean
language plpgsql security definer set search_path = '' as $$
begin
  update public.call_guests set status = 'declined' where call_id = p_call and user_id = auth.uid() and status = 'invited';
  return found;
end $$;

create or replace function public.call_leave(p_call bigint) returns boolean
language plpgsql security definer set search_path = '' as $$
begin
  update public.call_guests set status = 'left' where call_id = p_call and user_id = auth.uid() and status in ('invited', 'joined');
  return found;
end $$;

-- the added doctor sends a connection offer to the patient ('p') or to the answering doctor ('d')
create or replace function public.call_guest_offer(p_call bigint, p_to text, p_sdp text) returns int
language plpgsql security definer set search_path = '' as $$
declare v int;
begin
  if p_to = 'p' then
    update public.call_guests set offer_p = p_sdp, answer_p = null, ver_p = ver_p + 1
     where call_id = p_call and user_id = auth.uid() and status = 'joined' returning ver_p into v;
  else
    update public.call_guests set offer_d = p_sdp, answer_d = null, ver_d = ver_d + 1
     where call_id = p_call and user_id = auth.uid() and status = 'joined' returning ver_d into v;
  end if;
  return v;
end $$;

-- the patient or the answering doctor answers the added doctor's offer
create or replace function public.call_guest_answer(p_call bigint, p_guest bigint, p_sdp text, p_ver int) returns boolean
language plpgsql security definer set search_path = '' as $$
declare c record;
begin
  select * into c from public.calls where id = p_call and status = 'active';
  if not found then return false; end if;
  if c.patient_id = auth.uid() then
    update public.call_guests set answer_p = p_sdp where id = p_guest and call_id = p_call and status = 'joined' and ver_p = p_ver and offer_p is not null;
  elsif c.answered_by = auth.uid() then
    update public.call_guests set answer_d = p_sdp where id = p_guest and call_id = p_call and status = 'joined' and ver_d = p_ver and offer_d is not null;
  else
    return false;
  end if;
  return found;
end $$;

do $$ declare f text; begin
  foreach f in array array['call_invite(bigint)', 'call_invites()', 'call_join(bigint)', 'call_guest_decline(bigint)', 'call_leave(bigint)',
    'call_guest_offer(bigint, text, text)', 'call_guest_answer(bigint, bigint, text, integer)'] loop
    execute format('revoke all on function public.%s from public, anon', f);
    execute format('grant execute on function public.%s to authenticated', f);
  end loop;
end $$;
