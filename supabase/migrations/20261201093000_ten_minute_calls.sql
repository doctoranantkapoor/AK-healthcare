-- Every video consultation lasts exactly 10 minutes, counted from the moment the doctor first answers for
-- that booking. At 10 minutes the call ends for good. The doctor cannot end it early; if the patient leaves or
-- the connection drops, the patient can ring again and the same 10-minute clock keeps running.
-- If one side disappears (no poll for 45 s) the call is closed so the patient can ring again.

alter table public.calls add column if not exists doctor_seen timestamptz, add column if not exists patient_seen timestamptz;

create or replace function public.consult_start(p_booking bigint) returns timestamptz
language sql stable security definer set search_path = '' as $$
  select min(answered_at) from public.calls where booking_id = p_booking
$$;
revoke all on function public.consult_start(bigint) from public, anon, authenticated;

create or replace function public.call_tidy() returns void language sql security definer set search_path = '' as $$
  update public.calls set status = 'missed', ended_at = now(), ended_by = 'timeout'
   where status = 'ringing' and created_at < now() - interval '60 seconds';
  update public.calls c set status = 'ended', final = true, ended_at = now(), ended_by = 'timeout'
   where c.status = 'active' and public.consult_start(c.booking_id) <= now() - interval '10 minutes';
  update public.calls set status = 'ended', ended_at = now(), ended_by = 'timeout'
   where status = 'active' and (coalesce(doctor_seen, answered_at) < now() - interval '45 seconds'
                                or coalesce(patient_seen, answered_at) < now() - interval '45 seconds');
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
  if exists (select 1 from public.calls where booking_id = p_booking and final)
     or public.consult_start(p_booking) <= now() - interval '10 minutes' then return json_build_object('error', 'done'); end if;
  if not coalesce(p_consent, false) then return json_build_object('error', 'consent'); end if;
  select * into c from public.calls where booking_id = p_booking and status in ('ringing', 'active') order by id desc limit 1;
  if found then return json_build_object('id', c.id, 'status', c.status); end if;
  insert into public.calls (booking_id, patient_id, patient_name, doctor, consent_at)
  values (p_booking, auth.uid(), b.patient_name, public.booking_doctor(b.doctor), now()) returning id into nid;
  return json_build_object('id', nid, 'status', 'ringing', 'new', true);
end $$;

create or replace function public.call_poll(p_call bigint) returns json
language plpgsql security definer set search_path = '' as $$
declare c record; cs timestamptz;
begin
  select * into c from public.calls where id = p_call;
  if not found or not (c.patient_id = auth.uid() or public.is_owner()) then return json_build_object('error', 'notfound'); end if;
  if c.status = 'active' and c.patient_id = auth.uid() then
    update public.calls set patient_seen = now() where id = p_call;
  elsif c.status = 'active' and c.answered_by = auth.uid() then
    update public.calls set doctor_seen = now() where id = p_call;
  end if;
  perform public.call_tidy();
  select * into c from public.calls where id = p_call;
  cs := public.consult_start(c.booking_id);
  return json_build_object('id', c.id, 'status', c.status, 'final', c.final, 'ver', c.sdp_ver,
    'offer', c.offer_sdp, 'answer', c.answer_sdp, 'mine', c.answered_by = auth.uid(),
    'patient', c.patient_name, 'doctor', c.doctor, 'booking', c.booking_id,
    'left', case when cs is null then null else greatest(0, ceil(extract(epoch from cs + interval '10 minutes' - now())))::int end);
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
  update public.calls set status = 'active', answered_by = auth.uid(), answered_at = now(), doctor_seen = now(), patient_seen = now()
   where id = p_call;
  return json_build_object('ok', true);
end $$;

-- the doctor cannot cut the 10 minutes short: ending before the time is up is not final (the patient can ring again)
create or replace function public.call_end(p_call bigint) returns json
language plpgsql security definer set search_path = '' as $$
declare c record; done boolean;
begin
  select * into c from public.calls where id = p_call for update;
  if not found then return json_build_object('error', 'notfound'); end if;
  done := coalesce(public.consult_start(c.booking_id) <= now() - interval '9 minutes 55 seconds', false);
  if c.patient_id = auth.uid() then
    update public.calls set status = case when status = 'ringing' then 'cancelled' else 'ended' end,
      final = (status = 'active' and done), ended_at = now(), ended_by = 'patient' where id = p_call and status in ('ringing', 'active');
  elsif public.is_owner() then
    update public.calls set status = case when status = 'ringing' then 'declined' else 'ended' end,
      final = (status = 'active' and done), ended_at = now(), ended_by = 'doctor' where id = p_call and status in ('ringing', 'active');
  else
    return json_build_object('error', 'notallowed');
  end if;
  return json_build_object('ok', true, 'final', done);
end $$;
