alter table public.bookings drop constraint bookings_utr_check;
alter table public.bookings add constraint bookings_utr_check check (utr is null or utr ~ '^[A-Za-z0-9]{6,40}$');