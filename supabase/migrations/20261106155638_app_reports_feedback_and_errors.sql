create table public.app_reports (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  user_id uuid default auth.uid(),
  kind text not null check (kind in ('feedback','error')),
  rating int check (rating between 1 and 5),
  page text check (char_length(page) <= 200),
  message text not null check (char_length(message) between 1 and 2000),
  resolved boolean not null default false
);
alter table public.app_reports enable row level security;
create policy "anyone can send a report" on public.app_reports for insert to anon, authenticated
  with check (user_id is null or user_id = (select auth.uid()));
create policy "read own or owner reads all" on public.app_reports for select to authenticated
  using (user_id = (select auth.uid()) or (select auth.jwt() ->> 'email') = 'doctoranantkapoor@gmail.com');
create policy "owner updates reports" on public.app_reports for update to authenticated
  using ((select auth.jwt() ->> 'email') = 'doctoranantkapoor@gmail.com')
  with check ((select auth.jwt() ->> 'email') = 'doctoranantkapoor@gmail.com');
create index app_reports_created_idx on public.app_reports (created_at desc);