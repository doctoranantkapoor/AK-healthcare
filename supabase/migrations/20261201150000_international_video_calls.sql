-- International video calls (owner's rule, 1 Dec 2026): a video call booked from outside India costs ₹2,500
-- instead of ₹1,200. The app decides which fee applies (the patient's location or a foreign phone number).
-- Each price is also tied to its service now, so a booking can never be made at another service's price.
alter table public.bookings drop constraint bookings_amount_check;
alter table public.bookings add constraint bookings_amount_check check (
  (kind = 'video' and doctor = 'Dr. Anil Kapoor' and amount in (1200, 2500))
  or (kind = 'appointment' and doctor = 'Dr. Anil Kapoor' and amount = 1000)
  or (kind = 'appointment' and doctor = 'Dr. Siddharth Kapoor' and amount = 900)
);

-- a foreign mobile number is kept with its country code, for example +14155552671
alter table public.bookings drop constraint bookings_contact_phone_check;
alter table public.bookings add constraint bookings_contact_phone_check check (
  contact_phone is null or contact_phone ~ '^[0-9]{10}$' or contact_phone ~ '^\+[1-9][0-9]{7,14}$'
);
