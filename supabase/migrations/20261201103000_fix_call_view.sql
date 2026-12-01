-- Fix: call_view crashed ("record me is not assigned yet") for the patient and the answering doctor, because the
-- added-doctor record was only loaded when p_gid was set. SELECT INTO always assigns it (to nulls when no row).
create or replace function public.call_view(p_call bigint, p_uid uuid, p_gid bigint) returns json
language plpgsql security definer set search_path = '' as $$
declare c record; cs timestamptz; me record; role text; guests json; peers json; lout json; lin json;
begin
  select * into c from public.calls where id = p_call;
  select * into me from public.call_guests where id = p_gid;
  role := case when p_gid is not null then 'guest' when c.patient_id = p_uid then 'patient'
               when c.answered_by = p_uid then 'doctor' else 'owner' end;
  -- the patient only learns that another doctor is connected (an id), never who it is
  select coalesce(json_agg(case when role = 'patient'
           then json_build_object('id', g.id, 'ver', g.ver_p, 'offer', g.offer_p, 'answer', g.answer_p)
           else json_build_object('id', g.id, 'name', coalesce(g.label, g.name), 'ver', g.ver_d, 'offer', g.offer_d, 'answer', g.answer_d) end
           order by g.id), '[]'::json)
    into guests from public.call_guests g
   where g.call_id = p_call and g.status = 'joined' and role in ('patient', 'doctor');
  if role = 'guest' then
    select coalesce(json_agg(json_build_object('id', g.id) order by g.id), '[]'::json) into peers
      from public.call_guests g where g.call_id = p_call and g.status = 'joined' and g.id <> me.id;
    select coalesce(json_agg(json_build_object('to', l.to_guest, 'ver', l.ver, 'answer', l.answer)), '[]'::json) into lout
      from public.call_links l where l.call_id = p_call and l.from_guest = me.id;
    select coalesce(json_agg(json_build_object('id', l.id, 'from', l.from_guest, 'ver', l.ver, 'offer', l.offer)), '[]'::json) into lin
      from public.call_links l join public.call_guests g on g.id = l.from_guest and g.status = 'joined'
     where l.call_id = p_call and l.to_guest = me.id;
  end if;
  cs := public.consult_start(c.booking_id);
  return json_build_object('id', c.id, 'status', c.status, 'final', c.final, 'ver', c.sdp_ver,
    'offer', case when role in ('patient', 'doctor') then c.offer_sdp end,
    'answer', case when role in ('patient', 'doctor') then c.answer_sdp end,
    'role', role, 'mine', role = 'doctor',
    'patient', case when role <> 'patient' then c.patient_name end, 'doctor', c.doctor, 'booking', c.booking_id, 'guests', guests,
    'me', case when p_gid is null or me.id is null then null else json_build_object('id', me.id, 'status', me.status, 'ver_p', me.ver_p,
          'answer_p', me.answer_p, 'ver_d', me.ver_d, 'answer_d', me.answer_d) end,
    'peers', peers, 'links_out', lout, 'links_in', lin,
    'left', case when cs is null then null else greatest(0, ceil(extract(epoch from cs + interval '10 minutes' - now())))::int end);
end $$;
revoke all on function public.call_view(bigint, uuid, bigint) from public, anon, authenticated;

-- (also locked: the old automatic-RLS event trigger helper is not callable from the API)
revoke execute on function public.rls_auto_enable() from public, anon, authenticated;
