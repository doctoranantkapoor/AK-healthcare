create or replace function public.chat_open(p uuid, d text) returns boolean language sql stable security definer set search_path = '' as $$
  select exists (
    select 1 from public.bookings b
    where b.user_id = p and b.kind = 'appointment' and b.paid_at is not null and b.status <> 'cancelled'
      and ((d = 'anil' and b.doctor ilike '%anil%') or (d = 'sid' and b.doctor ilike '%siddharth%'))
      and (b.starts_at at time zone 'Asia/Kolkata')::date >= (now() at time zone 'Asia/Kolkata')::date
  )
$$;
revoke all on function public.chat_open(uuid, text) from public, anon;
grant execute on function public.chat_open(uuid, text) to authenticated;

alter policy chat_send on public.doctor_chat
  with check (
    sender_id = (select auth.uid())
    and (
      (sender = 'patient' and patient_id = (select auth.uid()) and public.chat_open(patient_id, doctor))
      or
      (sender = 'doctor' and public.is_staff() and doctor = public.staff_doctor() and public.chat_unlocked(patient_id, doctor))
    )
  );

alter policy "chat audio send" on storage.objects
  with check (
    bucket_id = 'chat-audio'
    and (storage.foldername(name))[2] in ('anil','sid')
    and (
      (((storage.foldername(name))[1] = (select auth.uid())::text)
         and public.chat_open(((storage.foldername(name))[1])::uuid, (storage.foldername(name))[2]))
      or
      (public.is_staff() and (storage.foldername(name))[2] = public.staff_doctor()
         and public.chat_unlocked(((storage.foldername(name))[1])::uuid, (storage.foldername(name))[2]))
    )
  );