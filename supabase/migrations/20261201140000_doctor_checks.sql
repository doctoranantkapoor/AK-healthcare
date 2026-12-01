-- Doctor checks (1 Dec 2026): a patient asks Dr. Anil Kapoor or Dr. Siddharth Kapoor to check an AI answer, or a
-- teeth photo check. Only the named doctor can answer; the patient can never write the doctor's verdict or reply.
-- Free for now; a patient may have at most 3 questions waiting at a time.

create table public.doctor_checks (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  patient_name text check (char_length(patient_name) <= 120),
  doctor text not null check (doctor in ('anil', 'sid')),
  kind text not null default 'answer' check (kind in ('answer', 'teeth')),
  question text not null check (char_length(question) between 1 and 2000),
  ai_answer text not null check (char_length(ai_answer) between 1 and 8000),
  photos text[] not null default '{}' check (cardinality(photos) <= 3),
  status text not null default 'waiting' check (status in ('waiting', 'answered')),
  verdict text check (verdict in ('correct', 'changed')),
  reply text check (char_length(reply) <= 4000),
  answered_by text,
  created_at timestamptz not null default now(),
  answered_at timestamptz,
  check ((status = 'waiting' and verdict is null) or (status = 'answered' and verdict is not null and answered_at is not null)),
  check (verdict is distinct from 'changed' or length(trim(coalesce(reply, ''))) > 0)
);
create index doctor_checks_doc on public.doctor_checks (doctor, status, created_at desc);
create index doctor_checks_user on public.doctor_checks (user_id, created_at desc);
alter table public.doctor_checks enable row level security;

-- how many questions this patient has waiting (a patient may have 3 at a time)
create or replace function public.dc_open_count() returns integer language sql stable security definer set search_path = '' as $$
  select count(*)::int from public.doctor_checks where user_id = (select auth.uid()) and status = 'waiting'
$$;
-- teeth photos must be in the patient's own folder
create or replace function public.dc_photos_ok(ps text[]) returns boolean language sql stable set search_path = '' as $$
  select coalesce(bool_and(p like (select auth.uid())::text || '/%' and p not like '%..%'), true) from unnest(ps) p
$$;

create policy dc_read on public.doctor_checks for select to authenticated
  using (user_id = (select auth.uid()) or (public.is_staff() and doctor = public.staff_doctor()));
create policy dc_ask on public.doctor_checks for insert to authenticated
  with check (
    user_id = (select auth.uid()) and status = 'waiting' and verdict is null and reply is null
    and answered_at is null and answered_by is null
    and public.dc_open_count() < 3 and public.dc_photos_ok(photos)
  );
create policy dc_answer on public.doctor_checks for update to authenticated
  using (public.is_staff() and doctor = public.staff_doctor())
  with check (public.is_staff() and doctor = public.staff_doctor());

revoke all on public.doctor_checks from anon, authenticated;
grant select on public.doctor_checks to authenticated;
grant insert (patient_name, doctor, kind, question, ai_answer, photos) on public.doctor_checks to authenticated;
grant update (status, verdict, reply) on public.doctor_checks to authenticated;

-- the database stamps who answered and when
create or replace function public.dc_stamp() returns trigger language plpgsql set search_path = '' as $$
begin
  if new.status = 'answered' then
    new.answered_at := now();
    new.answered_by := lower(coalesce(auth.jwt() ->> 'email', ''));
  else
    new.verdict := null;
    new.answered_at := null;
    new.answered_by := null;
  end if;
  return new;
end $$;
create trigger doctor_checks_stamp before update on public.doctor_checks for each row execute function public.dc_stamp();

-- private bucket for teeth photos; a doctor can open only photos sent to them
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('dental-photos', 'dental-photos', false, 5242880, array['image/jpeg', 'image/png', 'image/webp'])
on conflict (id) do nothing;

create policy "dental photo upload" on storage.objects for insert to authenticated
  with check (bucket_id = 'dental-photos' and (storage.foldername(name))[1] = (select auth.uid())::text);
create policy "dental photo read" on storage.objects for select to authenticated
  using (
    bucket_id = 'dental-photos'
    and ((storage.foldername(name))[1] = (select auth.uid())::text
      or (public.is_staff() and exists (
        select 1 from public.doctor_checks c where c.doctor = public.staff_doctor() and name = any (c.photos))))
  );
