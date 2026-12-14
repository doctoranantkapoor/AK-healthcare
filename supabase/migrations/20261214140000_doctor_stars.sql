-- Doctor stars for patients (owner 2026-12-14: "Yes, there should be stars. 5 out of 5", and "as soon as the first
-- patient rates, you show").
--
-- doctor_stars(): each clinic doctor's average stars and how many ratings, from the first rating on. Only these two
-- numbers leave the database: never who rated, the booking, the date or the comment (those stay private to the patient
-- and the owners, as before). The ratings themselves can't be made up: visit_ratings only takes one rating per
-- consultation, from the patient who booked it, after it was paid for and its time had come.
create or replace function public.doctor_stars()
 returns table (doctor text, ratings integer, average numeric)
 language sql stable security definer set search_path to ''
as $function$
  select b.doctor, count(*)::integer, round(avg(r.stars)::numeric, 1)
  from public.visit_ratings r
  join public.bookings b on b.id = r.booking_id
  where b.doctor in ('Dr. Anil Kapoor', 'Dr. Siddharth Kapoor')
  group by b.doctor
$function$;
revoke all on function public.doctor_stars() from public;
grant execute on function public.doctor_stars() to anon, authenticated;
