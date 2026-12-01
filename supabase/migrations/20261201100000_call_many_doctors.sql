-- The answering doctor can add many doctors (up to 5 at once): the other owner or anyone on the clinic staff list.
-- Everyone connects to everyone: added doctors connect to the patient and the answering doctor (call_guests),
-- and to each other (call_links: the doctor added later makes the offer to the one added earlier).
-- Also: owners can always read calls (the staff list may be empty).

drop policy if exists calls_read on public.calls;
create policy calls_read on public.calls for select to authenticated
  using (patient_id = (select auth.uid()) or public.is_owner() or public.is_staff());

create table if not exists public.call_links (
  id bigint generated always as identity primary key,
  call_id bigint not null references public.calls(id) on delete cascade,
  from_guest bigint not null references public.call_guests(id) on delete cascade,
  to_guest bigint not null references public.call_guests(id) on delete cascade,
  ver int not null default 0,
  offer text check (offer is null or length(offer) <= 20000),
  answer text check (answer is null or length(answer) <= 20000),
  unique (call_id, from_guest, to_guest)
);
alter table public.call_links enable row level security;
revoke all on public.call_links from anon, authenticated;

-- doctors the answering doctor can add: the owners and everyone on the staff list (who has an account), except themselves
create or replace function public.call_doctors(p_call bigint) returns json
language plpgsql security definer set search_path = '' as $$
declare c record; out json;
begin
  select * into c from public.calls where id = p_call;
  if not found or c.status <> 'active' or c.answered_by <> auth.uid() then return '[]'::json; end if;
  select coalesce(json_agg(json_build_object('user', u.id, 'name', public.owner_name(u.email), 'email', lower(u.email),
           'status', (select g.status from public.call_guests g where g.call_id = p_call and g.user_id = u.id)) order by lower(u.email)), '[]'::json)
    into out from auth.users u
   where u.id <> auth.uid() and u.id <> c.patient_id
     and (lower(u.email) in ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com')
          or lower(u.email) in (select s.email from public.staff s));
  return out;
end $$;

drop function if exists public.call_invite(bigint);
create or replace function public.call_invite(p_call bigint, p_user uuid) returns json
language plpgsql security definer set search_path = '' as $$
declare c record; u record; gid bigint;
begin
  select * into c from public.calls where id = p_call;
  if not found or c.status <> 'active' or c.answered_by <> auth.uid() or not public.is_owner() then
    return json_build_object('error', 'notallowed'); end if;
  select id, email into u from auth.users where id = p_user and id <> auth.uid() and id <> c.patient_id
     and (lower(email) in ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com')
          or lower(email) in (select s.email from public.staff s));
  if not found then return json_build_object('error', 'nobody'); end if;
  if (select count(*) from public.call_guests where call_id = p_call and status in ('invited', 'joined') and user_id <> p_user) >= 5 then
    return json_build_object('error', 'full'); end if;
  insert into public.call_guests (call_id, user_id, name) values (p_call, u.id, public.owner_name(u.email))
  on conflict (call_id, user_id) do update set status = 'invited', invited_at = now(), joined_at = null, seen = null,
    ver_p = public.call_guests.ver_p + 1, offer_p = null, answer_p = null, ver_d = public.call_guests.ver_d + 1, offer_d = null, answer_d = null
  returning id into gid;
  delete from public.call_links where from_guest = gid or to_guest = gid;
  return json_build_object('ok', true, 'user', u.id, 'name', case when public.owner_name(u.email) = 'Doctor' then lower(u.email) else public.owner_name(u.email) end);
end $$;

create or replace function public.call_leave(p_call bigint) returns boolean
language plpgsql security definer set search_path = '' as $$
declare gid bigint;
begin
  update public.call_guests set status = 'left' where call_id = p_call and user_id = auth.uid() and status in ('invited', 'joined') returning id into gid;
  if gid is not null then delete from public.call_links where from_guest = gid or to_guest = gid; end if;
  return gid is not null;
end $$;

create or replace function public.call_link_offer(p_call bigint, p_to bigint, p_sdp text) returns int
language plpgsql security definer set search_path = '' as $$
declare me bigint; v int;
begin
  select id into me from public.call_guests where call_id = p_call and user_id = auth.uid() and status = 'joined';
  if me is null or p_to >= me or not exists (select 1 from public.call_guests where id = p_to and call_id = p_call and status = 'joined') then
    return null; end if;
  insert into public.call_links (call_id, from_guest, to_guest, ver, offer) values (p_call, me, p_to, 1, p_sdp)
  on conflict (call_id, from_guest, to_guest) do update set offer = p_sdp, answer = null, ver = public.call_links.ver + 1
  returning ver into v;
  return v;
end $$;

create or replace function public.call_link_answer(p_call bigint, p_link bigint, p_sdp text, p_ver int) returns boolean
language plpgsql security definer set search_path = '' as $$
declare me bigint;
begin
  select id into me from public.call_guests where call_id = p_call and user_id = auth.uid() and status = 'joined';
  if me is null then return false; end if;
  update public.call_links set answer = p_sdp where id = p_link and call_id = p_call and to_guest = me and ver = p_ver and offer is not null;
  return found;
end $$;

-- poll: patient, owners and any added doctor; added doctors also get their links with the other added doctors
create or replace function public.call_poll(p_call bigint) returns json
language plpgsql security definer set search_path = '' as $$
declare c record; cs timestamptz; me record; role text; guests json; peers json; lout json; lin json;
begin
  select * into c from public.calls where id = p_call;
  if not found then return json_build_object('error', 'notfound'); end if;
  select * into me from public.call_guests where call_id = p_call and user_id = auth.uid();
  if not (c.patient_id = auth.uid() or public.is_owner() or me.id is not null) then return json_build_object('error', 'notfound'); end if;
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
  if role = 'guest' then
    select coalesce(json_agg(json_build_object('id', g.id, 'name', g.name) order by g.id), '[]'::json) into peers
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
    'role', role, 'mine', c.answered_by = auth.uid(),
    'patient', c.patient_name, 'doctor', c.doctor, 'booking', c.booking_id, 'guests', guests,
    'me', case when me.id is null then null else json_build_object('id', me.id, 'status', me.status, 'ver_p', me.ver_p, 'answer_p', me.answer_p,
                                                                     'ver_d', me.ver_d, 'answer_d', me.answer_d) end,
    'peers', peers, 'links_out', lout, 'links_in', lin,
    'left', case when cs is null then null else greatest(0, ceil(extract(epoch from cs + interval '10 minutes' - now())))::int end);
end $$;

do $$ declare f text; begin
  foreach f in array array['call_doctors(bigint)', 'call_invite(bigint, uuid)', 'call_leave(bigint)',
    'call_link_offer(bigint, bigint, text)', 'call_link_answer(bigint, bigint, text, integer)', 'call_poll(bigint)'] loop
    execute format('revoke all on function public.%s from public, anon', f);
    execute format('grant execute on function public.%s to authenticated', f);
  end loop;
end $$;
