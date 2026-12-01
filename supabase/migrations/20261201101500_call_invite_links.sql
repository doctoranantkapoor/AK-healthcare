-- The answering doctor can invite any doctor with a private one-time link (sent by WhatsApp, SMS or email from
-- the doctor's own phone). The invited doctor joins without an account; the link works only while the call is on.
-- The patient never receives any added doctor's name, email or phone number.

alter table public.call_guests alter column user_id drop not null;
alter table public.call_guests add column if not exists token text unique, add column if not exists label text;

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
     or (g.status = 'invited' and g.token is null and g.invited_at < now() - interval '60 seconds')
     or not exists (select 1 from public.calls c where c.id = g.call_id and c.status = 'active'));
  delete from public.call_links l using public.call_guests g
   where (g.id = l.from_guest or g.id = l.to_guest) and g.status <> 'joined';
$$;
revoke all on function public.call_tidy() from public, anon, authenticated;

-- what one person in the call may see; p_gid is set for an added doctor
create or replace function public.call_view(p_call bigint, p_uid uuid, p_gid bigint) returns json
language plpgsql security definer set search_path = '' as $$
declare c record; cs timestamptz; me record; role text; guests json; peers json; lout json; lin json;
begin
  select * into c from public.calls where id = p_call;
  if p_gid is not null then select * into me from public.call_guests where id = p_gid; end if;
  role := case when p_gid is not null then 'guest' when c.patient_id = p_uid then 'patient'
               when c.answered_by = p_uid then 'doctor' else 'owner' end;
  -- the patient only learns that another doctor is connected (an id), never who it is
  select coalesce(json_agg(case when role = 'patient'
           then json_build_object('id', g.id, 'ver', g.ver_p, 'offer', g.offer_p, 'answer', g.answer_p)
           else json_build_object('id', g.id, 'name', coalesce(g.label, g.name), 'ver', g.ver_d, 'offer', g.offer_d, 'answer', g.answer_d) end
           order by g.id), '[]'::json)
    into guests from public.call_guests g
   where g.call_id = p_call and g.status = 'joined' and role in ('patient', 'doctor');
  if role = 'guest' then
    select coalesce(json_agg(json_build_object('id', g.id) order by g.id), '[]'::json) into peers
      from public.call_guests g where g.call_id = p_call and g.status = 'joined' and g.id <> me.id;
    select coalesce(json_agg(json_build_object('to', l.to_guest, 'ver', l.ver, 'answer', l.answer)), '[]'::json) into lout
      from public.call_links l where l.call_id = p_call and l.from_guest = me.id;
    select coalesce(json_agg(json_build_object('id', l.id, 'from', l.from_guest, 'ver', l.ver, 'offer', l.offer)), '[]'::json) into lin
      from public.call_links l join public.call_guests g on g.id = l.from_guest and g.status = 'joined'
     where l.call_id = p_call and l.to_guest = me.id;
  end if;
  cs := public.consult_start(c.booking_id);
  return json_build_object('id', c.id, 'status', c.status, 'final', c.final, 'ver', c.sdp_ver,
    'offer', case when role in ('patient', 'doctor') then c.offer_sdp end,
    'answer', case when role in ('patient', 'doctor') then c.answer_sdp end,
    'role', role, 'mine', role = 'doctor',
    'patient', case when role <> 'patient' then c.patient_name end, 'doctor', c.doctor, 'booking', c.booking_id, 'guests', guests,
    'me', case when me.id is null then null else json_build_object('id', me.id, 'status', me.status, 'ver_p', me.ver_p, 'answer_p', me.answer_p,
                                                                     'ver_d', me.ver_d, 'answer_d', me.answer_d) end,
    'peers', peers, 'links_out', lout, 'links_in', lin,
    'left', case when cs is null then null else greatest(0, ceil(extract(epoch from cs + interval '10 minutes' - now())))::int end);
end $$;
revoke all on function public.call_view(bigint, uuid, bigint) from public, anon, authenticated;

create or replace function public.call_poll(p_call bigint) returns json
language plpgsql security definer set search_path = '' as $$
declare c record; me record;
begin
  select * into c from public.calls where id = p_call;
  if not found then return json_build_object('error', 'notfound'); end if;
  select * into me from public.call_guests where call_id = p_call and user_id = auth.uid() and auth.uid() is not null;
  if not (c.patient_id = auth.uid() or public.is_owner() or me.id is not null) then return json_build_object('error', 'notfound'); end if;
  if c.status = 'active' and c.patient_id = auth.uid() then
    update public.calls set patient_seen = now() where id = p_call;
  elsif c.status = 'active' and c.answered_by = auth.uid() then
    update public.calls set doctor_seen = now() where id = p_call;
  elsif me.id is not null and me.status = 'joined' then
    update public.call_guests set seen = now() where id = me.id;
  end if;
  perform public.call_tidy();
  return public.call_view(p_call, auth.uid(), case when me.id is not null and c.answered_by is distinct from auth.uid() then me.id end);
end $$;

-- ---------------------------------------------------------------- invite links
create or replace function public.call_invite_link(p_call bigint, p_label text) returns json
language plpgsql security definer set search_path = '' as $$
declare c record; t text;
begin
  select * into c from public.calls where id = p_call;
  if not found or c.status <> 'active' or c.answered_by <> auth.uid() or not public.is_owner() then
    return json_build_object('error', 'notallowed'); end if;
  if (select count(*) from public.call_guests where call_id = p_call and status = 'joined') >= 5 then
    return json_build_object('error', 'full'); end if;
  t := encode(extensions.gen_random_bytes(18), 'hex');
  insert into public.call_guests (call_id, user_id, name, label, token) values (p_call, null, 'Invited doctor', nullif(left(trim(coalesce(p_label, '')), 60), ''), t);
  return json_build_object('ok', true, 'token', t);
end $$;

-- resolve a link to the added doctor's row (only while the call is on)
create or replace function public.call_tguest(p_token text) returns bigint
language sql stable security definer set search_path = '' as $$
  select g.id from public.call_guests g join public.calls c on c.id = g.call_id
   where g.token = p_token and length(p_token) = 36 and g.status in ('invited', 'joined') and c.status = 'active'
$$;
revoke all on function public.call_tguest(text) from public, anon, authenticated;

create or replace function public.call_tjoin(p_token text) returns json
language plpgsql security definer set search_path = '' as $$
declare gid bigint; g record;
begin
  perform public.call_tidy();
  gid := public.call_tguest(p_token);
  if gid is null then return json_build_object('error', 'gone'); end if;
  select * into g from public.call_guests where id = gid;
  if g.status = 'invited' and (select count(*) from public.call_guests where call_id = g.call_id and status = 'joined') >= 5 then
    return json_build_object('error', 'full'); end if;
  update public.call_guests set status = 'joined', joined_at = coalesce(joined_at, now()), seen = now() where id = gid;
  return json_build_object('ok', true, 'call', g.call_id, 'patient', (select patient_name from public.calls where id = g.call_id));
end $$;

create or replace function public.call_tpoll(p_token text) returns json
language plpgsql security definer set search_path = '' as $$
declare gid bigint; g record;
begin
  select * into g from public.call_guests where token = p_token and length(p_token) = 36;
  if not found then return json_build_object('error', 'notfound'); end if;
  if g.status = 'joined' then update public.call_guests set seen = now() where id = g.id; end if;
  perform public.call_tidy();
  return public.call_view(g.call_id, null, g.id);
end $$;

-- the guest actions, shared by signed-in added doctors (by user) and link guests (by token)
create or replace function public.guest_offer_by(p_gid bigint, p_to text, p_sdp text) returns int
language plpgsql security definer set search_path = '' as $$
declare v int;
begin
  if p_to = 'p' then
    update public.call_guests set offer_p = p_sdp, answer_p = null, ver_p = ver_p + 1 where id = p_gid and status = 'joined' returning ver_p into v;
  else
    update public.call_guests set offer_d = p_sdp, answer_d = null, ver_d = ver_d + 1 where id = p_gid and status = 'joined' returning ver_d into v;
  end if;
  return v;
end $$;

create or replace function public.link_offer_by(p_gid bigint, p_to bigint, p_sdp text) returns int
language plpgsql security definer set search_path = '' as $$
declare me record; v int;
begin
  select * into me from public.call_guests where id = p_gid and status = 'joined';
  if not found or p_to >= me.id or not exists (select 1 from public.call_guests where id = p_to and call_id = me.call_id and status = 'joined') then
    return null; end if;
  insert into public.call_links (call_id, from_guest, to_guest, ver, offer) values (me.call_id, me.id, p_to, 1, p_sdp)
  on conflict (call_id, from_guest, to_guest) do update set offer = p_sdp, answer = null, ver = public.call_links.ver + 1
  returning ver into v;
  return v;
end $$;

create or replace function public.link_answer_by(p_gid bigint, p_link bigint, p_sdp text, p_ver int) returns boolean
language plpgsql security definer set search_path = '' as $$
begin
  update public.call_links set answer = p_sdp where id = p_link and to_guest = p_gid and ver = p_ver and offer is not null
     and exists (select 1 from public.call_guests where id = p_gid and status = 'joined');
  return found;
end $$;

create or replace function public.leave_by(p_gid bigint) returns boolean
language plpgsql security definer set search_path = '' as $$
begin
  update public.call_guests set status = 'left' where id = p_gid and status in ('invited', 'joined');
  delete from public.call_links where from_guest = p_gid or to_guest = p_gid;
  return found;
end $$;

do $$ declare f text; begin
  foreach f in array array['guest_offer_by(bigint, text, text)', 'link_offer_by(bigint, bigint, text)',
    'link_answer_by(bigint, bigint, text, integer)', 'leave_by(bigint)'] loop
    execute format('revoke all on function public.%s from public, anon, authenticated', f);
  end loop;
end $$;

-- signed-in added doctors
create or replace function public.my_gid(p_call bigint) returns bigint language sql stable security definer set search_path = '' as $$
  select id from public.call_guests where call_id = p_call and user_id = auth.uid() and auth.uid() is not null
$$;
revoke all on function public.my_gid(bigint) from public, anon, authenticated;

create or replace function public.call_guest_offer(p_call bigint, p_to text, p_sdp text) returns int
language sql security definer set search_path = '' as $$ select public.guest_offer_by(public.my_gid(p_call), p_to, p_sdp) $$;
create or replace function public.call_link_offer(p_call bigint, p_to bigint, p_sdp text) returns int
language sql security definer set search_path = '' as $$ select public.link_offer_by(public.my_gid(p_call), p_to, p_sdp) $$;
create or replace function public.call_link_answer(p_call bigint, p_link bigint, p_sdp text, p_ver int) returns boolean
language sql security definer set search_path = '' as $$ select public.link_answer_by(public.my_gid(p_call), p_link, p_sdp, p_ver) $$;
create or replace function public.call_leave(p_call bigint) returns boolean
language sql security definer set search_path = '' as $$ select public.leave_by(public.my_gid(p_call)) $$;

-- link guests (no account)
create or replace function public.call_tguest_offer(p_token text, p_to text, p_sdp text) returns int
language sql security definer set search_path = '' as $$ select public.guest_offer_by(public.call_tguest(p_token), p_to, p_sdp) $$;
create or replace function public.call_tlink_offer(p_token text, p_to bigint, p_sdp text) returns int
language sql security definer set search_path = '' as $$ select public.link_offer_by(public.call_tguest(p_token), p_to, p_sdp) $$;
create or replace function public.call_tlink_answer(p_token text, p_link bigint, p_sdp text, p_ver int) returns boolean
language sql security definer set search_path = '' as $$ select public.link_answer_by(public.call_tguest(p_token), p_link, p_sdp, p_ver) $$;
create or replace function public.call_tleave(p_token text) returns boolean
language sql security definer set search_path = '' as $$ select public.leave_by(public.call_tguest(p_token)) $$;

do $$ declare f text; begin
  foreach f in array array['call_poll(bigint)', 'call_invite_link(bigint, text)', 'call_guest_offer(bigint, text, text)',
    'call_link_offer(bigint, bigint, text)', 'call_link_answer(bigint, bigint, text, integer)', 'call_leave(bigint)'] loop
    execute format('revoke all on function public.%s from public, anon', f);
    execute format('grant execute on function public.%s to authenticated', f);
  end loop;
  foreach f in array array['call_tjoin(text)', 'call_tpoll(text)', 'call_tguest_offer(text, text, text)', 'call_tlink_offer(text, bigint, text)',
    'call_tlink_answer(text, bigint, text, integer)', 'call_tleave(text)'] loop
    execute format('revoke all on function public.%s from public', f);
    execute format('grant execute on function public.%s to anon, authenticated', f);
  end loop;
end $$;
