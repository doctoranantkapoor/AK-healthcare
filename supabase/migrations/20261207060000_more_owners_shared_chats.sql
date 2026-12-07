-- More owner accounts and shared patient chats (owner's decisions, 2026-12-07).
-- 1. Owners: Dr. Anant Kapoor, Dr. Siddharth Kapoor (two spellings), Dr. Anil Kapoor (kapoor.anil23@yahoo.com and
--    kapoorartianil508@gmail.com), Chandni Kapoor (chandnikapoor.mbd@gmail.com and drchandnikapoor@gmail.com).
--    Every owner gets the owner rights (all bookings, recordings, dose calculator, settings, call rings, fingerprint lock).
-- 2. Which doctor an account is (staff_doctor()): both Anil Kapoor accounts are Dr. Anil ('anil'); Dr. Siddharth's two
--    accounts are 'sid'. Dr. Anant Kapoor's account is an owner but no longer answers as Dr. Anil.
-- 3. Patient chats and "AI answers to check": EVERY owner account can read them (and the voice messages / teeth photos),
--    but only the doctor the patient wrote to can answer (chat_send / dc_answer still check staff_doctor()).
-- The feedback / app_reports policies are unchanged (only Dr. Anant's account reads everyone's feedback).

create or replace function public.staff_doctor() returns text language sql stable set search_path to ''
as $function$
  select case when not public.lock_ok() then null else
    case lower(coalesce(auth.jwt() ->> 'email', ''))
      when 'kapoor.anil23@yahoo.com' then 'anil'
      when 'kapoorartianil508@gmail.com' then 'anil'
      when 'doctorsiddarthkapoor@gmail.com' then 'sid'
      when 'doctorsiddharthkapoor@gmail.com' then 'sid'
      else null end end
$function$;

create or replace function public.owner_account()
 returns boolean language sql stable set search_path to ''
as $function$
  select lower(coalesce(auth.jwt() ->> 'email', '')) in
    ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com', 'doctorsiddharthkapoor@gmail.com',
     'chandnikapoor.mbd@gmail.com', 'drchandnikapoor@gmail.com', 'kapoor.anil23@yahoo.com', 'kapoorartianil508@gmail.com')
$function$;

create or replace function public.is_owner()
 returns boolean language sql stable set search_path to ''
as $function$
  select lower(coalesce(auth.jwt() ->> 'email', '')) in
    ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com', 'doctorsiddharthkapoor@gmail.com',
     'chandnikapoor.mbd@gmail.com', 'drchandnikapoor@gmail.com', 'kapoor.anil23@yahoo.com', 'kapoorartianil508@gmail.com')
    and public.lock_ok()
$function$;

create or replace function public.is_staff()
 returns boolean language sql stable security definer set search_path to 'public'
as $function$
  select case when lower(coalesce(auth.jwt() ->> 'email', '')) in
      ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com', 'doctorsiddharthkapoor@gmail.com',
       'chandnikapoor.mbd@gmail.com', 'drchandnikapoor@gmail.com', 'kapoor.anil23@yahoo.com', 'kapoorartianil508@gmail.com')
    then public.lock_ok()
    else exists (select 1 from public.staff where email = lower(coalesce(auth.jwt() ->> 'email', ''))) end;
$function$;

create or replace function public.owner_name(p_email text)
 returns text language sql immutable set search_path to ''
as $function$
  select case lower(coalesce(p_email, '')) when 'doctoranantkapoor@gmail.com' then 'Dr. Anant Kapoor'
    when 'doctorsiddarthkapoor@gmail.com' then 'Dr. Siddharth Kapoor'
    when 'doctorsiddharthkapoor@gmail.com' then 'Dr. Siddharth Kapoor'
    when 'kapoor.anil23@yahoo.com' then 'Dr. Anil Kapoor'
    when 'kapoorartianil508@gmail.com' then 'Dr. Anil Kapoor'
    when 'chandnikapoor.mbd@gmail.com' then 'Chandni Kapoor'
    when 'drchandnikapoor@gmail.com' then 'Chandni Kapoor' else 'Doctor' end
$function$;

create or replace function public.lock_others()
 returns json language sql stable security definer set search_path to ''
as $function$
  select case when not public.is_owner() then '[]'::json else coalesce((
    select json_agg(json_build_object('user', u.id,
             'name', case when lower(u.email) = 'doctorsiddharthkapoor@gmail.com' then 'Dr. Siddharth Kapoor (second account)'
                          when lower(u.email) = 'kapoor.anil23@yahoo.com' then 'Dr. Anil Kapoor (Yahoo)'
                          when lower(u.email) = 'kapoorartianil508@gmail.com' then 'Dr. Anil Kapoor (Gmail)'
                          when lower(u.email) = 'drchandnikapoor@gmail.com' then 'Chandni Kapoor (second account)'
                          else public.owner_name(u.email) end,
             'keys', (select count(*) from public.owner_locks l where l.user_id = u.id)) order by lower(u.email))
      from auth.users u
     where u.id <> auth.uid()
       and lower(u.email) in ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com', 'doctorsiddharthkapoor@gmail.com',
                              'chandnikapoor.mbd@gmail.com', 'drchandnikapoor@gmail.com', 'kapoor.anil23@yahoo.com', 'kapoorartianil508@gmail.com')
       and exists (select 1 from public.owner_locks l where l.user_id = u.id)), '[]'::json) end
$function$;

create or replace function public.lock_reset(p_user uuid)
 returns text language plpgsql security definer set search_path to ''
as $function$
begin
  if not public.is_owner() then return 'not_allowed'; end if;
  if p_user = auth.uid() then return 'self'; end if;
  if not exists (select 1 from auth.users where id = p_user and lower(email) in
      ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com', 'doctorsiddharthkapoor@gmail.com',
       'chandnikapoor.mbd@gmail.com', 'drchandnikapoor@gmail.com', 'kapoor.anil23@yahoo.com', 'kapoorartianil508@gmail.com')) then
    return 'not_allowed'; end if;
  delete from public.owner_locks where user_id = p_user;
  delete from public.owner_lock_sessions where user_id = p_user;
  return 'ok';
end $function$;

create or replace function public.push_targets(p_secret text, p_who text)
 returns table(endpoint text, p256dh text, auth text) language plpgsql security definer set search_path to ''
as $function$
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  if p_who = 'owners' then
    return query select s.endpoint, s.p256dh, s.auth from public.push_subs s
      where s.email in ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com', 'doctorsiddharthkapoor@gmail.com',
                        'chandnikapoor.mbd@gmail.com', 'drchandnikapoor@gmail.com', 'kapoor.anil23@yahoo.com', 'kapoorartianil508@gmail.com');
  elsif p_who like '%@%' then
    return query select s.endpoint, s.p256dh, s.auth from public.push_subs s where s.email = lower(p_who);
  else
    return query select s.endpoint, s.p256dh, s.auth from public.push_subs s where s.user_id::text = p_who;
  end if;
end $function$;

create or replace function public.call_doctors(p_call bigint)
 returns json language plpgsql security definer set search_path to ''
as $function$
declare c record; out json;
begin
  select * into c from public.calls where id = p_call;
  if not found or c.status <> 'active' or c.answered_by <> auth.uid() then return '[]'::json; end if;
  select coalesce(json_agg(json_build_object('user', u.id,
           'name', case when lower(u.email) = 'doctorsiddharthkapoor@gmail.com' then 'Dr. Siddharth Kapoor (second account)'
                        when lower(u.email) = 'kapoor.anil23@yahoo.com' then 'Dr. Anil Kapoor (Yahoo)'
                        when lower(u.email) = 'kapoorartianil508@gmail.com' then 'Dr. Anil Kapoor (Gmail)'
                        when lower(u.email) = 'drchandnikapoor@gmail.com' then 'Chandni Kapoor (second account)'
                        else public.owner_name(u.email) end,
           'email', lower(u.email),
           'status', (select g.status from public.call_guests g where g.call_id = p_call and g.user_id = u.id)) order by lower(u.email)), '[]'::json)
    into out from auth.users u
   where u.id <> auth.uid() and u.id <> c.patient_id
     and (lower(u.email) in ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com', 'doctorsiddharthkapoor@gmail.com',
                             'chandnikapoor.mbd@gmail.com', 'drchandnikapoor@gmail.com', 'kapoor.anil23@yahoo.com', 'kapoorartianil508@gmail.com')
          or lower(u.email) in (select s.email from public.staff s));
  return out;
end $function$;

create or replace function public.call_invite(p_call bigint, p_user uuid)
 returns json language plpgsql security definer set search_path to ''
as $function$
declare c record; u record; gid bigint;
begin
  select * into c from public.calls where id = p_call;
  if not found or c.status <> 'active' or c.answered_by <> auth.uid() or not public.is_owner() then
    return json_build_object('error', 'notallowed'); end if;
  select id, email into u from auth.users where id = p_user and id <> auth.uid() and id <> c.patient_id
     and (lower(email) in ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com', 'doctorsiddharthkapoor@gmail.com',
                           'chandnikapoor.mbd@gmail.com', 'drchandnikapoor@gmail.com', 'kapoor.anil23@yahoo.com', 'kapoorartianil508@gmail.com')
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
end $function$;

-- every owner reads every patient chat and every doctor check; only the matching doctor answers
alter policy chat_read on public.doctor_chat
  using ((patient_id = (select auth.uid())) or (select public.is_owner()) or (public.is_staff() and doctor = public.staff_doctor()));

alter policy dc_read on public.doctor_checks
  using ((user_id = (select auth.uid())) or (select public.is_owner()) or (public.is_staff() and doctor = public.staff_doctor()));

alter policy "chat audio read" on storage.objects
  using (bucket_id = 'chat-audio' and (((storage.foldername(name))[1] = ((select auth.uid()))::text)
    or (select public.is_owner())
    or (public.is_staff() and (storage.foldername(name))[2] = public.staff_doctor())));

alter policy "dental photo read" on storage.objects
  using (bucket_id = 'dental-photos' and (((storage.foldername(name))[1] = ((select auth.uid()))::text)
    or (public.is_staff() and exists (select 1 from public.doctor_checks c
          where (c.doctor = public.staff_doctor() or (select public.is_owner())) and objects.name = any (c.photos)))));
