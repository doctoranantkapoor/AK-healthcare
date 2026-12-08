-- Owner 2026-12-08: "when the people are creating account, ask them from which country, from which place, from which state
-- ... and their full address. It is compulsory." and "telehealth calls should not be at night" and "add languages, like
-- the main language for Nepal ... Russia ... other countries and places".

-- 1. Where the patient lives (own row only, like the rest of profiles). Country is the 2-letter ISO code.
alter table public.profiles add column if not exists country text
  constraint profiles_country_check check (country is null or country ~ '^[A-Z]{2}$');
alter table public.profiles add column if not exists region text
  constraint profiles_region_check check (region is null or char_length(region) between 1 and 80);
alter table public.profiles add column if not exists city text
  constraint profiles_city_check check (city is null or char_length(city) between 1 and 80);
alter table public.profiles add column if not exists address text
  constraint profiles_address_check check (address is null or char_length(address) between 5 and 300);

-- 2. Each booking keeps where the patient was and their time zone, so the clinic sees "Kathmandu, Bagmati, Nepal" and
--    "Patient's time: 11:00 AM" next to India time. Written by the app with the booking; only the patient and staff read it.
alter table public.bookings add column if not exists patient_country text
  constraint bookings_patient_country_check check (patient_country is null or patient_country ~ '^[A-Z]{2}$');
alter table public.bookings add column if not exists patient_place text
  constraint bookings_patient_place_check check (patient_place is null or char_length(patient_place) <= 200);
alter table public.bookings add column if not exists patient_address text
  constraint bookings_patient_address_check check (patient_address is null or char_length(patient_address) <= 300);
alter table public.bookings add column if not exists patient_tz text
  constraint bookings_patient_tz_check check (patient_tz is null or (char_length(patient_tz) between 3 and 64
    and patient_tz ~ '^[A-Za-z]+(/[A-Za-z0-9_+-]+){1,2}$'));

-- 3. No video calls at night: a video call starts between 9:00 AM and 7:59 PM India time. Staff can still move one.
create or replace function public.bookings_day_hours()
 returns trigger language plpgsql security definer set search_path to ''
as $function$
declare h int;
begin
  if new.kind <> 'video' or new.status = 'cancelled' then return new; end if;
  if tg_op = 'UPDATE' and new.starts_at = old.starts_at then return new; end if;
  if public.is_staff() then return new; end if;
  h := extract(hour from new.starts_at at time zone 'Asia/Kolkata');
  if h < 9 or h >= 20 then
    raise exception 'Video calls are from 9 AM to 8 PM India time';
  end if;
  return new;
end $function$;
revoke all on function public.bookings_day_hours() from public, anon, authenticated;
drop trigger if exists bookings_day_hours on public.bookings;
create trigger bookings_day_hours before insert or update of starts_at on public.bookings
  for each row execute function public.bookings_day_hours();

-- 4. The app's words in other languages (made once by the AI from the app's own English text, then shared by everyone).
--    Only app text is stored here, never anything a patient typed: the app sends only strings found in its own code.
create table if not exists public.i18n_text (
  lang text not null check (lang ~ '^([a-z]{2,3}(-[A-Z]{2})?|x-[a-z]{2,20}(-[a-z]{2,20}){0,2})$'),
  h text not null check (h ~ '^[0-9a-z]{1,8}$'),
  txt text not null check (char_length(txt) between 1 and 2000),
  made_at timestamptz not null default now(),
  primary key (lang, h)
);
alter table public.i18n_text enable row level security;
drop policy if exists "app words are public" on public.i18n_text;
create policy "app words are public" on public.i18n_text for select to anon, authenticated using (true);
revoke insert, update, delete, truncate on public.i18n_text from anon, authenticated;
grant select on public.i18n_text to anon, authenticated;

-- one language as {hash: text} (PostgREST pages tables at 1000 rows, so the app asks for one object instead)
create or replace function public.i18n_get(p_lang text)
 returns json language sql stable set search_path to ''
as $function$
  select coalesce(json_object_agg(t.h, t.txt), '{}'::json) from public.i18n_text t where t.lang = p_lang
$function$;
revoke all on function public.i18n_get(text) from public;
grant execute on function public.i18n_get(text) to anon, authenticated;

-- how many words each language already has (the app fills the most-used languages first)
create or replace function public.i18n_counts()
 returns json language sql stable set search_path to ''
as $function$
  select coalesce(json_object_agg(x.lang, x.n), '{}'::json)
    from (select t.lang, count(*) as n from public.i18n_text t group by t.lang) x
$function$;
revoke all on function public.i18n_counts() from public;
grant execute on function public.i18n_counts() to anon, authenticated;

-- only the server (which knows APP_PAY_SECRET) saves new words
create or replace function public.i18n_put(p_secret text, p_lang text, p_rows json)
 returns int language plpgsql security definer set search_path to ''
as $function$
declare n int;
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  if p_lang !~ '^([a-z]{2,3}(-[A-Z]{2})?|x-[a-z]{2,20}(-[a-z]{2,20}){0,2})$' or json_typeof(p_rows) <> 'object' then raise exception 'bad input'; end if;
  insert into public.i18n_text (lang, h, txt)
  select p_lang, e.key, e.value from json_each_text(p_rows) e
   where e.key ~ '^[0-9a-z]{1,8}$' and char_length(e.value) between 1 and 2000
   limit 400
  on conflict (lang, h) do update set txt = excluded.txt, made_at = now();
  get diagnostics n = row_count;
  return n;
end $function$;
revoke all on function public.i18n_put(text, text, json) from public;
grant execute on function public.i18n_put(text, text, json) to anon, authenticated;

-- 5. Every "Other" choice has a box to type in (owner: "when I click on Other, no search box is there"). The typed words
--    are kept next to the choice. care_team and reports already let signed-in users write all their columns; family
--    members and insurance policies use column grants, so the new columns are granted too.
alter table public.care_team add column if not exists role_other text
  constraint care_team_role_other_check check (role_other is null or char_length(role_other) between 1 and 60);
alter table public.reports add column if not exists kind_other text
  constraint reports_kind_other_check check (kind_other is null or char_length(kind_other) between 1 and 60);
alter table public.family_members add column if not exists relation_other text
  constraint family_members_relation_other_check check (relation_other is null or char_length(relation_other) between 1 and 60);
alter table public.family_members add column if not exists sex_other text
  constraint family_members_sex_other_check check (sex_other is null or char_length(sex_other) between 1 and 30);
alter table public.insurance_policies add column if not exists kind_other text
  constraint insurance_policies_kind_other_check check (kind_other is null or char_length(kind_other) between 1 and 60);
grant insert (relation_other, sex_other), update (relation_other, sex_other) on public.family_members to authenticated;
grant insert (kind_other), update (kind_other) on public.insurance_policies to authenticated;
