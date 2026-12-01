create table if not exists public.pulse_logs (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users on delete cascade,
  day date not null,
  answers jsonb not null,
  score int not null,
  created_at timestamptz default now(),
  unique (user_id, day)
);
alter table public.pulse_logs enable row level security;
create policy pulse_select on public.pulse_logs for select to authenticated using (user_id = (select auth.uid()));
create policy pulse_insert on public.pulse_logs for insert to authenticated with check (user_id = (select auth.uid()));
create policy pulse_update on public.pulse_logs for update to authenticated using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
create policy pulse_delete on public.pulse_logs for delete to authenticated using (user_id = (select auth.uid()));
grant select, insert, update, delete on public.pulse_logs to authenticated;