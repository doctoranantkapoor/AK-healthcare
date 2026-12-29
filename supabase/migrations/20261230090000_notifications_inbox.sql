-- My notifications (improvement run 2026-12-30, detail audit 16): every message the app sends a patient is also kept
-- in the app for 60 days, so a message that never reached the phone, or was swiped away, can still be read
-- (NHS App "Your messages", 1800MEDICARE's Notifications tab). Medicine-time alarms and call rings are not kept.
-- Only the server writes (notif_add with the server secret); patients read, mark as read and remove their own.

create table if not exists public.notifications (
  id bigint generated always as identity primary key,
  user_id uuid not null references auth.users (id) on delete cascade,
  tag text not null check (char_length(tag) between 1 and 80),
  kind text not null default 'remind' check (char_length(kind) between 1 and 20),
  title text not null check (char_length(title) between 1 and 200),
  body text not null default '' check (char_length(body) <= 600),
  url text not null default '/' check (url like '/%' and url not like '//%' and char_length(url) <= 300),
  created_at timestamptz not null default now(),
  read_at timestamptz,
  unique (user_id, tag)
);
create index if not exists notifications_user_new on public.notifications (user_id, created_at desc);

alter table public.notifications enable row level security;
drop policy if exists "notifications: read own" on public.notifications;
create policy "notifications: read own" on public.notifications for select to authenticated using (user_id = (select auth.uid()));
drop policy if exists "notifications: mark own" on public.notifications;
create policy "notifications: mark own" on public.notifications for update to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
drop policy if exists "notifications: remove own" on public.notifications;
create policy "notifications: remove own" on public.notifications for delete to authenticated using (user_id = (select auth.uid()));

revoke all on public.notifications from anon, authenticated;
grant select, delete on public.notifications to authenticated;
grant update (read_at) on public.notifications to authenticated;

-- The server keeps one message (p_who: a user id, or the sign-in email of a family member who gets missed-dose alerts).
-- The same tag replaces the older message (like the phone does), and anything older than 60 days or past the newest
-- 200 is removed.
create or replace function public.notif_add(p_secret text, p_who text, p_tag text, p_kind text, p_title text, p_body text, p_url text)
 returns boolean language plpgsql security definer set search_path to ''
as $function$
declare uid uuid;
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  if p_who ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' then
    select id into uid from auth.users where id = p_who::uuid and deleted_at is null;
  elsif p_who like '%@%' then
    select id into uid from auth.users where lower(email) = lower(p_who) and deleted_at is null limit 1;
  end if;
  if uid is null then return false; end if;
  insert into public.notifications (user_id, tag, kind, title, body, url)
  values (uid, left(p_tag, 80), left(coalesce(nullif(p_kind, ''), 'remind'), 20), left(p_title, 200), left(coalesce(p_body, ''), 600),
          case when p_url like '/%' and p_url not like '//%' then left(p_url, 300) else '/' end)
  on conflict (user_id, tag) do update set kind = excluded.kind, title = excluded.title, body = excluded.body, url = excluded.url,
    created_at = now(), read_at = null;
  delete from public.notifications where user_id = uid and created_at < now() - interval '60 days';
  delete from public.notifications where user_id = uid and id not in
    (select n.id from public.notifications n where n.user_id = uid order by n.created_at desc, n.id desc limit 200);
  return true;
end $function$;
revoke all on function public.notif_add(text, text, text, text, text, text, text) from public;
grant execute on function public.notif_add(text, text, text, text, text, text, text) to anon, authenticated;  -- the server calls with the anon key; the secret decides

-- Delete my account also deletes the kept messages (the rest is unchanged from 20261228090000).
create or replace function public.delete_my_account()
 returns void
 language plpgsql
 security definer
 set search_path to ''
as $function$
declare
  uid uuid := auth.uid();
  mail text;
begin
  if uid is null then
    raise exception 'not signed in';
  end if;
  if public.owner_account() then
    raise exception 'owner accounts cannot be deleted here';
  end if;
  select lower(email) into mail from auth.users where id = uid;

  delete from public.medicine_logs where user_id = uid;
  delete from public.medicines where user_id = uid;
  delete from public.vitals where user_id = uid;
  delete from public.appointments where user_id = uid;
  delete from public.care_team where user_id = uid;
  delete from public.profiles where user_id = uid;
  delete from public.reports where user_id = uid;
  delete from public.health_plans where user_id = uid;
  delete from public.pulse_logs where user_id = uid;
  delete from public.push_subs where user_id = uid;
  delete from public.chat_reads where user_id = uid;
  delete from public.ai_agreements where user_id = uid;
  delete from public.visit_ratings where user_id = uid;
  delete from public.visit_arrivals where user_id = uid;
  delete from public.visit_confirms where user_id = uid;
  delete from public.family_members where user_id = uid;
  delete from public.med_buddies where user_id = uid or (mail is not null and lower(buddy_email) = mail);
  delete from public.water_logs where user_id = uid;
  delete from public.cycle_logs where user_id = uid;
  delete from public.vaccinations where user_id = uid;
  delete from public.insurance_policies where user_id = uid;
  delete from public.mind_checks where user_id = uid;
  delete from public.food_logs where user_id = uid;
  delete from public.sleep_logs where user_id = uid;
  delete from public.activity_logs where user_id = uid;
  delete from public.health_checks where user_id = uid;
  delete from public.notifications where user_id = uid;
  delete from public.feedback where user_id = uid;
  delete from public.app_reports where user_id = uid;

  delete from auth.identities where user_id = uid;
  delete from auth.mfa_factors where user_id = uid;
  delete from auth.sessions where user_id = uid;
  delete from auth.refresh_tokens where user_id = uid::text;
  update auth.users set
    email = 'deleted-' || uid::text || '@deleted.invalid',
    phone = null,
    encrypted_password = '',
    raw_user_meta_data = '{}'::jsonb,
    email_change = '', phone_change = '',
    confirmation_token = '', recovery_token = '', email_change_token_new = '', email_change_token_current = '',
    banned_until = 'infinity',
    deleted_at = now(),
    updated_at = now()
  where id = uid;
end;
$function$;
