-- Owner's request: calls ring for about 1 minute 30 seconds (was 60 s) before they count as missed.
-- Same for a clinic doctor being rung to join a call.
create or replace function public.call_tidy() returns void language sql security definer set search_path = '' as $$
  update public.calls set status = 'missed', ended_at = now(), ended_by = 'timeout'
   where status = 'ringing' and created_at < now() - interval '90 seconds';
  update public.calls c set status = 'ended', final = true, ended_at = now(), ended_by = 'timeout'
   where c.status = 'active' and public.consult_start(c.booking_id) <= now() - interval '10 minutes';
  update public.calls set status = 'ended', ended_at = now(), ended_by = 'timeout'
   where status = 'active' and (coalesce(doctor_seen, answered_at) < now() - interval '45 seconds'
                                or coalesce(patient_seen, answered_at) < now() - interval '45 seconds');
  update public.call_guests g set status = 'left'
   where g.status in ('invited', 'joined') and (
     (g.status = 'joined' and g.seen < now() - interval '45 seconds')
     or (g.status = 'invited' and g.token is null and g.invited_at < now() - interval '90 seconds')
     or not exists (select 1 from public.calls c where c.id = g.call_id and c.status = 'active'));
  delete from public.call_links l using public.call_guests g
   where (g.id = l.from_guest or g.id = l.to_guest) and g.status <> 'joined';
$$;
revoke all on function public.call_tidy() from public, anon, authenticated;

create or replace function public.call_invites() returns json
language sql security definer set search_path = '' as $$
  select coalesce(json_agg(json_build_object('id', c.id, 'patient', c.patient_name, 'doctor', c.doctor)), '[]'::json)
    from public.call_guests g join public.calls c on c.id = g.call_id
   where g.user_id = auth.uid() and g.status = 'invited' and g.invited_at > now() - interval '90 seconds' and c.status = 'active'
$$;
revoke all on function public.call_invites() from public, anon;
grant execute on function public.call_invites() to authenticated;
