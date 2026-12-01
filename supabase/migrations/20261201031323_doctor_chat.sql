-- which doctor the signed-in staff member is
create or replace function public.staff_doctor() returns text language sql stable set search_path = '' as $$
  select case lower(coalesce(auth.jwt() ->> 'email', ''))
    when 'doctoranantkapoor@gmail.com' then 'anil'
    when 'doctorsiddarthkapoor@gmail.com' then 'sid'
    else null end
$$;

-- chat is open only after a paid physical appointment with that doctor
create or replace function public.chat_unlocked(p uuid, d text) returns boolean language sql stable security definer set search_path = '' as $$
  select exists (
    select 1 from public.bookings b
    where b.user_id = p and b.kind = 'appointment' and b.paid_at is not null and b.status <> 'cancelled'
      and ((d = 'anil' and b.doctor ilike '%anil%') or (d = 'sid' and b.doctor ilike '%siddharth%'))
  )
$$;
revoke all on function public.chat_unlocked(uuid, text) from public, anon;
grant execute on function public.chat_unlocked(uuid, text) to authenticated;

create table public.doctor_chat (
  id bigint generated always as identity primary key,
  patient_id uuid not null,
  doctor text not null check (doctor in ('anil','sid')),
  sender text not null check (sender in ('patient','doctor')),
  sender_id uuid not null default auth.uid(),
  kind text not null check (kind in ('text','voice')),
  body text check (body is null or length(body) <= 2000),
  audio_path text,
  audio_secs int check (audio_secs is null or (audio_secs >= 0 and audio_secs <= 600)),
  created_at timestamptz not null default now(),
  check ((kind = 'text' and body is not null and length(trim(body)) > 0 and audio_path is null)
      or (kind = 'voice' and audio_path is not null and audio_path like patient_id::text || '/' || doctor || '/%'))
);
create index doctor_chat_thread on public.doctor_chat (patient_id, doctor, id);
alter table public.doctor_chat enable row level security;

create policy chat_read on public.doctor_chat for select to authenticated
  using (patient_id = (select auth.uid()) or (public.is_staff() and doctor = public.staff_doctor()));
create policy chat_send on public.doctor_chat for insert to authenticated
  with check (
    sender_id = (select auth.uid())
    and public.chat_unlocked(patient_id, doctor)
    and ((sender = 'patient' and patient_id = (select auth.uid()))
      or (sender = 'doctor' and public.is_staff() and doctor = public.staff_doctor()))
  );
revoke all on public.doctor_chat from anon, authenticated;
grant select, insert on public.doctor_chat to authenticated;

-- messages are a permanent record: nobody can edit or delete them
create or replace function public.chat_keep() returns trigger language plpgsql set search_path = '' as $$
begin
  raise exception 'Chat messages are a permanent record and cannot be changed or deleted';
end $$;
create trigger doctor_chat_keep before update or delete on public.doctor_chat for each row execute function public.chat_keep();

-- private bucket for voice messages
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('chat-audio', 'chat-audio', false, 6291456, array['audio/webm','audio/ogg','audio/mp4','audio/mpeg','audio/wav'])
on conflict (id) do nothing;

create policy "chat audio send" on storage.objects for insert to authenticated
  with check (
    bucket_id = 'chat-audio'
    and (storage.foldername(name))[2] in ('anil','sid')
    and public.chat_unlocked(((storage.foldername(name))[1])::uuid, (storage.foldername(name))[2])
    and (((storage.foldername(name))[1] = (select auth.uid())::text)
      or (public.is_staff() and (storage.foldername(name))[2] = public.staff_doctor()))
  );
create policy "chat audio read" on storage.objects for select to authenticated
  using (
    bucket_id = 'chat-audio'
    and (((storage.foldername(name))[1] = (select auth.uid())::text)
      or (public.is_staff() and (storage.foldername(name))[2] = public.staff_doctor()))
  );