create table public.feedback (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  kind text not null default 'idea' check (kind in ('problem','idea','praise')),
  page text,
  message text not null check (char_length(message) between 1 and 2000),
  sender text,
  status text not null default 'new' check (status in ('new','seen','done')),
  created_at timestamptz not null default now()
);
alter table public.feedback enable row level security;
create policy "feedback insert own" on public.feedback for insert to authenticated with check (user_id = auth.uid());
create policy "feedback read own or owner" on public.feedback for select to authenticated using (user_id = auth.uid() or auth.uid() = '6ed2a32e-3e8a-40df-b46a-7684a1badaca'::uuid);
create policy "feedback owner update" on public.feedback for update to authenticated using (auth.uid() = '6ed2a32e-3e8a-40df-b46a-7684a1badaca'::uuid) with check (auth.uid() = '6ed2a32e-3e8a-40df-b46a-7684a1badaca'::uuid);
create index feedback_created_idx on public.feedback (created_at desc);