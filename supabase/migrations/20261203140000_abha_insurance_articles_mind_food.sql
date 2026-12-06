-- ABHA health ID, insurance policies, doctors' articles, mental-health check results and a food log (2026-12-03).
-- Patient data is private to its owner (RLS). Articles: published ones are public; only the clinic's doctors write,
-- and only the writing doctor changes or deletes an article (the doctor is stamped by the database).

-- ------------------------------------------------------------------ ABHA (Ayushman Bharat Health Account) on the profile
alter table public.profiles add column if not exists abha_number text
  check (abha_number is null or abha_number ~ '^[0-9]{14}$');
alter table public.profiles add column if not exists abha_address text
  check (abha_address is null or abha_address ~ '^[a-z0-9._]{3,50}@[a-z]{2,10}$');

-- ------------------------------------------------------------------ insurance policies (a record; the app sells nothing)
create table if not exists public.insurance_policies (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  kind text not null check (kind in ('private', 'employer', 'government', 'other')),
  insurer text not null check (char_length(btrim(insurer)) between 1 and 80),
  policy_no text not null check (char_length(btrim(policy_no)) between 1 and 40),
  member_id text check (member_id is null or char_length(member_id) <= 40),
  tpa text check (tpa is null or char_length(tpa) <= 80),
  helpline text check (helpline is null or helpline ~ '^[0-9+ -]{3,20}$'),
  covers text check (covers is null or char_length(covers) <= 120),
  sum_insured integer check (sum_insured is null or sum_insured between 0 and 100000000),
  valid_until date check (valid_until is null or valid_until >= date '2000-01-01'),
  created_at timestamptz not null default now()
);
create index if not exists insurance_policies_user_idx on public.insurance_policies (user_id);
alter table public.insurance_policies enable row level security;
revoke all on public.insurance_policies from anon, authenticated;
grant select, delete on public.insurance_policies to authenticated;
grant insert (kind, insurer, policy_no, member_id, tpa, helpline, covers, sum_insured, valid_until),
      update (kind, insurer, policy_no, member_id, tpa, helpline, covers, sum_insured, valid_until)
   on public.insurance_policies to authenticated;
create policy "insurance: own" on public.insurance_policies for all to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
drop trigger if exists insurance_policies_limit on public.insurance_policies;
create trigger insurance_policies_limit before insert on public.insurance_policies
  for each row execute function public.per_user_limit('10');

-- ------------------------------------------------------------------ articles written by the clinic's doctors
create table if not exists public.articles (
  id bigint generated always as identity primary key,
  doctor text not null check (doctor in ('anil', 'sid')),
  title text not null check (char_length(btrim(title)) between 5 and 120),
  summary text check (summary is null or char_length(summary) <= 240),
  body text not null check (char_length(btrim(body)) between 50 and 20000),
  topic text check (topic is null or char_length(topic) <= 40),
  status text not null default 'draft' check (status in ('draft', 'published')),
  ai_draft boolean not null default false,          -- started from an AI first draft (the doctor checked and edited it)
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  published_at timestamptz
);
create index if not exists articles_published_idx on public.articles (status, published_at desc);

create or replace function public.articles_stamp()
 returns trigger language plpgsql set search_path to ''
as $function$
begin
  if tg_op = 'INSERT' then
    new.doctor := public.staff_doctor();
    if new.doctor is null then raise exception 'Only the clinic doctors can write articles'; end if;
    new.created_at := now();
    new.updated_at := now();
    new.published_at := case when new.status = 'published' then now() end;
  else
    new.doctor := old.doctor; new.created_at := old.created_at; new.ai_draft := old.ai_draft;
    new.updated_at := now();
    if new.status = 'published' and old.status <> 'published' then new.published_at := now(); end if;
    if new.status = 'draft' then new.published_at := null; end if;
  end if;
  return new;
end $function$;
drop trigger if exists articles_stamp on public.articles;
create trigger articles_stamp before insert or update on public.articles
  for each row execute function public.articles_stamp();

alter table public.articles enable row level security;
revoke all on public.articles from anon, authenticated;
grant select on public.articles to anon, authenticated;
grant insert (title, summary, body, topic, status, ai_draft) on public.articles to authenticated;
grant update (title, summary, body, topic, status) on public.articles to authenticated;
grant delete on public.articles to authenticated;
create policy "articles: published are public" on public.articles for select to anon
  using (status = 'published');
create policy "articles: published, and drafts for the doctors" on public.articles for select to authenticated
  using (status = 'published' or (select public.is_owner()));
create policy "articles: clinic doctors write" on public.articles for insert to authenticated
  with check ((select public.is_owner()) and doctor = (select public.staff_doctor()));
create policy "articles: the writing doctor changes" on public.articles for update to authenticated
  using (doctor = (select public.staff_doctor())) with check (doctor = (select public.staff_doctor()));
create policy "articles: the writing doctor deletes" on public.articles for delete to authenticated
  using (doctor = (select public.staff_doctor()));

-- ------------------------------------------------------------------ mental-health check results (PHQ-9, GAD-7 scores)
create table if not exists public.mind_checks (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  kind text not null check (kind in ('phq9', 'gad7')),
  score smallint not null check ((kind = 'phq9' and score between 0 and 27) or (kind = 'gad7' and score between 0 and 21)),
  created_at timestamptz not null default now()
);
create index if not exists mind_checks_user_idx on public.mind_checks (user_id, created_at desc);
alter table public.mind_checks enable row level security;
revoke all on public.mind_checks from anon, authenticated;
grant select, delete on public.mind_checks to authenticated;
grant insert (kind, score) on public.mind_checks to authenticated;
create policy "mind checks: own" on public.mind_checks for all to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
drop trigger if exists mind_checks_limit on public.mind_checks;
create trigger mind_checks_limit before insert on public.mind_checks for each row execute function public.per_user_limit('500');

-- ------------------------------------------------------------------ food log
create table if not exists public.food_logs (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  day date not null check (day >= date '2020-01-01'),
  meal text not null check (meal in ('breakfast', 'lunch', 'dinner', 'snack')),
  what text not null check (char_length(btrim(what)) between 1 and 300),
  created_at timestamptz not null default now()
);
create index if not exists food_logs_user_idx on public.food_logs (user_id, day desc);
alter table public.food_logs enable row level security;
revoke all on public.food_logs from anon, authenticated;
grant select, delete on public.food_logs to authenticated;
grant insert (day, meal, what) on public.food_logs to authenticated;
create policy "food: own" on public.food_logs for all to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
drop trigger if exists food_logs_limit on public.food_logs;
create trigger food_logs_limit before insert on public.food_logs for each row execute function public.per_user_limit('5000');
