-- Ring the owners' phones again every few seconds while a call is ringing (like a ringtone), even when the app is
-- closed: each check-in from the waiting patient asks whether it is time to send the next ring notification.
alter table public.calls add column if not exists rang_at timestamptz;

create or replace function public.call_ring_due(p_call bigint) returns boolean
language plpgsql security definer set search_path = '' as $$
begin
  update public.calls set rang_at = now()
   where id = p_call and patient_id = auth.uid() and status = 'ringing'
     and coalesce(rang_at, created_at) < now() - interval '6 seconds';
  return found;
end $$;
revoke all on function public.call_ring_due(bigint) from public, anon;
grant execute on function public.call_ring_due(bigint) to authenticated;
