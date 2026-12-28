-- Health-check history (owner said yes 2026-12-28; idea from Ada's assessment history):
-- a Smart health check (/check) result can be saved, so the patient can open it again, print it or share it
-- with a doctor. Private to the patient: own rows only, no update, the database stamps the owner and the time.
create table if not exists public.health_checks (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  for_who text not null check (char_length(for_who) between 1 and 120),
  age smallint check (age is null or age between 0 and 120),
  sex text check (sex is null or char_length(sex) <= 30),
  symptom text not null check (char_length(symptom) between 1 and 300),
  how_long text check (how_long is null or char_length(how_long) <= 40),
  how_bad text check (how_bad is null or char_length(how_bad) <= 12),
  other_symptoms text check (other_symptoms is null or char_length(other_symptoms) <= 200),
  conditions text check (conditions is null or char_length(conditions) <= 200),
  urgency text check (urgency is null or char_length(urgency) <= 40),
  result text not null check (char_length(result) between 1 and 12000),
  created_at timestamptz not null default now()
);
create index if not exists health_checks_user_idx on public.health_checks (user_id, created_at desc);
alter table public.health_checks enable row level security;
revoke all on public.health_checks from anon, authenticated;
grant select, delete on public.health_checks to authenticated;
grant insert (for_who, age, sex, symptom, how_long, how_bad, other_symptoms, conditions, urgency, result)
  on public.health_checks to authenticated;
drop policy if exists "health checks: own" on public.health_checks;
create policy "health checks: own" on public.health_checks for all to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
drop trigger if exists health_checks_limit on public.health_checks;
create trigger health_checks_limit before insert on public.health_checks
  for each row execute function public.per_user_limit('300');

-- "Delete my account" also removes saved health checks; the rest is unchanged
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
