-- Dr. Siddharth Kapoor signs in with two spellings of his Gmail address: "siddarth" (the original owner account) and
-- "siddharth" (with an h). Owner's decision 2026-12-02: both are his owner accounts. Each one is treated as Dr. Siddharth
-- everywhere: owner tools, call ringing, his patients' chats ('sid'), teeth/doctor checks and push notifications.
-- Dr. Anil's account is unchanged.

create or replace function public.is_owner()
 returns boolean language sql stable set search_path to ''
as $function$
  select lower(coalesce(auth.jwt() ->> 'email', '')) in
    ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com', 'doctorsiddharthkapoor@gmail.com')
$function$;

create or replace function public.is_staff()
 returns boolean language sql stable security definer set search_path to 'public'
as $function$
  select lower(coalesce(auth.jwt() ->> 'email', '')) in
      ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com', 'doctorsiddharthkapoor@gmail.com')
      or exists (select 1 from public.staff where email = lower(coalesce(auth.jwt() ->> 'email', '')));
$function$;

create or replace function public.staff_doctor()
 returns text language sql stable set search_path to ''
as $function$
  select case lower(coalesce(auth.jwt() ->> 'email', ''))
    when 'doctoranantkapoor@gmail.com' then 'anil'
    when 'doctorsiddarthkapoor@gmail.com' then 'sid'
    when 'doctorsiddharthkapoor@gmail.com' then 'sid'
    else null end
$function$;

create or replace function public.owner_name(p_email text)
 returns text language sql immutable set search_path to ''
as $function$
  select case lower(coalesce(p_email, '')) when 'doctoranantkapoor@gmail.com' then 'Dr. Anil Kapoor'
    when 'doctorsiddarthkapoor@gmail.com' then 'Dr. Siddharth Kapoor'
    when 'doctorsiddharthkapoor@gmail.com' then 'Dr. Siddharth Kapoor' else 'Doctor' end
$function$;

create or replace function public.push_targets(p_secret text, p_who text)
 returns table(endpoint text, p256dh text, auth text) language plpgsql security definer set search_path to ''
as $function$
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  if p_who = 'owners' then
    return query select s.endpoint, s.p256dh, s.auth from public.push_subs s
      where s.email in ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com', 'doctorsiddharthkapoor@gmail.com');
  elsif p_who like '%@%' then
    return query select s.endpoint, s.p256dh, s.auth from public.push_subs s where s.email = lower(p_who);
  else
    return query select s.endpoint, s.p256dh, s.auth from public.push_subs s where s.user_id::text = p_who;
  end if;
end $function$;

-- The "add a doctor" list in a call: Dr. Siddharth's second account is labelled so the two buttons can be told apart.
create or replace function public.call_doctors(p_call bigint)
 returns json language plpgsql security definer set search_path to ''
as $function$
declare c record; out json;
begin
  select * into c from public.calls where id = p_call;
  if not found or c.status <> 'active' or c.answered_by <> auth.uid() then return '[]'::json; end if;
  select coalesce(json_agg(json_build_object('user', u.id,
           'name', case when lower(u.email) = 'doctorsiddharthkapoor@gmail.com' then 'Dr. Siddharth Kapoor (second account)'
                        else public.owner_name(u.email) end,
           'email', lower(u.email),
           'status', (select g.status from public.call_guests g where g.call_id = p_call and g.user_id = u.id)) order by lower(u.email)), '[]'::json)
    into out from auth.users u
   where u.id <> auth.uid() and u.id <> c.patient_id
     and (lower(u.email) in ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com', 'doctorsiddharthkapoor@gmail.com')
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
     and (lower(email) in ('doctoranantkapoor@gmail.com', 'doctorsiddarthkapoor@gmail.com', 'doctorsiddharthkapoor@gmail.com')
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

-- Adding and removing clinic staff: any owner account (now via is_owner(), so the list lives in one place for these).
drop policy if exists "owner adds staff" on public.staff;
drop policy if exists "owner removes staff" on public.staff;
create policy "owner adds staff" on public.staff for insert to authenticated with check ((select public.is_owner()));
create policy "owner removes staff" on public.staff for delete to authenticated using ((select public.is_owner()));
