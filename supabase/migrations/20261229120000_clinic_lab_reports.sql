-- Lab reports written by the clinic (owner 2026-12-29: "लैब रिपोर्ट्स के लिए जैसे वाइट प्रिस्क्रिप्शन है ना, वैसे ये राइट
-- लैब रिपोर्ट्स भी डाल दो उधर ही उसी बटन के साथ"). On the Bookings list an owner taps "Write lab report", types the
-- results (and may add a photo or PDF of the lab's paper), and the report goes straight into the patient's My reports.
-- Only clinic_lab_put() writes these columns; the patient can't make a report look like it came from the clinic.

alter table public.reports add column if not exists lab_booking bigint references public.bookings (id) on delete set null,
  add column if not exists lab_data jsonb,
  add column if not exists lab_by uuid,
  add column if not exists lab_writer text;
create index if not exists reports_lab_booking_idx on public.reports (lab_booking) where lab_booking is not null;

-- what the clinic typed: results (test, result, unit, normal range), findings, note
create or replace function public.lab_data_ok(d jsonb) returns boolean language sql immutable set search_path to '' as $f$
  select jsonb_typeof(d) = 'object'
     and (d - array['results','findings','note']) = '{}'::jsonb
     and (d -> 'results' is null or (jsonb_typeof(d -> 'results') = 'array' and jsonb_array_length(d -> 'results') <= 30
          and not exists (select 1 from jsonb_array_elements(d -> 'results') e(x)
                          where jsonb_typeof(x) <> 'object' or (x - array['name','result','unit','range']) <> '{}'::jsonb
                             or exists (select 1 from jsonb_each(x) kv(k, v) where jsonb_typeof(v) <> 'string'
                                        or char_length(v #>> '{}') > case k when 'name' then 80 when 'result' then 60 when 'unit' then 30 else 80 end))))
     and (d -> 'findings' is null or (jsonb_typeof(d -> 'findings') = 'string' and char_length(d ->> 'findings') <= 3000))
     and (d -> 'note' is null or (jsonb_typeof(d -> 'note') = 'string' and char_length(d ->> 'note') <= 1000))
$f$;

create or replace function public.clinic_lab_put(p_booking bigint, p_id bigint, p_kind text, p_kind_other text, p_title text,
  p_date date, p_data jsonb, p_file_path text, p_file_type text)
 returns bigint language plpgsql security definer set search_path to ''
as $function$
declare
  b public.bookings; rid bigint; summary text; res text;
begin
  if not public.is_owner() then raise exception 'Only the clinic can send a lab report'; end if;
  select * into b from public.bookings where id = p_booking;
  if not found or b.user_id is null or b.status <> 'confirmed' then raise exception 'That booking was not found'; end if;
  if p_kind is null or p_kind not in ('xray','ultrasound','blood','ecg','other') then raise exception 'Choose the kind of report'; end if;
  if p_kind <> 'other' then p_kind_other := null; end if;
  if p_kind_other is not null and char_length(btrim(p_kind_other)) not between 1 and 60 then raise exception 'Choose the kind of report'; end if;
  p_title := btrim(coalesce(p_title, ''));
  if char_length(p_title) not between 1 and 120 then raise exception 'Give the report a name'; end if;
  if p_date is null or p_date > (now() at time zone 'Asia/Kolkata')::date + 1 or p_date < date '2000-01-01' then
    raise exception 'Pick the date of the test';
  end if;
  p_data := coalesce(p_data, '{}'::jsonb);
  if not public.lab_data_ok(p_data) then raise exception 'That lab report is not right'; end if;
  if p_file_path is not null and (p_file_path !~ '^clinic/[0-9a-f]{24}\.(jpg|png|webp|pdf)$'
       or p_file_type is null or p_file_type not in ('image/jpeg','image/png','image/webp','application/pdf')) then
    raise exception 'That file is not right';
  end if;
  if p_file_path is null then p_file_type := null; end if;
  if coalesce(jsonb_array_length(p_data -> 'results'), 0) = 0 and coalesce(btrim(p_data ->> 'findings'), '') = '' and p_file_path is null then
    raise exception 'Write a result, the findings, or add the report paper';
  end if;
  select string_agg(concat_ws(' ', (x ->> 'name') || ':', nullif(x ->> 'result', ''), nullif(x ->> 'unit', ''),
                    case when coalesce(x ->> 'range', '') <> '' then '(normal: ' || (x ->> 'range') || ')' end), E'\n')
    into res from jsonb_array_elements(coalesce(p_data -> 'results', '[]'::jsonb)) e(x);
  summary := left(concat_ws(E'\n', 'Lab report LAB-' || lpad(coalesce(p_id, 0)::text, 6, '0') || ' from Kapoor Clinic, sent through AK Healthcare.',
    res, case when coalesce(btrim(p_data ->> 'findings'), '') <> '' then 'Findings: ' || btrim(p_data ->> 'findings') end,
    case when coalesce(btrim(p_data ->> 'note'), '') <> '' then 'Note: ' || btrim(p_data ->> 'note') end), 3000);
  perform set_config('ak.labput', 'on', true);
  if p_id is not null then
    update public.reports set kind = p_kind, kind_other = p_kind_other, title = p_title, report_date = p_date, notes = summary,
           lab_data = p_data, file_path = coalesce(p_file_path, file_path), file_type = case when p_file_path is null then file_type else p_file_type end,
           lab_by = auth.uid(), lab_writer = public.owner_name(auth.jwt() ->> 'email'), patient_name = b.patient_name
     where id = p_id and lab_booking = p_booking returning id into rid;
    if rid is null then raise exception 'That lab report was not found'; end if;
  else
    insert into public.reports (user_id, patient_name, kind, kind_other, title, report_date, notes, doctor, shared, file_path, file_type,
                                read_at, lab_booking, lab_data, lab_by, lab_writer)
    values (b.user_id, b.patient_name, p_kind, p_kind_other, p_title, p_date, summary, 'Kapoor Clinic', true, p_file_path, p_file_type,
            now(), p_booking, p_data, auth.uid(), public.owner_name(auth.jwt() ->> 'email'))
    returning id into rid;
    update public.reports set notes = replace(notes, 'LAB-000000', 'LAB-' || lpad(rid::text, 6, '0')) where id = rid;
  end if;
  perform set_config('ak.labput', 'off', true);
  return rid;
end $function$;
revoke all on function public.clinic_lab_put(bigint, bigint, text, text, text, date, jsonb, text, text) from public, anon;
grant execute on function public.clinic_lab_put(bigint, bigint, text, text, text, date, jsonb, text, text) to authenticated;

-- inserts: rx_booking only from rx_report_sync, rx_data/pad only from report_rx_put, lab columns only from clinic_lab_put
create or replace function public.reports_rx_insert()
 returns trigger language plpgsql set search_path to ''
as $function$
begin
  if new.rx_booking is not null and not (coalesce(current_setting('ak.rxsync', true), '') = 'on' and pg_trigger_depth() > 1) then
    raise exception 'That change is not allowed';
  end if;
  if new.rx_data is not null or new.pad is not null then raise exception 'That change is not allowed'; end if;
  if (new.lab_booking is not null or new.lab_data is not null or new.lab_by is not null or new.lab_writer is not null)
     and coalesce(current_setting('ak.labput', true), '') <> 'on' then
    raise exception 'That change is not allowed';
  end if;
  return new;
end $function$;

create or replace function public.reports_guard() returns trigger language plpgsql set search_path to 'public' as $f$
begin
  new.updated_at := now();
  if coalesce(current_setting('ak.rxsync', true), '') = 'on' and pg_trigger_depth() > 1 then
    return new;  -- rx_report_sync, inside the prescription's trigger
  end if;
  if coalesce(current_setting('ak.labput', true), '') = 'on' then
    return new;  -- clinic_lab_put
  end if;
  if new.rx_booking is distinct from old.rx_booking then raise exception 'That change is not allowed'; end if;
  if (new.rx_data is distinct from old.rx_data or new.pad is distinct from old.pad)
     and coalesce(current_setting('ak.rxput', true), '') <> 'on' then
    raise exception 'That change is not allowed';
  end if;
  -- the clinic's lab report: nobody changes what the clinic sent (the patient may still untick sharing)
  if new.lab_booking is distinct from old.lab_booking or new.lab_data is distinct from old.lab_data
     or new.lab_by is distinct from old.lab_by or new.lab_writer is distinct from old.lab_writer then
    raise exception 'That change is not allowed';
  end if;
  if old.lab_booking is not null and (new.title <> old.title or new.kind <> old.kind or new.kind_other is distinct from old.kind_other
       or new.notes is distinct from old.notes or new.report_date is distinct from old.report_date
       or new.file_path is distinct from old.file_path or new.file_type is distinct from old.file_type
       or new.patient_name is distinct from old.patient_name or new.doctor is distinct from old.doctor) then
    raise exception 'This report came from the clinic. It cannot be changed.';
  end if;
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

-- the lab's paper: owners put it in the clinic/ folder; the patient whose report it is (and owners) can open it
drop policy if exists "reports files clinic insert" on storage.objects;
create policy "reports files clinic insert" on storage.objects for insert to authenticated
  with check (bucket_id = 'reports' and (storage.foldername(name))[1] = 'clinic' and (select public.is_owner()));
drop policy if exists "reports files clinic read" on storage.objects;
create policy "reports files clinic read" on storage.objects for select to authenticated
  using (bucket_id = 'reports' and (storage.foldername(name))[1] = 'clinic'
         and ((select public.is_owner()) or exists (select 1 from public.reports r where r.file_path = storage.objects.name and r.user_id = (select auth.uid()))));
drop policy if exists "reports files clinic delete" on storage.objects;
create policy "reports files clinic delete" on storage.objects for delete to authenticated
  using (bucket_id = 'reports' and (storage.foldername(name))[1] = 'clinic' and (select public.is_owner()));
