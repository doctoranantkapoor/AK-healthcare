create table if not exists public.app_code (part int primary key, body text not null);
alter table public.app_code enable row level security;
drop policy if exists app_code_read on public.app_code;
create policy app_code_read on public.app_code for select to anon, authenticated using (true);
revoke insert, update, delete on public.app_code from anon, authenticated;