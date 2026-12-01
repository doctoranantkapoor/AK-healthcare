create table if not exists public.health_plans (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  title text not null,
  data jsonb not null,
  picked int,
  missions jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now()
);
create index if not exists health_plans_user_idx on public.health_plans(user_id, created_at desc);
alter table public.health_plans enable row level security;
create policy "own plans select" on public.health_plans for select to authenticated using (user_id = (select auth.uid()));
create policy "own plans insert" on public.health_plans for insert to authenticated with check (user_id = (select auth.uid()));
create policy "own plans update" on public.health_plans for update to authenticated using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
create policy "own plans delete" on public.health_plans for delete to authenticated using (user_id = (select auth.uid()));
grant select, insert, update, delete on public.health_plans to authenticated;