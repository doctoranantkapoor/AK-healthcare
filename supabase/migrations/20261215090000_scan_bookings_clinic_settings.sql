-- Owner 2026-12-15 ("Add these in the app"): patients book an X-ray or ultrasound at Kapoor Clinic in the app, and the
-- clinic can have a WhatsApp number for patients.
--   * Pay at the clinic: no online payment for scans. Owners may set the prices in the app; empty = "ask at the clinic".
--   * Same days and times as the doctors' bookings: today, tomorrow or the day after, 11 AM to 1 PM and 3 to 5 PM.
--     One person per time for X-ray and one for ultrasound. The clinic confirms, moves or cancels.
--   * The WhatsApp number must be a separate clinic number (the app refuses the doctors' own numbers).

-- ------------------------------------------------------------------ 1. clinic settings (public row)
drop policy "everyone reads public settings" on public.app_settings;
create policy "everyone reads public settings" on public.app_settings
  for select to anon, authenticated using (key in ('membership', 'clinic'));

create or replace function public.app_settings_check() returns trigger language plpgsql set search_path = '' as $$
declare v jsonb := new.value;
begin
  new.updated_at := now();
  if new.key = 'membership' then
    if coalesce(jsonb_typeof(v->'on'), '') <> 'boolean'
       or coalesce(jsonb_typeof(v->'price'), '') <> 'number' or coalesce(jsonb_typeof(v->'discount'), '') <> 'number'
       or coalesce(jsonb_typeof(v->'chat_days'), '') <> 'number'
       or (v->>'price')::numeric not between 99 and 99999
       or (v->>'discount')::numeric not between 0 and 50
       or (v->>'chat_days')::numeric not between 7 and 365 then
      raise exception 'Please check the membership settings: price 99 to 99999, discount 0 to 50, chat days 7 to 365.';
    end if;
    new.value := jsonb_build_object('on', (v->>'on')::boolean, 'price', round((v->>'price')::numeric)::int,
      'discount', round((v->>'discount')::numeric)::int, 'chat_days', round((v->>'chat_days')::numeric)::int);
  elsif new.key = 'clinic' then
    if coalesce(jsonb_typeof(v->'xray'), 'null') not in ('null', 'number')
       or coalesce(jsonb_typeof(v->'ultrasound'), 'null') not in ('null', 'number')
       or coalesce(jsonb_typeof(v->'whatsapp'), 'null') not in ('null', 'string')
       or (jsonb_typeof(v->'xray') = 'number' and (v->>'xray')::numeric not between 50 and 50000)
       or (jsonb_typeof(v->'ultrasound') = 'number' and (v->>'ultrasound')::numeric not between 50 and 50000)
       or (jsonb_typeof(v->'whatsapp') = 'string' and v->>'whatsapp' !~ '^[0-9]{10,15}$') then
      raise exception 'Please check the clinic settings: prices 50 to 50000, WhatsApp number 10 to 15 digits.';
    end if;
    new.value := jsonb_build_object(
      'xray', case when jsonb_typeof(v->'xray') = 'number' then round((v->>'xray')::numeric)::int end,
      'ultrasound', case when jsonb_typeof(v->'ultrasound') = 'number' then round((v->>'ultrasound')::numeric)::int end,
      'whatsapp', case when jsonb_typeof(v->'whatsapp') = 'string' then v->>'whatsapp' end);
  end if;
  return new;
end $$;

insert into public.app_settings (key, value)
  values ('clinic', '{"xray": null, "ultrasound": null, "whatsapp": null}')
  on conflict (key) do nothing;

-- ------------------------------------------------------------------ 2. X-ray and ultrasound bookings
create table public.scan_bookings (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  patient_name text not null check (char_length(btrim(patient_name)) between 1 and 120),
  kind text not null check (kind in ('xray', 'ultrasound')),
  part text check (part is null or char_length(part) <= 120),
  pregnancy boolean not null default false,
  asked_by text not null default 'none' check (asked_by in ('anil', 'sid', 'other', 'none')),
  note text check (note is null or char_length(note) <= 500),
  contact_phone text check (contact_phone is null or contact_phone ~ '^\+?[0-9]{8,15}$'),
  starts_at timestamptz not null,
  status text not null default 'requested' check (status in ('requested', 'confirmed', 'done', 'cancelled')),
  clinic_note text check (clinic_note is null or char_length(clinic_note) <= 300),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint scan_bookings_pregnancy_ultrasound check (not pregnancy or kind = 'ultrasound')
);
create index scan_bookings_user_idx on public.scan_bookings (user_id);
create index scan_bookings_starts_idx on public.scan_bookings (starts_at);
-- one person per time for each kind of scan (a cancelled or finished one frees the time)
create unique index scan_bookings_one_per_time on public.scan_bookings (kind, starts_at)
  where status in ('requested', 'confirmed');

alter table public.scan_bookings enable row level security;
revoke all on public.scan_bookings from anon, authenticated;
grant select on public.scan_bookings to authenticated;
grant insert (patient_name, kind, part, pregnancy, asked_by, note, contact_phone, starts_at) on public.scan_bookings to authenticated;
grant update (status, clinic_note, starts_at) on public.scan_bookings to authenticated;
create policy "own or clinic reads scans" on public.scan_bookings
  for select to authenticated using (user_id = (select auth.uid()) or (select public.is_staff()));
create policy "patient asks for a scan" on public.scan_bookings
  for insert to authenticated with check (user_id = (select auth.uid()));
create policy "patient cancels own scan" on public.scan_bookings
  for update to authenticated using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
create policy "clinic changes scans" on public.scan_bookings
  for update to authenticated using ((select public.is_staff())) with check ((select public.is_staff()));

-- security definer: the "time already taken" check must see other patients' times, which their row rules hide
create or replace function public.scan_bookings_guard() returns trigger language plpgsql security definer set search_path = '' as $$
declare
  ist timestamp := new.starts_at at time zone 'Asia/Kolkata';
  today date := (now() at time zone 'Asia/Kolkata')::date;
  staff boolean := public.is_staff();
begin
  if tg_op = 'INSERT' then
    new.user_id := auth.uid();
    new.status := 'requested';
    new.clinic_note := null;
    new.created_at := now();
    new.updated_at := now();
    if new.kind <> 'ultrasound' then new.pregnancy := false; end if;
    if ist::date > today + 2 then
      raise exception 'You can book only today, tomorrow or the day after.';
    end if;
    if new.starts_at < now() + interval '10 minutes'
       or to_char(ist, 'HH24:MI') not in ('11:00', '11:30', '12:00', '12:30', '13:00', '15:00', '15:30', '16:00', '16:30', '17:00') then
      raise exception 'Please tap one of the times shown: today, tomorrow or the day after, 11 AM to 1 PM or 3 to 5 PM.';
    end if;
    if (select count(*) from public.scan_bookings s
         where s.user_id = new.user_id and s.status = 'requested' and s.starts_at > now()) >= 3 then
      raise exception 'You already have 3 times waiting for the clinic. Please wait until the clinic confirms them.';
    end if;
  else
    new.updated_at := now();
    if not staff then
      -- a patient may only cancel their own time, before it is done
      if new.status <> 'cancelled' or old.status not in ('requested', 'confirmed')
         or new.starts_at <> old.starts_at or new.clinic_note is distinct from old.clinic_note then
        raise exception 'Only the clinic can change this.';
      end if;
      return new;
    end if;
  end if;
  if new.status in ('requested', 'confirmed') then
    perform pg_advisory_xact_lock(hashtext('scan:' || new.kind));
    if exists (select 1 from public.scan_bookings s
                where s.kind = new.kind and s.starts_at = new.starts_at and s.status in ('requested', 'confirmed')
                  and s.id is distinct from new.id) then
      raise exception 'That time is already taken. Please pick another time.';
    end if;
  end if;
  return new;
end $$;
create trigger scan_bookings_guard before insert or update on public.scan_bookings
  for each row execute function public.scan_bookings_guard();
-- a trigger only: nobody may call it through /rest/v1/rpc (applied to Supabase as the small step scan_guard_no_rpc)
revoke all on function public.scan_bookings_guard() from public, anon, authenticated;

-- the taken times only (never who), for the time buttons; anyone may read them, like busy_times()
create or replace function public.scan_busy()
 returns table (kind text, starts_at timestamptz)
 language sql stable security definer set search_path to ''
as $function$
  select s.kind, s.starts_at from public.scan_bookings s
   where s.status in ('requested', 'confirmed')
     and s.starts_at > now() - interval '15 minutes' and s.starts_at < now() + interval '4 days'
   order by s.starts_at
$function$;
revoke all on function public.scan_busy() from public;
grant execute on function public.scan_busy() to anon, authenticated;
