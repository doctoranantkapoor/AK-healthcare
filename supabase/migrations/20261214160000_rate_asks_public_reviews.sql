-- Owner 2026-12-14: "ask the patients to also give comments after they meet the doctor ... comments, ratings".
-- Only real patients' words: nothing is seeded or invented.
--   1. due_rate_asks: one push per finished consultation asking for stars (70 minutes after the booked time of a video
--      call that the doctor answered, when no new call can start; 2 hours after a clinic visit; 9 AM to 9 PM on the patient's clock; only within 2 days; once).
--   2. visit_ratings.public_ok: the patient ticks "other patients may read what I wrote, with my name".
--      visit_ratings.public_name: the name the patient picked to show ("Riya Sharma", or only "R. S.").
--      visit_ratings.shown: an owner then shows it on the doctor's page (or hides it again).
--   3. doctor_reviews(): the shown comments with the stars, that name and the month only (owner: "there should be the
--      patient's name also"; only with the patient's own tick, DPDP Act consent).

-- ------------------------------------------------------------------ 1. ask for stars after the consultation
alter table public.call_reminders drop constraint call_reminders_kind_check;
alter table public.call_reminders add constraint call_reminders_kind_check check (kind in ('soon', 'now', 'day', 'hour', 'rate'));

create or replace function public.due_rate_asks(p_secret text)
 returns json language plpgsql security definer set search_path to ''
as $function$
declare out json;
begin
  if not public.server_ok(p_secret) then raise exception 'not allowed'; end if;
  with due as (
    select b.id, b.user_id, b.kind as bkind, b.doctor, b.starts_at
      from public.bookings b
     where b.status <> 'cancelled'
       and (b.paid_at is not null or b.status = 'confirmed')
       and b.starts_at > now() - interval '48 hours'
       and b.starts_at <= now() - case when b.kind = 'video' then interval '70 minutes' else interval '2 hours' end
       and extract(hour from now() at time zone public.user_tz(b.user_id)) between 9 and 20
       and not exists (select 1 from public.visit_ratings r where r.booking_id = b.id)
       and (b.kind <> 'video'
            or exists (select 1 from public.calls c where c.booking_id = b.id and c.answered_at is not null)
            or exists (select 1 from public.visit_notes n where n.booking_id = b.id))
  ), fresh as (
    insert into public.call_reminders (booking_id, kind)
    select id, 'rate' from due on conflict do nothing returning booking_id
  )
  select coalesce(json_agg(json_build_object('booking', d.id, 'user', d.user_id, 'bkind', d.bkind, 'doctor', d.doctor,
                                             'starts_at', d.starts_at)), '[]'::json)
    into out from due d join fresh f on f.booking_id = d.id;
  return out;
end $function$;
revoke all on function public.due_rate_asks(text) from public;
grant execute on function public.due_rate_asks(text) to anon, authenticated;

-- ------------------------------------------------------------------ 2. comments other patients may read
alter table public.visit_ratings
  add column public_ok boolean not null default false,
  add column public_name text check (public_name is null or char_length(btrim(public_name)) between 1 and 60),
  add column shown boolean not null default false,
  add constraint visit_ratings_shown_needs_ok check (not shown or (public_ok and comment is not null));
grant insert (public_ok, public_name) on public.visit_ratings to authenticated;
grant update (shown) on public.visit_ratings to authenticated;
create policy "owners show or hide a comment" on public.visit_ratings
  for update to authenticated using ((select public.is_owner())) with check ((select public.is_owner()));

-- ------------------------------------------------------------------ 3. what other patients see
create or replace function public.doctor_reviews()
 returns table (doctor text, stars smallint, comment text, name text, month text)
 language sql stable security definer set search_path to ''
as $function$
  select b.doctor, r.stars, r.comment,
         coalesce(nullif(btrim(r.public_name), ''), (select case when w[1] = '' then null
                      when array_length(w, 1) = 1 then upper(left(w[1], 1)) || '.'
                      else upper(left(w[1], 1)) || '. ' || upper(left(w[array_length(w, 1)], 1)) || '.' end
            from (select regexp_split_to_array(btrim(regexp_replace(coalesce(b.patient_name, ''), '\(.*$', '')), '\s+') as w) x)),
         to_char(r.created_at at time zone 'Asia/Kolkata', 'Mon YYYY')
    from public.visit_ratings r
    join public.bookings b on b.id = r.booking_id
   where r.shown and r.public_ok and r.comment is not null
     and b.doctor in ('Dr. Anil Kapoor', 'Dr. Siddharth Kapoor')
   order by r.created_at desc
   limit 60
$function$;
revoke all on function public.doctor_reviews() from public;
grant execute on function public.doctor_reviews() to anon, authenticated;
