-- Improvement run 2026-12-15 10:43 (idea from Saudi Arabia's Sehhaty app: "appointment attendance confirmation"):
-- from 2 days before a confirmed clinic visit until its time, the patient answers "Will you come?" with
-- "Yes, I will come" or "I can't come", so the clinic knows early and can give a free time to someone else.
-- Nothing about money or the booking itself changes; the answer can be changed until the visit starts.

create table public.visit_confirms (
  booking_id bigint primary key references public.bookings (id) on delete cascade,
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  coming boolean not null,
  answered_at timestamptz not null default now()
);
create index visit_confirms_user_idx on public.visit_confirms (user_id);

alter table public.visit_confirms enable row level security;
revoke all on public.visit_confirms from anon, authenticated;
grant select on public.visit_confirms to authenticated;
grant insert (booking_id, coming) on public.visit_confirms to authenticated;
grant update (coming) on public.visit_confirms to authenticated;

create policy "will come: the patient and the clinic see it" on public.visit_confirms for select to authenticated
  using (user_id = (select auth.uid()) or (select public.is_staff()));
create policy "will come: the patient answers for an own confirmed clinic visit in the next 2 days" on public.visit_confirms
  for insert to authenticated with check (
    user_id = (select auth.uid()) and exists (
      select 1 from public.bookings b
       where b.id = booking_id and b.user_id = (select auth.uid()) and b.kind = 'appointment' and b.status = 'confirmed'
         and now() between b.starts_at - interval '48 hours' and b.starts_at));
create policy "will come: the patient changes the answer before the visit" on public.visit_confirms
  for update to authenticated using (user_id = (select auth.uid())) with check (
    user_id = (select auth.uid()) and exists (
      select 1 from public.bookings b
       where b.id = booking_id and b.user_id = (select auth.uid()) and b.kind = 'appointment' and b.status = 'confirmed'
         and now() between b.starts_at - interval '48 hours' and b.starts_at));

-- the time of the latest answer is always the database's own clock
create or replace function public.visit_confirms_stamp() returns trigger language plpgsql set search_path = '' as $$
begin
  new.answered_at := now();
  return new;
end $$;
revoke all on function public.visit_confirms_stamp() from public, anon, authenticated;
create trigger visit_confirms_stamp before insert or update on public.visit_confirms
  for each row execute function public.visit_confirms_stamp();

-- "Delete my account" also removes these answers (like the "I've arrived" rows); the rest is unchanged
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
