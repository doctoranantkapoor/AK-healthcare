create table public.vitals (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  kind text not null check (kind in ('heart_rate','blood_pressure','spo2','glucose','temperature','weight','steps','sleep')),
  value numeric not null,
  value2 numeric,
  unit text not null,
  source text not null default 'manual',
  measured_at timestamptz not null default now(),
  created_at timestamptz not null default now()
);
create index vitals_user_kind_time_idx on public.vitals (user_id, kind, measured_at desc);

create table public.medicines (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  name text not null,
  dose text,
  times text[] not null default '{}',
  notes text,
  active boolean not null default true,
  created_at timestamptz not null default now()
);
create index medicines_user_idx on public.medicines (user_id);

create table public.medicine_logs (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  medicine_id bigint not null references public.medicines(id) on delete cascade,
  slot text not null,
  taken_on date not null,
  taken_at timestamptz not null default now(),
  unique (medicine_id, slot, taken_on)
);
create index medicine_logs_user_day_idx on public.medicine_logs (user_id, taken_on);
create index medicine_logs_medicine_idx on public.medicine_logs (medicine_id);

create table public.appointments (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  title text not null,
  doctor text,
  location text,
  starts_at timestamptz not null,
  notes text,
  done boolean not null default false,
  created_at timestamptz not null default now()
);
create index appointments_user_time_idx on public.appointments (user_id, starts_at);

alter table public.vitals enable row level security;
alter table public.medicines enable row level security;
alter table public.medicine_logs enable row level security;
alter table public.appointments enable row level security;

create policy "own vitals" on public.vitals for all to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "own medicines" on public.medicines for all to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "own medicine logs" on public.medicine_logs for all to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "own appointments" on public.appointments for all to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);