-- Sleep log and walking/exercise log (2026-12-06), from the comparison with Samsung Health, Fitbit, Google Fit,
-- Cult.fit and Ultrahuman. One row per person per day, like water_logs. Own rows only.

create table if not exists public.sleep_logs (
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  day date not null check (day >= date '2000-01-01'),          -- the morning you woke up
  hours numeric(4, 2) not null check (hours between 0 and 16),
  quality smallint check (quality is null or quality between 1 and 3),  -- 1 poor, 2 okay, 3 good
  updated_at timestamptz not null default now(),
  primary key (user_id, day)
);
alter table public.sleep_logs enable row level security;
revoke all on public.sleep_logs from anon, authenticated;
grant select, delete on public.sleep_logs to authenticated;
grant insert (day, hours, quality), update (hours, quality) on public.sleep_logs to authenticated;
create policy "sleep: own" on public.sleep_logs for all to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));

create table if not exists public.activity_logs (
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  day date not null check (day >= date '2000-01-01'),
  minutes smallint not null check (minutes between 0 and 720),
  steps integer check (steps is null or steps between 0 and 100000),
  updated_at timestamptz not null default now(),
  primary key (user_id, day)
);
alter table public.activity_logs enable row level security;
revoke all on public.activity_logs from anon, authenticated;
grant select, delete on public.activity_logs to authenticated;
grant insert (day, minutes, steps), update (minutes, steps) on public.activity_logs to authenticated;
create policy "activity: own" on public.activity_logs for all to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
