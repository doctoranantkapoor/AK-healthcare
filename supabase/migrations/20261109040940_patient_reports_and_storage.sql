create table if not exists public.reports (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  patient_name text,
  kind text not null default 'other' check (kind in ('xray','ultrasound','blood','ecg','prescription','other')),
  title text not null check (char_length(title) between 1 and 120),
  report_date date,
  notes text check (notes is null or char_length(notes) <= 3000),
  doctor_notes text check (doctor_notes is null or char_length(doctor_notes) <= 3000),
  shared boolean not null default true,
  file_path text,
  file_type text check (file_type is null or file_type in ('image/jpeg','image/png','image/webp','application/pdf')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists reports_user_idx on public.reports(user_id, created_at desc);
alter table public.reports enable row level security;

create policy "own reports read" on public.reports for select to authenticated using (user_id = (select auth.uid()));
create policy "own reports insert" on public.reports for insert to authenticated with check (user_id = (select auth.uid()));
create policy "own reports update" on public.reports for update to authenticated using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
create policy "own reports delete" on public.reports for delete to authenticated using (user_id = (select auth.uid()));
create policy "doctors read shared reports" on public.reports for select to authenticated using (shared and public.is_staff());
create policy "doctors write on shared reports" on public.reports for update to authenticated using (shared and public.is_staff()) with check (shared and public.is_staff());

create or replace function public.reports_guard() returns trigger language plpgsql set search_path to 'public' as $f$
begin
  new.updated_at := now();
  if auth.uid() is not null and auth.uid() = old.user_id then
    if new.doctor_notes is distinct from old.doctor_notes and not public.is_staff() then
      raise exception 'Only a doctor can write the doctor note';
    end if;
    if new.user_id <> old.user_id then raise exception 'That change is not allowed'; end if;
  else
    if new.user_id <> old.user_id or new.title <> old.title or new.kind <> old.kind or new.notes is distinct from old.notes
       or new.shared <> old.shared or new.file_path is distinct from old.file_path or new.file_type is distinct from old.file_type
       or new.report_date is distinct from old.report_date or new.patient_name is distinct from old.patient_name then
      raise exception 'Doctors can only write the doctor note';
    end if;
  end if;
  return new;
end $f$;
drop trigger if exists reports_guard on public.reports;
create trigger reports_guard before update on public.reports for each row execute function public.reports_guard();

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('reports', 'reports', false, 5242880, array['image/jpeg','image/png','image/webp','application/pdf'])
on conflict (id) do update set public = false, file_size_limit = 5242880, allowed_mime_types = excluded.allowed_mime_types;

create policy "reports files own insert" on storage.objects for insert to authenticated with check (bucket_id = 'reports' and (storage.foldername(name))[1] = (select auth.uid())::text);
create policy "reports files own read" on storage.objects for select to authenticated using (bucket_id = 'reports' and (storage.foldername(name))[1] = (select auth.uid())::text);
create policy "reports files own update" on storage.objects for update to authenticated using (bucket_id = 'reports' and (storage.foldername(name))[1] = (select auth.uid())::text);
create policy "reports files own delete" on storage.objects for delete to authenticated using (bucket_id = 'reports' and (storage.foldername(name))[1] = (select auth.uid())::text);
create policy "reports files doctors read shared" on storage.objects for select to authenticated using (
  bucket_id = 'reports' and public.is_staff() and exists (select 1 from public.reports r where r.file_path = storage.objects.name and r.shared));