-- Full prescription format (owner 2026-12-28: "प्रिस्क्रिप्शन को एकदम प्रिस्क्रिप्शन फॉर्मेशन में बना दो ... फुल प्रिस्क्रिप्शन
-- फॉर्मेशन"): the patient's age, sex and weight and the doctor's vitals (BP, pulse, temperature, oxygen, sugar, height)
-- and known allergies go on the prescription, as on the clinic's paper pads ("मरीज का नाम ... आयु ... लिंग").
-- Additive: old prescriptions get an empty object. Only these keys, each a short text the doctor typed.

create or replace function public.rx_details_ok(d jsonb)
 returns boolean language sql immutable set search_path to ''
as $function$
  select jsonb_typeof(d) = 'object'
     and not exists (
       select 1 from jsonb_each(d) e
        where e.key not in ('age', 'sex', 'weight', 'height', 'bp', 'pulse', 'temp', 'spo2', 'sugar', 'allergy')
           or jsonb_typeof(e.value) <> 'string'
           or char_length(e.value #>> '{}') > case when e.key = 'allergy' then 160 else 30 end)
$function$;

alter table public.visit_notes
  add column details jsonb not null default '{}'::jsonb
  constraint visit_notes_details_check check (public.rx_details_ok(details));

grant insert (details) on public.visit_notes to authenticated;
grant update (details) on public.visit_notes to authenticated;

-- Changing the details is an edit of the prescription (updated_at and who typed it move), like the other fields.
create or replace function public.visit_notes_stamp()
 returns trigger language plpgsql set search_path to ''
as $function$
declare
  me text := public.staff_doctor();
  bdoc text;
begin
  if tg_op = 'INSERT' then
    select b.user_id, case when b.doctor ilike '%siddharth%' then 'sid' when b.doctor ilike '%anil%' then 'anil' end
      into new.user_id, bdoc
      from public.bookings b where b.id = new.booking_id;
    -- a doctor writes as themselves; an owner who is not a doctor writes in the booked doctor's name
    new.doctor := coalesce(me, case when public.is_owner() then bdoc end);
    if new.doctor is null then raise exception 'Only the clinic doctors can write visit notes'; end if;
    if new.user_id is null then raise exception 'Booking not found'; end if;
    new.created_at := now();
    new.updated_at := now();
    new.follow_up_sent := false;
    new.written_by := auth.uid();
    new.writer := public.owner_name(auth.jwt() ->> 'email');
  else
    new.booking_id := old.booking_id; new.user_id := old.user_id; new.doctor := old.doctor; new.created_at := old.created_at;
    if new.follow_up is distinct from old.follow_up then new.follow_up_sent := false; end if;
    -- marking a follow-up reminder as sent is not an edit of the notes
    if (new.complaint, new.diagnosis, new.medicines, new.tests, new.advice, new.follow_up, new.care, new.details)
       is distinct from (old.complaint, old.diagnosis, old.medicines, old.tests, old.advice, old.follow_up, old.care, old.details) then
      new.updated_at := now();
      new.written_by := auth.uid();
      new.writer := public.owner_name(auth.jwt() ->> 'email');
    else
      new.updated_at := old.updated_at;
      new.written_by := old.written_by;
      new.writer := old.writer;
    end if;
  end if;
  return new;
end $function$;


-- Medicines from a prescription go into the patient's reminders by themselves (owner 2026-12-28, Hindi: "डॉक्टर ... ने
-- पेशेंट को प्रिस्क्रिप्शन भेजा, तो ... पेशेंट को अलर्ट देना है ... अगर वो ऐप खोला भी ना हो ... जो मेडिसिन ... लिखी है ...
-- मेडिसिन अलर्ट में वो लिख देनी चाहिए पहले से"): when the doctor sends or changes a prescription, each medicine is put
-- on the patient's My medicines list with the doctor's times (morning 8:00, afternoon 2:00, evening 8:00 PM, night
-- 10:00 PM), dose, food and days, so the dose reminders start without the patient opening the app. A course with days
-- ends on its last day. A medicine the patient already keeps on their own list is left as it is; one that came from
-- an earlier prescription is taken over by the new one. A medicine the doctor takes off the prescription stops.
-- Then (owner, same day: "All the things that can be added from the prescription to the app automatically"): the
-- readings the doctor wrote (BP, pulse, temperature, oxygen, sugar, weight) go into the patient's My readings, marked
-- "Prescription RX-000123 · Dr. ...", and known allergies are added to the patient's health details. Readings and
-- allergies only when the booking is for the account holder (not a child or other family member); the follow-up
-- date already has its own reminder (due_followups).
alter table public.medicines add column if not exists rx_booking bigint,
  add column if not exists until date constraint medicines_until_check check (until is null or until between date '2020-01-01' and date '2100-12-31');
create index if not exists medicines_rx_booking_idx on public.medicines (user_id, rx_booking) where rx_booking is not null;

create or replace function public.rx_num(p text, lo numeric, hi numeric)
 returns numeric language sql immutable set search_path to ''
as $function$
  select case when x between lo and hi then x end
    from (select (substring(coalesce(p, '') from '([0-9]{1,3}(?:[.][0-9]{1,2})?)'))::numeric as x) s
$function$;
revoke all on function public.rx_num(text, numeric, numeric) from public, anon, authenticated;

create or replace function public.visit_notes_to_app()
 returns trigger language plpgsql security definer set search_path to ''
as $function$
declare
  m jsonb; w jsonb; nm text; t text[]; d int; start date; ends date; who text; doc text; extra text; names text[] := '{}';
  have bigint; mine boolean; tag text; dt jsonb; v numeric; v2 numeric; alg text; old_alg text;
begin
  if new.user_id is null or new.booking_id is null then return new; end if;
  start := (coalesce(new.created_at, now()) at time zone 'Asia/Kolkata')::date;
  doc := case new.doctor when 'anil' then 'Dr. Anil Kapoor' when 'sid' then 'Dr. Siddharth Kapoor' else 'your doctor' end;
  select case when b.patient_name ~ '[(]' then btrim(b.patient_name) end into who from public.bookings b where b.id = new.booking_id;

  -- 1. readings and allergies (the account holder's own booking only)
  if who is null and (tg_op = 'INSERT' or new.details is distinct from old.details) then
    dt := coalesce(new.details, '{}'::jsonb);
    tag := 'Prescription RX-' || lpad(new.booking_id::text, 6, '0');
    delete from public.vitals where user_id = new.user_id and source like tag || ' · %';
    tag := tag || ' · ' || doc;
    v := (regexp_match(coalesce(dt ->> 'bp', ''), '([0-9]{2,3})\s*/\s*([0-9]{2,3})'))[1]::numeric;
    v2 := (regexp_match(coalesce(dt ->> 'bp', ''), '([0-9]{2,3})\s*/\s*([0-9]{2,3})'))[2]::numeric;
    if v between 50 and 300 and v2 between 20 and 200 then
      insert into public.vitals (user_id, kind, value, value2, unit, source) values (new.user_id, 'blood_pressure', v, v2, 'mmHg', tag);
    end if;
    v := public.rx_num(dt ->> 'pulse', 20, 250);
    if v is not null then insert into public.vitals (user_id, kind, value, unit, source) values (new.user_id, 'heart_rate', v, 'bpm', tag); end if;
    v := public.rx_num(dt ->> 'temp', 30, 115);
    if v > 45 then v := round((v - 32) * 5 / 9, 1); end if;  -- the doctor wrote °F
    if v between 30 and 45 then insert into public.vitals (user_id, kind, value, unit, source) values (new.user_id, 'temperature', v, '°C', tag); end if;
    v := public.rx_num(dt ->> 'spo2', 50, 100);
    if v is not null then insert into public.vitals (user_id, kind, value, unit, source) values (new.user_id, 'spo2', v, '%', tag); end if;
    v := public.rx_num(dt ->> 'sugar', 20, 800);
    if v is not null then insert into public.vitals (user_id, kind, value, unit, source) values (new.user_id, 'glucose', v, 'mg/dL', tag); end if;
    v := public.rx_num(dt ->> 'weight', 1, 300);
    if v is not null then insert into public.vitals (user_id, kind, value, unit, source) values (new.user_id, 'weight', v, 'kg', tag); end if;
    alg := btrim(coalesce(dt ->> 'allergy', ''));
    if alg <> '' and lower(alg) !~ '^(none|nil|no|no known|none known|nkda|nka|not known|-|—|कोई नहीं|नहीं)[ .]*$' then
      select p.allergies into old_alg from public.profiles p where p.user_id = new.user_id;
      if not found then
        insert into public.profiles (user_id, allergies) values (new.user_id, left(alg, 500)) on conflict (user_id) do nothing;
      elsif coalesce(btrim(old_alg), '') = '' then
        update public.profiles set allergies = left(alg, 500), updated_at = now() where user_id = new.user_id;
      elsif position(lower(alg) in lower(old_alg)) = 0 then
        update public.profiles set allergies = left(old_alg || '; ' || alg, 500), updated_at = now() where user_id = new.user_id;
      end if;
    end if;
  end if;

  -- 2. medicines into My medicines and its reminders
  if tg_op = 'INSERT' or new.medicines is distinct from old.medicines then
  for m in select x from jsonb_array_elements(case when jsonb_typeof(new.medicines) = 'array' then new.medicines else '[]'::jsonb end) e(x) loop
    if jsonb_typeof(m) <> 'object' then continue; end if;
    nm := left(btrim(coalesce(m ->> 'name', '')), 80);
    if nm = '' then continue; end if;
    names := names || lower(nm);
    w := case when jsonb_typeof(m -> 'when') = 'array' then m -> 'when' else '[]'::jsonb end;
    t := array(select v.at from (values ('morning', '08:00', 1), ('afternoon', '14:00', 2), ('evening', '20:00', 3), ('night', '22:00', 4)) v(k, at, o)
                where w ? v.k order by v.o);
    d := case when coalesce(m ->> 'days', '') ~ '^[0-9]{1,3}$' then (m ->> 'days')::int end;
    ends := case when d > 0 then start + d - 1 end;
    extra := concat_ws(', ',
      case when who is not null then 'For ' || who end,
      'Prescribed by ' || doc || ' on ' || to_char(start, 'FMDD Mon YYYY'),
      case m ->> 'food' when 'after' then 'after food' when 'before' then 'before food' when 'empty' then 'empty stomach' end,
      case when d > 0 then 'for ' || d || case when d = 1 then ' day' else ' days' end end,
      case when w ? 'sos' then 'only when needed' end,
      nullif(left(btrim(coalesce(m ->> 'note', '')), 120), ''));
    -- this prescription's own row, else an active one from an earlier prescription, else the patient's own one
    select x.id, x.rx_booking is null into have, mine from public.medicines x
     where x.user_id = new.user_id and lower(btrim(x.name)) = lower(nm)
       and (x.rx_booking = new.booking_id or x.active)
     order by (x.rx_booking = new.booking_id) desc nulls last, x.id desc limit 1;
    if have is null then
      insert into public.medicines (user_id, name, dose, times, notes, active, rx_booking, until)
      values (new.user_id, nm, nullif(left(btrim(coalesce(m ->> 'dose', '')), 60), ''), coalesce(t, '{}'), left(extra, 300), true, new.booking_id, ends);
    elsif not mine then
      update public.medicines set dose = nullif(left(btrim(coalesce(m ->> 'dose', '')), 60), ''), times = coalesce(t, '{}'),
             notes = left(extra, 300), rx_booking = new.booking_id, until = ends,
             active = case when ends is null or ends >= (now() at time zone public.user_tz(new.user_id))::date then true else active end
       where id = have;
    end if;  -- the patient's own medicine of the same name: left as it is
    have := null; mine := null;
  end loop;
  update public.medicines set active = false
   where user_id = new.user_id and rx_booking = new.booking_id and active and not (lower(btrim(name)) = any (names));
  end if;

  -- 3. the prescription in My reports (owner 2026-12-28)
  if tg_op = 'INSERT' or (new.complaint, new.diagnosis, new.medicines, new.tests, new.advice, new.follow_up)
                         is distinct from (old.complaint, old.diagnosis, old.medicines, old.tests, old.advice, old.follow_up) then
    perform public.rx_report_sync(new.booking_id);
  end if;
  return new;
end $function$;
revoke all on function public.visit_notes_to_app() from public, anon, authenticated;

drop trigger if exists visit_notes_to_app on public.visit_notes;
create trigger visit_notes_to_app after insert or update of medicines, details, complaint, diagnosis, tests, advice, follow_up on public.visit_notes
  for each row execute function public.visit_notes_to_app();

-- ---------------------------------------------------------------------------------------------------------------------
-- The clinic's prescription is also saved in the patient's My reports (owner 2026-12-28: "प्रिस्क्रिप्शन को ऑटोमेटिकली
-- सेव भी हो जाना चाहिए उस पेशेंट के अकाउंट में, और जो प्रिस्क्रिप्शन में डेट लगी होगी वही होनी चाहिए, और ... ये प्रिस्क्रिप्शन है
-- और ये किस बारे में है", "ये माई रिपोर्ट्स में प्रिस्क्रिप्शन ऐड हो जाए"): one row per prescription, type Prescription,
-- dated as printed on it (the visit's day, India time), titled "Prescription: <diagnosis, else the complaint>", the
-- doctor, and the medicines, tests, advice and follow-up in its notes. It follows every change of the prescription.
-- Not shared: the clinic already has the prescription itself, so its doctors' lists of shared reports don't show it twice.
-- Only this function writes reports.rx_booking (the patient can't link a report to someone's prescription).
alter table public.reports add column if not exists rx_booking bigint references public.bookings (id) on delete set null;
create unique index if not exists reports_rx_booking_idx on public.reports (rx_booking) where rx_booking is not null;

create or replace function public.rx_report_sync(p_booking bigint)
 returns void language plpgsql security definer set search_path to ''
as $function$
declare
  n public.visit_notes; doc text; pname text; rdate date; about text; rtitle text; rnotes text; meds text;
begin
  select * into n from public.visit_notes where booking_id = p_booking;
  if not found or n.user_id is null then return; end if;
  doc := case n.doctor when 'anil' then 'Dr. Anil Kapoor' when 'sid' then 'Dr. Siddharth Kapoor' else 'Kapoor Clinic' end;
  select (b.starts_at at time zone 'Asia/Kolkata')::date, nullif(btrim(b.patient_name), '') into rdate, pname
    from public.bookings b where b.id = p_booking;
  about := left(regexp_replace(btrim(coalesce(nullif(btrim(n.diagnosis), ''), nullif(btrim(n.complaint), ''), 'Visit with ' || doc)), '\s+', ' ', 'g'), 100);
  rtitle := left('Prescription: ' || about, 120);
  select string_agg(btrim(x ->> 'name'), ', ') into meds
    from jsonb_array_elements(case when jsonb_typeof(n.medicines) = 'array' then n.medicines else '[]'::jsonb end) e(x)
   where jsonb_typeof(x) = 'object' and btrim(coalesce(x ->> 'name', '')) <> '';
  rnotes := left(concat_ws(E'\n',
    'Prescription RX-' || lpad(p_booking::text, 6, '0') || ' from ' || doc || ', Kapoor Clinic, sent through AK Healthcare.',
    case when nullif(btrim(n.complaint), '') is not null then 'Problem: ' || btrim(n.complaint) end,
    case when nullif(btrim(n.diagnosis), '') is not null then 'Diagnosis: ' || btrim(n.diagnosis) end,
    case when meds is not null then 'Medicines: ' || meds end,
    case when nullif(btrim(n.tests), '') is not null then 'Tests: ' || btrim(n.tests) end,
    case when nullif(btrim(n.advice), '') is not null then 'Advice: ' || btrim(n.advice) end,
    case when n.follow_up is not null then 'Follow-up: ' || to_char(n.follow_up, 'FMDD Mon YYYY') end), 3000);
  perform set_config('ak.rxsync', 'on', true);
  update public.reports set title = rtitle, kind = 'prescription', kind_other = null, report_date = rdate, notes = rnotes,
         doctor = doc, patient_name = pname
   where rx_booking = p_booking and user_id = n.user_id;
  if not found then
    insert into public.reports (user_id, patient_name, kind, title, report_date, notes, doctor, shared, rx_booking)
    values (n.user_id, pname, 'prescription', rtitle, rdate, rnotes, doc, false, p_booking)
    on conflict do nothing;
  end if;
  perform set_config('ak.rxsync', 'off', true);
end $function$;
revoke all on function public.rx_report_sync(bigint) from public, anon, authenticated;

-- prescriptions the clinic sent before today appear in My reports too (before the guards below exist)
select public.rx_report_sync(n.booking_id) from public.visit_notes n
 where not exists (select 1 from public.reports r where r.rx_booking = n.booking_id);

-- a patient (or anyone) can't set or change rx_booking; only rx_report_sync, inside the prescription's trigger


create or replace function public.due_doses(p_secret text)
 returns json language plpgsql security definer set search_path to ''
as $function$
declare out json;
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  -- a course from a prescription ends on its last day (medicines.until): no more reminders after it
  update public.medicines set active = false
   where active and until is not null and until < (now() at time zone public.user_tz(user_id))::date;
  with slots as (
    select m.id, m.user_id, m.name, m.dose, s.slot, z.t, z.t::date as d, z.t::date + s.slot::time as at
      from public.medicines m cross join lateral unnest(m.times) as s(slot)
      cross join lateral (select now() at time zone public.user_tz(m.user_id) as t) z
     where m.active and s.slot ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'
       and exists (select 1 from public.push_subs p where p.user_id = m.user_id)
  ), due as (
    select x.*, case when x.at > x.t - interval '15 minutes' then 'now' else 'again' end as kind
      from slots x
     where x.at <= x.t
       and (x.at > x.t - interval '15 minutes' or (x.at <= x.t - interval '30 minutes' and x.at > x.t - interval '45 minutes'))
       and not exists (select 1 from public.medicine_logs l where l.medicine_id = x.id and l.slot = x.slot and l.taken_on = x.d)
  ), fresh as (
    insert into public.dose_reminders (medicine_id, slot, day, kind)
    select id, slot, d, kind from due on conflict do nothing
    returning medicine_id, slot, kind
  )
  select coalesce(json_agg(json_build_object('user', u.user_id, 'id', u.id, 'name', u.name, 'dose', u.dose,
                                             'slot', u.slot, 'kind', u.kind,
                                             'who', (select btrim(au.raw_user_meta_data ->> 'full_name') from auth.users au
                                                      where au.id = u.user_id))), '[]'::json)
    into out from due u join fresh f on f.medicine_id = u.id and f.slot = u.slot and f.kind = u.kind;
  delete from public.dose_reminders where day < (now() at time zone 'Asia/Kolkata')::date - 3;
  return out;
end $function$;

revoke all on function public.due_doses(text) from public;
grant execute on function public.due_doses(text) to anon, authenticated;

-- ---------------------------------------------------------------------------------------------------------------------
-- Papers the patient adds (My reports or Ask AI) are read once, named and dated as written, typed onto a pad and never
-- kept twice (owner 2026-12-28; app code in ak_papers.py).
--   file_hash   = the file's SHA-256: the same file is not added again
--   content_key = everything written on it, as read: the same paper photographed again is not kept twice
--   rx_data/pad = the typed reading and its pad (anil = Kapoor Clinic, sid = Kapoor Dental Clinic, ak = AK Healthcare pad
--                 for other doctors); only report_rx_put writes them (server secret + the patient's own report), so a
--                 patient can't put a made-up prescription on a clinic pad by hand
--   read_at     = when the app read it (it is read once)
alter table public.reports add column if not exists file_hash text check (file_hash is null or file_hash ~ '^[0-9a-f]{64}$');
alter table public.reports add column if not exists content_key text check (content_key is null or content_key ~ '^[0-9a-f]{16,64}$');
alter table public.reports add column if not exists rx_data jsonb check (rx_data is null or (jsonb_typeof(rx_data) = 'object' and pg_column_size(rx_data) <= 24000));
alter table public.reports add column if not exists pad text check (pad is null or pad in ('anil', 'sid', 'ak'));
alter table public.reports add column if not exists read_at timestamptz;
create index if not exists reports_user_hash_idx on public.reports (user_id, file_hash) where file_hash is not null;
-- medicines the app added from a paper the patient added (so a second reading never adds them twice)
alter table public.medicines add column if not exists from_report bigint references public.reports (id) on delete set null;
create index if not exists medicines_from_report_idx on public.medicines (from_report) where from_report is not null;

create or replace function public.report_rx_put(p_secret text, p_report bigint, p_data jsonb, p_pad text)
 returns boolean language plpgsql security definer set search_path to ''
as $function$
declare n int;
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  if p_pad not in ('anil', 'sid', 'ak') or jsonb_typeof(p_data) <> 'object' then raise exception 'bad input'; end if;
  perform set_config('ak.rxput', 'on', true);
  update public.reports set rx_data = p_data, pad = p_pad where id = p_report and user_id = (select auth.uid());
  get diagnostics n = row_count;
  perform set_config('ak.rxput', 'off', true);
  return n = 1;
end $function$;
revoke all on function public.report_rx_put(text, bigint, jsonb, text) from public;
grant execute on function public.report_rx_put(text, bigint, jsonb, text) to authenticated;

create or replace function public.reports_rx_insert()
 returns trigger language plpgsql set search_path to ''
as $function$
begin
  if new.rx_booking is not null and not (coalesce(current_setting('ak.rxsync', true), '') = 'on' and pg_trigger_depth() > 1) then
    raise exception 'That change is not allowed';
  end if;
  if new.rx_data is not null or new.pad is not null then raise exception 'That change is not allowed'; end if;
  return new;
end $function$;

create or replace function public.reports_guard() returns trigger language plpgsql set search_path to 'public' as $f$
begin
  new.updated_at := now();
  if coalesce(current_setting('ak.rxsync', true), '') = 'on' and pg_trigger_depth() > 1 then
    return new;  -- rx_report_sync, inside the prescription's trigger
  end if;
  if new.rx_booking is distinct from old.rx_booking then raise exception 'That change is not allowed'; end if;
  if (new.rx_data is distinct from old.rx_data or new.pad is distinct from old.pad)
     and coalesce(current_setting('ak.rxput', true), '') <> 'on' then
    raise exception 'That change is not allowed';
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
drop trigger if exists reports_rx_insert on public.reports;
create trigger reports_rx_insert before insert on public.reports for each row execute function public.reports_rx_insert();
drop trigger if exists reports_guard on public.reports;
create trigger reports_guard before update on public.reports for each row execute function public.reports_guard();
