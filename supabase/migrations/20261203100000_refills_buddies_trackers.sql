-- Features found missing when AK Healthcare was compared with 27 health apps (2026-12-03):
--   medicines.stock   pills or doses left; ticking a dose counts down, unticking counts back (Medisafe, PharmEasy, Netmeds)
--   due_refills()     a morning push when a medicine has about 3 days left
--   med_buddies       a family member who is told when a dose is missed (Medisafe "Medfriend"); the patient adds them,
--                     the patient or the family member can remove it
--   due_missed()      the missed-dose push to those family members, 60 to 75 minutes after an unticked dose
--   visit_arrivals    "I've arrived" for a clinic visit on the day (Kaiser, MyChart check-in)
--   water_logs        glasses of water a day (HealthifyMe, CareClinic)
--   cycle_logs        period start and end dates (Flo, CareClinic)
--   vaccinations      vaccines a patient or their family were given; a record only, no schedule (NHS App, ABHA)
--   due_visit_reminders() now also says whether the pre-visit form was filled in (Zocdoc form reminders)
-- Every table is private to its owner (RLS), with column grants so the database, not the app, stamps owners and times.

-- ------------------------------------------------------------------ shared: at most N rows per patient
create or replace function public.per_user_limit()
 returns trigger language plpgsql set search_path to ''
as $function$
declare n int;
begin
  execute format('select count(*) from %I.%I where user_id = $1', tg_table_schema, tg_table_name) into n using new.user_id;
  if n >= tg_argv[0]::int then
    raise exception 'You can keep up to % of these.', tg_argv[0];
  end if;
  return new;
end $function$;
revoke all on function public.per_user_limit() from public, anon, authenticated;

-- ------------------------------------------------------------------ pills left
alter table public.medicines add column if not exists stock integer check (stock is null or stock between 0 and 10000);

create or replace function public.medicine_stock_track()
 returns trigger language plpgsql security definer set search_path to ''
as $function$
begin
  if tg_op = 'INSERT' then
    update public.medicines set stock = greatest(stock - 1, 0)
     where id = new.medicine_id and user_id = new.user_id and stock is not null;
    return new;
  end if;
  update public.medicines set stock = least(stock + 1, 10000)
   where id = old.medicine_id and user_id = old.user_id and stock is not null;
  return old;
end $function$;
revoke all on function public.medicine_stock_track() from public, anon, authenticated;
drop trigger if exists medicine_stock_track on public.medicine_logs;
create trigger medicine_stock_track after insert or delete on public.medicine_logs
  for each row execute function public.medicine_stock_track();

alter table public.dose_reminders drop constraint if exists dose_reminders_kind_check;
alter table public.dose_reminders add constraint dose_reminders_kind_check check (kind in ('now', 'again', 'refill', 'missed'));

create or replace function public.due_refills(p_secret text)
 returns json language plpgsql security definer set search_path to ''
as $function$
declare
  t timestamp := now() at time zone 'Asia/Kolkata';
  d date := (now() at time zone 'Asia/Kolkata')::date;
  out json;
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  if extract(hour from t) <> 9 then return '[]'::json; end if;  -- once a day, in the 9 o'clock hour
  with low as (
    select m.id, m.user_id, m.name, m.stock, cardinality(m.times) as per_day
      from public.medicines m
     where m.active and m.stock is not null and cardinality(m.times) > 0
       and m.stock <= cardinality(m.times) * 3
       and exists (select 1 from public.push_subs p where p.user_id = m.user_id)
  ), fresh as (
    insert into public.dose_reminders (medicine_id, slot, day, kind)
    select id, 'refill', d, 'refill' from low on conflict do nothing
    returning medicine_id
  )
  select coalesce(json_agg(json_build_object('user', l.user_id, 'id', l.id, 'name', l.name, 'stock', l.stock,
                                             'per_day', l.per_day)), '[]'::json)
    into out from low l join fresh f on f.medicine_id = l.id;
  return out;
end $function$;
revoke all on function public.due_refills(text) from public;
grant execute on function public.due_refills(text) to anon, authenticated;

-- ------------------------------------------------------------------ family member told about a missed dose
create table if not exists public.med_buddies (
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  buddy_email text not null check (char_length(buddy_email) <= 200 and buddy_email = lower(buddy_email)
                                   and buddy_email ~ '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$'),
  my_name text not null check (char_length(my_name) between 1 and 80),  -- how the family member sees the patient
  created_at timestamptz not null default now(),
  primary key (user_id, buddy_email)
);
create index if not exists med_buddies_email_idx on public.med_buddies (buddy_email);
alter table public.med_buddies enable row level security;
revoke all on public.med_buddies from anon, authenticated;
grant select, delete on public.med_buddies to authenticated;
grant insert (buddy_email, my_name) on public.med_buddies to authenticated;
create policy "buddies: the patient and the family member see it" on public.med_buddies for select to authenticated
  using (user_id = (select auth.uid()) or buddy_email = lower((select auth.jwt()) ->> 'email'));
create policy "buddies: the patient adds someone else" on public.med_buddies for insert to authenticated
  with check (user_id = (select auth.uid()) and buddy_email <> lower((select auth.jwt()) ->> 'email'));
create policy "buddies: the patient or the family member removes it" on public.med_buddies for delete to authenticated
  using (user_id = (select auth.uid()) or buddy_email = lower((select auth.jwt()) ->> 'email'));
drop trigger if exists med_buddies_limit on public.med_buddies;
create trigger med_buddies_limit before insert on public.med_buddies for each row execute function public.per_user_limit('3');

create or replace function public.due_missed(p_secret text)
 returns json language plpgsql security definer set search_path to ''
as $function$
declare
  t timestamp := now() at time zone 'Asia/Kolkata';
  d date := (now() at time zone 'Asia/Kolkata')::date;
  out json;
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  with slots as (
    select m.id, m.user_id, m.name, s.slot, d + s.slot::time as at, m.created_at at time zone 'Asia/Kolkata' as added
      from public.medicines m cross join lateral unnest(m.times) as s(slot)
     where m.active and s.slot ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'
       and exists (select 1 from public.med_buddies b where b.user_id = m.user_id)
  ), due as (
    select x.* from slots x
     where x.at <= t - interval '60 minutes' and x.at > t - interval '75 minutes'
       and x.added < x.at  -- the medicine was on the list before that dose was due
       and not exists (select 1 from public.medicine_logs l where l.medicine_id = x.id and l.slot = x.slot and l.taken_on = d)
  ), fresh as (
    insert into public.dose_reminders (medicine_id, slot, day, kind)
    select id, slot, d, 'missed' from due on conflict do nothing
    returning medicine_id, slot
  )
  select coalesce(json_agg(json_build_object('buddy', b.buddy_email, 'who', b.my_name, 'name', u.name, 'slot', u.slot)), '[]'::json)
    into out
    from due u join fresh f on f.medicine_id = u.id and f.slot = u.slot
    join public.med_buddies b on b.user_id = u.user_id;
  return out;
end $function$;
revoke all on function public.due_missed(text) from public;
grant execute on function public.due_missed(text) to anon, authenticated;

-- ------------------------------------------------------------------ "I've arrived" at the clinic
create table if not exists public.visit_arrivals (
  booking_id bigint primary key references public.bookings (id) on delete cascade,
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  arrived_at timestamptz not null default now()
);
alter table public.visit_arrivals enable row level security;
revoke all on public.visit_arrivals from anon, authenticated;
grant select on public.visit_arrivals to authenticated;
grant insert (booking_id) on public.visit_arrivals to authenticated;
create policy "arrivals: the patient and the clinic see them" on public.visit_arrivals for select to authenticated
  using (user_id = (select auth.uid()) or (select public.is_staff()));
create policy "arrivals: the patient, for an own confirmed clinic visit around its time" on public.visit_arrivals
  for insert to authenticated with check (
    user_id = (select auth.uid()) and exists (
      select 1 from public.bookings b
       where b.id = booking_id and b.user_id = (select auth.uid()) and b.kind = 'appointment' and b.status = 'confirmed'
         and now() between b.starts_at - interval '3 hours' and b.starts_at + interval '2 hours'));

-- ------------------------------------------------------------------ water
create table if not exists public.water_logs (
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  day date not null,
  glasses smallint not null check (glasses between 0 and 40),
  updated_at timestamptz not null default now(),
  primary key (user_id, day)
);
alter table public.water_logs enable row level security;
revoke all on public.water_logs from anon, authenticated;
grant select, delete on public.water_logs to authenticated;
grant insert (day, glasses), update (day, glasses) on public.water_logs to authenticated;  -- upsert sets both
create policy "water: own" on public.water_logs for all to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));

-- ------------------------------------------------------------------ periods
create table if not exists public.cycle_logs (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  start_date date not null check (start_date >= date '2000-01-01'),
  end_date date check (end_date is null or end_date between start_date and start_date + 15),
  created_at timestamptz not null default now(),
  unique (user_id, start_date)
);
alter table public.cycle_logs enable row level security;
revoke all on public.cycle_logs from anon, authenticated;
grant select, delete on public.cycle_logs to authenticated;
grant insert (start_date, end_date), update (end_date) on public.cycle_logs to authenticated;
create policy "cycle: own" on public.cycle_logs for all to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
drop trigger if exists cycle_logs_limit on public.cycle_logs;
create trigger cycle_logs_limit before insert on public.cycle_logs for each row execute function public.per_user_limit('300');

-- ------------------------------------------------------------------ vaccines given (a record, not a schedule)
create table if not exists public.vaccinations (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  person text not null check (char_length(person) between 1 and 80),
  vaccine text not null check (char_length(vaccine) between 1 and 80),
  dose text check (dose is null or char_length(dose) <= 40),
  given_on date not null check (given_on >= date '1900-01-01'),
  note text check (note is null or char_length(note) <= 300),
  created_at timestamptz not null default now()
);
create index if not exists vaccinations_user_idx on public.vaccinations (user_id, given_on desc);
alter table public.vaccinations enable row level security;
revoke all on public.vaccinations from anon, authenticated;
grant select, delete on public.vaccinations to authenticated;
grant insert (person, vaccine, dose, given_on, note) on public.vaccinations to authenticated;
create policy "vaccines: own" on public.vaccinations for all to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
drop trigger if exists vaccinations_limit on public.vaccinations;
create trigger vaccinations_limit before insert on public.vaccinations for each row execute function public.per_user_limit('300');

-- ------------------------------------------------------------------ visit reminders also say whether the form is filled in
create or replace function public.due_visit_reminders(p_secret text)
 returns json language plpgsql security definer set search_path to ''
as $function$
declare out json;
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  with due as (
    select b.id, b.user_id, b.kind as bkind, b.doctor, b.starts_at,
           case when b.starts_at > now() + interval '2 hours' then 'day' else 'hour' end as kind
      from public.bookings b
     where b.status = 'confirmed'
       and ((b.starts_at between now() + interval '23 hours' and now() + interval '24 hours')
         or (b.kind = 'appointment' and b.starts_at between now() + interval '1 minute' and now() + interval '60 minutes'))
  ), fresh as (
    insert into public.call_reminders (booking_id, kind)
    select id, kind from due on conflict do nothing returning booking_id, kind
  )
  select coalesce(json_agg(json_build_object('booking', d.id, 'user', d.user_id, 'bkind', d.bkind, 'doctor', d.doctor,
                                             'starts_at', d.starts_at, 'kind', d.kind,
                                             'form', exists (select 1 from public.visit_intake i where i.booking_id = d.id))), '[]'::json)
    into out from due d join fresh f on f.booking_id = d.id and f.kind = d.kind;
  return out;
end $function$;
revoke all on function public.due_visit_reminders(text) from public;
grant execute on function public.due_visit_reminders(text) to anon, authenticated;
