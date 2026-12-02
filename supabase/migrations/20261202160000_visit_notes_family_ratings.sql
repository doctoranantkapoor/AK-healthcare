-- Features found missing when AK Healthcare was compared with Apollo 24|7, Practo, MyChart, Eka Care and the NHS App
-- (2026-12-02):
--   visit_notes     the doctor's notes and prescription after a consultation (only the clinic doctors write them;
--                   the patient reads their own; the database stamps the patient, the doctor and the times)
--   visit_intake    the patient's short pre-visit form for a booking (why they are coming, since when)
--   visit_ratings   a private 1 to 5 star rating after a consultation (only the owners read them)
--   family_members  people a patient books for (children, parents); kept private to that patient
--   due_followups() the server's follow-up reminders on the follow-up date (needs the server secret)

-- ------------------------------------------------------------------ visit notes and prescription
create table public.visit_notes (
  booking_id bigint primary key references public.bookings (id) on delete cascade,
  user_id uuid not null references auth.users (id) on delete cascade,  -- the patient; copied from the booking
  doctor text not null check (doctor in ('anil', 'sid')),                -- who wrote it; from the signed-in account
  complaint text check (char_length(complaint) <= 500),
  diagnosis text check (char_length(diagnosis) <= 1000),
  medicines jsonb not null default '[]'::jsonb
    check (jsonb_typeof(medicines) = 'array' and jsonb_array_length(medicines) <= 12 and pg_column_size(medicines) <= 12000),
  tests text check (char_length(tests) <= 600),
  advice text check (char_length(advice) <= 1500),
  follow_up date,
  follow_up_sent boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index visit_notes_user_idx on public.visit_notes (user_id);
create index visit_notes_follow_idx on public.visit_notes (follow_up) where not follow_up_sent;

create or replace function public.visit_notes_stamp()
 returns trigger language plpgsql set search_path to ''
as $function$
begin
  if tg_op = 'INSERT' then
    new.doctor := public.staff_doctor();
    if new.doctor is null then raise exception 'Only the clinic doctors can write visit notes'; end if;
    select b.user_id into new.user_id from public.bookings b where b.id = new.booking_id;
    if new.user_id is null then raise exception 'Booking not found'; end if;
    new.created_at := now();
    new.updated_at := now();
    new.follow_up_sent := false;
  else
    new.booking_id := old.booking_id; new.user_id := old.user_id; new.doctor := old.doctor; new.created_at := old.created_at;
    if new.follow_up is distinct from old.follow_up then new.follow_up_sent := false; end if;
    -- marking a follow-up reminder as sent is not an edit of the notes
    if (new.complaint, new.diagnosis, new.medicines, new.tests, new.advice, new.follow_up)
       is distinct from (old.complaint, old.diagnosis, old.medicines, old.tests, old.advice, old.follow_up) then
      new.updated_at := now();
    else
      new.updated_at := old.updated_at;
    end if;
  end if;
  return new;
end $function$;
create trigger visit_notes_stamp before insert or update on public.visit_notes
  for each row execute function public.visit_notes_stamp();

alter table public.visit_notes enable row level security;
revoke all on public.visit_notes from anon, authenticated;
grant select on public.visit_notes to authenticated;
grant insert (booking_id, complaint, diagnosis, medicines, tests, advice, follow_up) on public.visit_notes to authenticated;
grant update (complaint, diagnosis, medicines, tests, advice, follow_up) on public.visit_notes to authenticated;
create policy "patient reads own notes, doctors read all" on public.visit_notes
  for select to authenticated using (user_id = (select auth.uid()) or (select public.is_owner()));
create policy "clinic doctors write notes" on public.visit_notes
  for insert to authenticated with check ((select public.is_owner()) and doctor = (select public.staff_doctor()));
create policy "the writing doctor changes them" on public.visit_notes
  for update to authenticated using (doctor = (select public.staff_doctor())) with check (doctor = (select public.staff_doctor()));

-- ------------------------------------------------------------------ pre-visit form
create table public.visit_intake (
  booking_id bigint primary key references public.bookings (id) on delete cascade,
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  reason text not null check (char_length(btrim(reason)) between 1 and 300),
  since text check (since in ('today', 'days', 'week', 'month', 'longer')),
  details text check (char_length(details) <= 1500),
  allergies text check (char_length(allergies) <= 500),        -- filled from the patient's own details; they can edit
  current_meds text check (char_length(current_meds) <= 1000), -- filled from the patient's medicine list; they can edit
  updated_at timestamptz not null default now()
);
create or replace function public.touch_updated_at()
 returns trigger language plpgsql set search_path to ''
as $function$ begin new.updated_at := now(); return new; end $function$;
create trigger visit_intake_touch before update on public.visit_intake for each row execute function public.touch_updated_at();

alter table public.visit_intake enable row level security;
revoke all on public.visit_intake from anon, authenticated;
grant select on public.visit_intake to authenticated;
grant insert (booking_id, reason, since, details, allergies, current_meds) on public.visit_intake to authenticated;
grant update (reason, since, details, allergies, current_meds) on public.visit_intake to authenticated;
create policy "patient reads own form, doctors read all" on public.visit_intake
  for select to authenticated using (user_id = (select auth.uid()) or (select public.is_owner()));
create policy "patient fills the form for own booking" on public.visit_intake
  for insert to authenticated with check (
    user_id = (select auth.uid())
    and exists (select 1 from public.bookings b where b.id = booking_id and b.user_id = (select auth.uid()) and b.status <> 'cancelled'));
create policy "patient changes own form" on public.visit_intake
  for update to authenticated using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));

-- ------------------------------------------------------------------ private rating after a consultation
create table public.visit_ratings (
  booking_id bigint primary key references public.bookings (id) on delete cascade,
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  stars smallint not null check (stars between 1 and 5),
  comment text check (char_length(comment) <= 1000),
  created_at timestamptz not null default now()
);
alter table public.visit_ratings enable row level security;
revoke all on public.visit_ratings from anon, authenticated;
grant select on public.visit_ratings to authenticated;
grant insert (booking_id, stars, comment) on public.visit_ratings to authenticated;
create policy "patient reads own rating, owners read all" on public.visit_ratings
  for select to authenticated using (user_id = (select auth.uid()) or (select public.is_owner()));
create policy "patient rates own paid consultation once its time has come" on public.visit_ratings
  for insert to authenticated with check (
    user_id = (select auth.uid())
    and exists (select 1 from public.bookings b where b.id = booking_id and b.user_id = (select auth.uid())
                and b.status <> 'cancelled' and (b.paid_at is not null or b.status = 'confirmed') and b.starts_at <= now()));

-- ------------------------------------------------------------------ family members (people a patient books for)
create table public.family_members (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  name text not null check (char_length(btrim(name)) between 1 and 80),
  relation text not null check (relation in ('child', 'spouse', 'parent', 'sibling', 'grandparent', 'other')),
  birth_date date check (birth_date >= date '1900-01-01'),
  sex text check (sex in ('female', 'male', 'other')),
  created_at timestamptz not null default now()
);
create index family_members_user_idx on public.family_members (user_id);
alter table public.family_members enable row level security;
revoke all on public.family_members from anon, authenticated;
grant select, delete on public.family_members to authenticated;
grant insert (name, relation, birth_date, sex) on public.family_members to authenticated;
grant update (name, relation, birth_date, sex) on public.family_members to authenticated;
create policy "own family: read" on public.family_members for select to authenticated using (user_id = (select auth.uid()));
create policy "own family: add" on public.family_members for insert to authenticated with check (user_id = (select auth.uid()));
-- at most 10 per patient (a trigger, because a policy can't count rows of its own table)
create or replace function public.family_members_limit()
 returns trigger language plpgsql set search_path to ''
as $function$
begin
  if (select count(*) from public.family_members f where f.user_id = new.user_id) >= 10 then
    raise exception 'You can add up to 10 family members';
  end if;
  return new;
end $function$;
create trigger family_members_limit before insert on public.family_members
  for each row execute function public.family_members_limit();
create policy "own family: change" on public.family_members for update to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
create policy "own family: remove" on public.family_members for delete to authenticated using (user_id = (select auth.uid()));

-- ------------------------------------------------------------------ follow-up reminders (server only)
-- Called by /api/cron/reminders every minute. From 9 am India time on the follow-up date, returns each follow-up once
-- and marks it sent.
create or replace function public.due_followups(p_secret text)
 returns json language plpgsql security definer set search_path to ''
as $function$
declare out json;
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  if extract(hour from (now() at time zone 'Asia/Kolkata')) < 9 then return '[]'::json; end if;
  with due as (
    update public.visit_notes v set follow_up_sent = true
     where not v.follow_up_sent and v.follow_up is not null
       and v.follow_up between (now() at time zone 'Asia/Kolkata')::date - 2 and (now() at time zone 'Asia/Kolkata')::date
    returning v.booking_id, v.user_id, v.doctor, v.follow_up
  )
  select coalesce(json_agg(json_build_object('booking', booking_id, 'user', user_id, 'doctor', doctor, 'date', follow_up)), '[]'::json)
    into out from due;
  return out;
end $function$;
revoke all on function public.due_followups(text) from public;
grant execute on function public.due_followups(text) to anon, authenticated;
