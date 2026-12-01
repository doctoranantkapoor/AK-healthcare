# AK Healthcare: project memory

Patient health app for Kapoor Dental Clinic / Dr. Anant Kapoor. Live at **https://akhealthcare.site**.
Built originally in claude.ai chat; imported into this repo on 2026-12-01.

## How it is deployed (unusual: read this first)
- **Vercel** project `ak-healthcare` (team `team_mc8bgLjTeee8Tp2nrqrUdhEF`, project `prj_l4Gs1vuGf7D6dlU6VG6lSuovAxA4`), Python/Flask, region `syd1`.
  Deployed files are in `vercel/` (`app.py`, `requirements.txt`, `vercel.json`); deploys were made via the Vercel API, not Git.
- `vercel/app.py` is only a **loader**: at cold start it fetches the real source from the Supabase table
  `public.app_code` (16 rows, `part` + `body`, joined in `part` order), checks its SHA-1 against `CODE_SHA1`, and `exec`s it.
- **The real app is `ak_app.py`** (~3,300 lines, single file: routes, HTML, CSS, JS inline).
- To ship a change to `ak_app.py`: split it into parts, replace the rows in `app_code`, update `CODE_SHA1` in
  `vercel/app.py`, and redeploy to Vercel. If the hash doesn't match, the site fails with "App code does not match its fingerprint".
  `app_code_stage` / `app_code_bak` tables exist for staging/backup of the same parts.
- `python3 scripts/pull_app_code.py` re-downloads the live code (needs network access to the Supabase host;
  the "AK-healthcare" cloud environment allows it).

## Backend: Supabase
- Project `AK-healthcare`, ref `xpzrzumjjgelhknsayxg`, region ap-southeast-2. Auth via Supabase Auth (tokens in Flask session cookie).
- The anon key in the code is public; data is protected by RLS on every table.
- Tables: vitals, medicines, medicine_logs, appointments, care_team, bookings, profiles, reports (+ storage bucket `reports`),
  feedback, app_reports, staff, health_plans, pulse_logs, doctor_chat (text/voice with doctors `anil`/`sid`), app_code*, app_secret.
- Migrations (in order): core_schema, care_team, feedback, app_reports, bookings_payment_first_and_staff, relax_utr_length,
  profiles_private_details, razorpay_auto_payment_confirm, bookings_contact_phone, staff_two_owners, patient_reports_and_storage,
  reports_doctor_column, app_code_store, health_plans, pulse_logs, doctor_chat, doctor_chat_window, doctor_chat_video_too.

## App features (routes in ak_app.py)
Dashboard, vitals (incl. Bluetooth live readings), sugar log, medicines + dose tracking, visits/appointments, care team,
telehealth + paid bookings (`/booking/*`, fees ₹900 dentist / ₹1000 appointment / ₹1200 video), account/profile,
staff manage page (owners: OWNER_EMAILS), reports upload + doctor notes, AI helper `/api/ask` (Gemini), insights,
health journey/plans, pulse check-in, body map, PWA (manifest, sw.js, icons), i18n (`/lang`, `/i18n`), export, password reset.
Timezone Asia/Kolkata.

## Payments & env vars (set on Vercel, never commit values)
- UPI QR fallback (manual UTR confirmation by clinic).
- Razorpay: `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`, `APP_PAY_SECRET` (online auto-confirm when all set).
- Cashfree: `CASHFREE_APP_ID`, `CASHFREE_SECRET_KEY`; routes `/booking/<id>/cf-start`, `cf-return`, `/cf-hook`.
- `GEMINI_API_KEY` for the AI helper.
