-- Doctor profiles: qualifications, registration, experience, languages, areas of care and a short "about".
-- Patients (and signed-out visitors) can read them; only the two owner accounts can change them.
-- Nothing is pre-filled: the doctors type their own details, and the app hides empty fields.
-- The table is public, so it must never hold contact details (phone numbers, emails) or who edited it.
-- Photos are not stored here: the owner sends them, and they are added to the app's files.

create table public.doctor_profiles (
  doctor text primary key check (doctor in ('anil', 'sid')),
  qualifications text not null default '' check (char_length(qualifications) <= 200),
  registration text not null default '' check (char_length(registration) <= 120),
  experience_years smallint check (experience_years between 0 and 70),
  languages text not null default '' check (char_length(languages) <= 120),
  focus text not null default '' check (char_length(focus) <= 300),
  about text not null default '' check (char_length(about) <= 1200),
  updated_at timestamptz not null default now()
);
alter table public.doctor_profiles enable row level security;
insert into public.doctor_profiles (doctor) values ('anil'), ('sid');

create policy "doctor profiles are public" on public.doctor_profiles for select to anon, authenticated using (true);
create policy "owners edit doctor profiles" on public.doctor_profiles for update to authenticated
  using (public.is_owner()) with check (public.is_owner());
-- only the two rows above ever exist; nobody adds or removes doctors through the API
revoke insert, delete, truncate on public.doctor_profiles from anon, authenticated;
revoke update on public.doctor_profiles from anon;

create or replace function public.dp_stamp() returns trigger language plpgsql set search_path = '' as $$
begin
  new.doctor := old.doctor;
  new.updated_at := now();
  return new;
end $$;
create trigger doctor_profiles_stamp before update on public.doctor_profiles for each row execute function public.dp_stamp();
