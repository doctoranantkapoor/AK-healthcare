-- "Delete my account" (needed by Google Play and the App Store, 2026-12-07).
-- The patient's own health data and their sign-in are removed. Records the clinic must keep by law stay:
-- bookings and payments (receipts), the doctor's visit notes, the pre-visit form, doctor chats, call records and
-- recordings, doctor checks, memberships. The sign-in is closed the way Supabase's own soft delete does it
-- (deleted_at set, email and phone replaced, password and identities removed), so the kept records still point at
-- the old account id and nothing that reads them breaks. The same email can be used to sign up again.
-- Owner accounts can't delete themselves here (protects the clinic).
create or replace function public.delete_my_account()
returns void
language plpgsql
security definer
set search_path = ''
as $$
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
  delete from public.medicines where user_id = uid;          -- dose_reminders go with them (cascade)
  delete from public.vitals where user_id = uid;
  delete from public.appointments where user_id = uid;
  delete from public.care_team where user_id = uid;
  delete from public.profiles where user_id = uid;
  delete from public.reports where user_id = uid;            -- the app deletes the files first
  delete from public.health_plans where user_id = uid;
  delete from public.pulse_logs where user_id = uid;
  delete from public.push_subs where user_id = uid;
  delete from public.chat_reads where user_id = uid;
  delete from public.ai_agreements where user_id = uid;
  delete from public.visit_ratings where user_id = uid;
  delete from public.visit_arrivals where user_id = uid;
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

  -- close the sign-in (like Supabase's soft delete)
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
$$;

revoke all on function public.delete_my_account() from public, anon;
grant execute on function public.delete_my_account() to authenticated;
