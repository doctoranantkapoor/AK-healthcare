-- After-care sheets (2026-12-08): the doctor ticks up to 4 sheets in the visit-notes writer; the patient sees them under
-- the notes. Only these keys are allowed (the texts live in ak_care.py). Additive: old rows get an empty list.
alter table public.visit_notes
  add column care text[] not null default '{}'::text[]
  constraint visit_notes_care_check check (
    care <@ array['extraction', 'rct', 'filling', 'scaling', 'denture', 'wound']::text[]
    and cardinality(care) <= 4);

-- Changing the sheets is an edit of the notes (updated_at moves), like the other fields.
create or replace function public.visit_notes_stamp()
 returns trigger language plpgsql set search_path to ''
as $function$
begin
  if tg_op = 'INSERT' then
    new.doctor := public.staff_doctor();
    if new.doctor is null then raise exception 'Only the clinic doctors can write visit notes'; end if;
    select b.user_id into new.user_id from public.bookings b where b.id = new.booking_id;
    if new.user_id is null then raise exception 'Booking not found'; end if;
    new.created_at := now();
    new.updated_at := now();
    new.follow_up_sent := false;
  else
    new.booking_id := old.booking_id; new.user_id := old.user_id; new.doctor := old.doctor; new.created_at := old.created_at;
    if new.follow_up is distinct from old.follow_up then new.follow_up_sent := false; end if;
    -- marking a follow-up reminder as sent is not an edit of the notes
    if (new.complaint, new.diagnosis, new.medicines, new.tests, new.advice, new.follow_up, new.care)
       is distinct from (old.complaint, old.diagnosis, old.medicines, old.tests, old.advice, old.follow_up, old.care) then
      new.updated_at := now();
    else
      new.updated_at := old.updated_at;
    end if;
  end if;
  return new;
end $function$;

grant insert (care) on public.visit_notes to authenticated;
grant update (care) on public.visit_notes to authenticated;
