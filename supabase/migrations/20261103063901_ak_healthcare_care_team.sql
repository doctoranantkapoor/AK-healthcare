create table public.care_team (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  name text not null,
  role text not null check (role in ('main_doctor','dentist','reception','specialist','other')),
  phone text,
  created_at timestamptz not null default now()
);
create index care_team_user_idx on public.care_team (user_id);
alter table public.care_team enable row level security;
create policy "own care team" on public.care_team for all to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);