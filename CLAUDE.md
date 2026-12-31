# AK Healthcare: project memory

Patient health app for Kapoor Dental Clinic / Dr. Anant Kapoor. Live at **https://akhealthcare.site**.
Built originally in claude.ai chat; imported into this repo on 2026-12-01.

**Always reply to the owner in English, even when they write in Hindi** (owner 2026-12-14). Plain, short words, no
technical jargon in progress messages (the owner could not follow "the booking rule passes on the test copied blocks").

## How it is deployed
- **Vercel** project `ak-healthcare` (team `team_mc8bgLjTeee8Tp2nrqrUdhEF`, project `prj_l4Gs1vuGf7D6dlU6VG6lSuovAxA4`), Python/Flask, region `syd1`.
- **Connected to GitHub**: every push to `main` deploys to production (akhealthcare.site); pushes to other branches get preview URLs.
- `app.py` (repo root) is the Vercel entrypoint and just imports `app` from **`ak_app.py`**, the whole app
  (~3,300 lines, single file: routes, HTML, CSS, JS inline). Edit `ak_app.py`, push to `main`, done.
- History: before 2026-12-01 the app was deployed via the Vercel API with a loader that fetched the code from the Supabase
  table `public.app_code` and checked a SHA-1. That loader is kept in `legacy/supabase_loader.py`; `app_code` tables
  are no longer used by the GitHub deploys. `python3 scripts/pull_app_code.py` can still fetch that old copy.
- `.vercelignore` keeps `legacy/`, `scripts/` and docs out of deploys.

## Video calls (in-app, WhatsApp-style) — code in `ak_calls.py`, rules in SQL (`supabase/migrations/202612010*`)
- Patient opens `/booking/<id>` → at the booked time (10 min before to 60 min after) **Start video call** opens the full-screen
  call `/call/<id>`. The doctor comes from the booking. The patient only ever sees the booked doctor's name.
- Starting a call rings **every owner account** (`OWNER_EMAILS`), even with the app closed: web push "📹 Patient calling: <name>"
  (vibrate, Answer/Decline), **repeated every ~7 s while the patient waits, for about 1 min 30 s (90 s) before it counts as missed** (`call_ring_due`, driven by the patient's polls), and an in-app ringing
  overlay (`RING_JS`, shown to owners and to users with the `akstaff` cookie set on /manage). Answer → `/call/answer/<call>`.
- Owner's rules: **every consultation is exactly 10 minutes** from the first answer (auto-ends, enforced in `call_tidy`);
  **only the doctor can end** (patient has no end button; `call_end` ignores the patient once answered); doctor's End is final.
  If the patient drops, they can ring again within the same 10 minutes. A side not polling for 45 s is dropped.
- **Adding doctors** (only the answering doctor): ➕ sheet lists clinic doctors (owners + `staff` emails; their phone rings,
  join at `/call/join/<call>`) and makes **private one-time links** `/j/<token>` sent by WhatsApp/SMS/email/share/copy from the
  doctor's phone. Link guests need no account (token RPCs `call_t*`, anon key) and the link dies when the call ends. Up to 5
  added doctors. Full mesh: added doctors connect to patient + doctor (`call_guests`) and to each other (`call_links`).
- **The patient never receives added doctors' names, emails or numbers** (`call_view` strips them for the patient role).
  Typed phone numbers/emails are used only to open WhatsApp/SMS/mail on the doctor's phone; never stored.
- Full-screen UI: mute, camera, share screen (computers only; phone browsers can't share screens), add doctor, end.
- **Every call is recorded automatically** by the answering doctor's browser (all videos + all voices), 10 s parts to the
  private `call-recordings` bucket via `/api/call/<id>/rec`. Only owners can watch/delete (`/recordings`); kept until deleted.
  Patients are told by one line on the call screen + Privacy/Terms. The owner asked for secret recording; that was declined
  (illegal under DPDP Act / medical confidentiality) — do not hide the notice.
- **Relay (TURN) for networks where direct video fails** (`ice_servers()` in `ak_calls.py`): Cloudflare Realtime TURN when the
  Vercel env vars `CF_TURN_KEY_ID` + `CF_TURN_API_TOKEN` are set (`cloudflare_ice()` asks Cloudflare for 3-hour passwords,
  cached 1 h, port 53 dropped; free up to 1,000 GB/month, then $0.05/GB). Plus optional fixed `TURN_URLS`/`TURN_USERNAME`/
  `TURN_CREDENTIAL`. With none set, calls use STUN only. Owners can check `/api/call/relay-status` (`"relay": true`).
  **Set up 2026-12-02**: TURN key `ak-healthcare` in the owner's Cloudflare account (Realtime → TURN); both env vars are on
  Vercel Production (the token as a sensitive var). Cloudflare is used for nothing else (not DNS, not hosting).
- Vercel's default bot protection shows a "Security Checkpoint" (403) to some cloud/datacenter addresses, including Claude's
  cloud container; phones and browsers pass it, and the Supabase cron calls still get through. Check live pages with
  `web_fetch_vercel_url` or the runtime logs instead of curl.
- Push: `VAPID_PUBLIC_KEY`/`VAPID_PRIVATE_KEY` env; sender is pure `cryptography` (pywebpush can't build on Vercel).
  Server-only RPCs (`push_targets`, `due_reminders`, `push_gone`) check `APP_PAY_SECRET` against `app_secret`.
- Reminders: Supabase pg_cron job `ak-call-reminders` calls `/api/cron/reminders` every minute with header `x-cron-key`
  = `CRON_SECRET` env: 10 minutes before and at the booked time, to the patient and the owners. The same call also sends
  medicine-dose pushes (`A.send_dose_reminders`), follow-up reminders and clinic/visit reminders (`ak_visit.send_followups`,
  `send_visit_reminders`: the day before (23–24 h) for confirmed bookings, and 1 hour before for clinic appointments);
  the JSON reply has `doses`, `followups` and `rate` ("How was your visit?" pushes) counts. `call_reminders.kind` allows `day`/`hour`/`rate` too.
- Supabase is on the FREE plan: ~1 GB storage total, so recordings (~3 MB/min) fill it after ~5 hours of calls.
- Local testing: a fake-backend harness + Playwright multi-browser test was used (fake camera flags); see git history.
- **Test kit in `tests/`** (not deployed: `.vercelignore`): `tests/run_all.sh` starts the fake backend (`harness.py`, an
  in-memory Supabase that mirrors the SQL rules, test accounts `tok-p1/p2/o1/o1b/o2/o3/o4/s1` with example.com emails;
  o1 = Dr. Anil, o2/o3 = Dr. Siddharth's two accounts, o4 = an owner who is not a doctor) and runs `test_plus`, `test_lock`,
  `test_well`, `test_refs`, `test_owners`, `test_chatshare`, `test_member`, `test_pw`, `test_organized`, `test_store`, `test_feedback`, `test_care`, `test_world` (+ `world_pw.js` in Chromium), `test_place`, `test_lang`, `test_shops`, `test_hisimple`, `test_fees`, `test_slots` (+ `slots_pw.js`), `test_stars`, `test_alarm` (+ `alarm_pw.js`), `test_colours`, `test_clinic` (+ `clinic_hi.js`), `test_scans`, `test_come`, `test_paylater`, `test_ready` (+ `ready_pw.js`), `test_photo` (+ `photo_pw.js`), `test_bklist`, `test_bkchange`, `test_find` (+ `find_pw.js`), `test_medcal`, `test_bkcheck` (+ `bkcheck_pw.js`), `test_calltest` (+ `calltest_pw.js`), `test_vcfix` (+ `vcfix_pw.js`), `test_medtoday`, `test_pad` (+ `pad_pw.js`), `test_ownerrx`, `test_sunday` (+ `sunday_pw.js`), `test_symcheck` (+ `symcheck_pw.js`), `test_daily` (+ `daily_pw.js`), `test_chkhist` (+ `chkhist_pw.js`), `test_rxfull` (+ `rxfull_pw.js`), `test_papers`, `test_voice` (+ `voice_pw.js`), `test_famedit` (+ `famedit_pw.js`), `test_paperfix`, `test_conds`, `test_scanprep`, `test_lab`, `test_signin` (+ `signin_pw.js`), `test_account`, `test_notif` (+ `notif_pw.js`), `test_hindi17` (+ `hindi17_pw.js`), `test_rxcopy`, `test_public` and `crawl.js` (every page in Chromium; ~2,200 pages since 20 Dec, about 10 minutes, limit 900 s since 15 Dec; it was
  ~2,730 before Find anything and the back links: its waiting list holds 400 links and counts repeats, and those add many
  repeat links early. A copy without the limit and without repeats showed every page still reached) → "ALL PASSED".
  `DEMO_NAME="Riya Sharma"` renames the test patient (used for store pictures and the video).
  `--no-crawl` skips the crawl. Hindi gap scans: `hiwell.py`, `hilock.py`. New feature → add a `test_<name>.py` and a line
  in `run_all.sh`; new tables need a fake in `harness.py`.
- **Improvement run, 3 times a day** (paused 2026-12-14 at the owner's request, switched back on the same day when the
  owner asked; scheduled task trig_01Kcov533jZFiXrC9AoNgVdM) (owner's request 2026-12-07: "compare it every day and see what to add", later
  "I want thrice a day"): a scheduled task fires into this Claude session at ~2:43 AM, 10:43 AM and 6:43 PM IST (cron
  `CRON_TZ=Asia/Kolkata 43 2,10,18 * * *`); each run looks at apps the previous runs didn't. **The app must update every
  day** (owner, same day): if nothing reached production since midnight IST, the 6:43 PM run must ship at least one real,
  useful improvement (never a meaningless change; never failing work). **New features found are added, not just noted**
  (owner: "new features came, so it should be updated"): each run builds the best 1–2 allowed ones (bigger ones over
  several runs, deployed when complete); money/partner/legal items get a "Shall I add this?" in the report and are built
  once the owner says yes. It compares a few apps, builds at most 1–2 small safe gaps,
  runs `tests/run_all.sh`, deploys only if everything passes, and reports. Money, legal, partner, medicine-advice and
  other owner decisions are only suggested, never built. Since 2026-12-07 (owner: "compare ... our design, our logo,
  everything") it also screenshots our main pages and compares design, logo, grouping and how organized it looks with
  2–3 of the best-designed health apps; small tidy-ups may be built, a new logo/colours/big redesign only suggested.
  Apps compared after the first 41 (rotate to others next): eSanjeevani, Clove Dental, Doctolib, Amazon One Medical
  (8 Dec, 2:43 run, interrupted; finished in the 10:43 run), Narayana Health NH Care, Max MyHealth, Livi/Kry, Doctor
  Anywhere (8 Dec, 10:43 run); 13–14 Dec (detailed booking comparison): Practo, Apollo 24|7, MediBuddy, Eka, Tata 1mg,
  Zocdoc, MyChart, Medisafe, plus 48 apps for colours; 15 Dec 2:43 run: Halodoc (Indonesia: WhatsApp access, Family
  Care), Vezeeta (Egypt/Gulf: e-pharmacy, home visits, family plans), myAster (UAE/India: family profiles, lab/scan
  reports), Medanta (India: scan booking with results in the app, one-tap ambulance), Carbon Health (USA: plain-words
  visit summary, self check-in); 15 Dec 6:43 run: Docplanner/ZnanyLekarz (Poland: booking, reminders, messages),
  Alodokter (Indonesia: 24-hour doctor chat, hospital booking, medicine delivery), MDLIVE (USA: "prepare for your
  virtual visit" steps), Doxy.me (virtual waiting room), Sugar.fit (India: diabetes programme with a sugar sensor);
  16 Dec 2:43 run: Jio Health (Vietnam: home visits, own pharmacy, SMS/push/email reminders), Phable (India: BP/sugar
  programmes, doctor alerted when readings are off), Push Doctor (UK: photos of visible symptoms, waiting room, ID
  check), Ping An Good Doctor (China: AI doctor, 24-hour chat, "private family doctor"), Sesame (USA: upfront cash
  prices, cancel windows shown when booking); 16 Dec 10:43 run (shipped 20 Dec): HotDoc (Australia: queue position after
  arrival, quick requests to the clinic, reviews unsure when a booking is "submitted but not confirmed"), Altibbi
  (Middle East: 24/7 chat and voice, lab-result questions, Arabic first), CureBay (rural India: health workers help with
  video consults, eClinics), Patient Access (UK: repeat prescriptions with order status), HealthTap (USA: the same doctor
  every time, Samsung Health link); 21 Dec 2:43 run: myFortis (India: booking with free times shown, family profiles,
  alerts), Dr. Sulaiman Al Habib's new HMG app (Saudi, 2026 redesign: appointments and reminders synced into the
  phone's calendar, voice commands), Okadoc (UAE: book in 40 s, "request an earlier time", no-show rule), PlushCare
  (USA, bought by Fabric 4 Dec 2026: messaging, labs), Even (India: routes you to the earliest free doctor, easy
  follow-ups); news: Aarogya Setu 2.0 with Gemma AI, 2care.ai chronic care on WhatsApp, Samsung Health "Find Care";
  21 Dec 10:43 run: NHS Near Me (Scotland: test call for camera, microphone, speakers and connection, waiting area
  shows your own video), Marham (Pakistan: "Call Doctor Now", verified profiles, free forum question), Oladoc (Pakistan:
  instant confirmation, reminder 30 min before; reviews complain doctors don't join), Teladoc (24/7 care, provider app
  with patient queue and "Patient waiting" push), Manipal Hospitals (bill pay in the app, telemedicine consent step);
  22 Dec 2:43 run (no build: the owner had said Stop): HSE Health App (Ireland, 2026: upcoming/cancelled/past
  appointments with directions and how-to-prepare info, video and phone appointments, quarterly updates), Kaiser
  Permanente (USA: After Visit Summary under Appointments and Records; 2026 redesign with a "Health Feed" of actions and
  alerts on Home), HealthHub SG (enhanced 25 Nov 2026: free slots of all polyclinics on one screen, book/move/cancel,
  queue number, one bill with PayNow/Apple Pay/Google Pay, BP and cholesterol trends), HealthifyMe (India: AI coach Ria
  with live voice and camera food input); 22 Dec 10:43 run (no build, Stop still holds): NHS App 4.58 (UK, March 2026:
  new home screen with the most-used areas: prescriptions, appointments, test results; only 3 main areas: Home,
  Messages, Profile), Samsung Health (June 2026 redesign: Sleep, Activity, Nutrition, Mindfulness, Vitals on Home),
  Bajaj Finserv Health (India: video/audio/chat consults, paid plans with free teleconsults; separate doctor app with
  digital prescriptions), K Health (only a thin source: AI medicine reminders, chronic care); 22 Dec 6:43 run (built
  in a separate clean copy, so the stopped prescription/108 work stayed out): Apple Health Medications (follow-up
  reminder 30 min after an unlogged dose, Critical Alerts, "As needed" medicines, logged time per dose), Tata 1mg
  (pill and refill reminders), Samsung Health "Find Care" (Feb 2026: order medicines and tests through PharmEasy and
  Tata 1mg inside Samsung Health), MyTherapy and Medisafe (today's progress, taken/skipped per dose, snooze);
  23 Dec 2:43 AM run (no build: the owner had said Stop to the 108 work): BeatO (India: smart glucometer, colour-coded
  readings, notes, trends and predicted HbA1c, alerts to family and doctor), OMRON connect (BP, weight and activity
  trends in colour graphs, alerts for notable changes, share with doctor or family; premium tier), Glucose Buddy
  (sugar, medicine and meals in one entry, day/week/month summaries, PDF/CSV report); 23 Dec 10:43 AM run (no build,
  Stop still holds): 1800MEDICARE (Australia, the my health app renamed 1 Jan 2026: My Health Record pathology and
  limb X-ray reports seen at once, discharge summaries, e-prescriptions, immunisations; push when new results arrive
  planned), Android Health Connect medical records (vaccines, lab results, allergies in FHIR, Android 16), DRiefcase
  (India: health locker, share records until a chosen date, offline viewing, scan-at-home); 23 Dec 6:43 PM run (no
  build, Stop still holds; no reply to the offer of a small update, so the app got no update on 23 Dec): Spruce
  Health (USA clinic messaging: photos, automatic replies that say when the clinic answers, after-hours urgent
  flag), MyChart messages (clinics promise replies in 1–3 working days, "never for emergencies"), Lybrate (India:
  free anonymous question answered within 24 h, paid text/voice/video consults; the iPhone listing looks archived);
  28 Dec 2:43 AM run (built: health check for the family, Call 108 first, body map in Hindi): Ada (assessments for
  family members, assessment history, report to share with a doctor, typed symptoms in own words US-only), Symptomate
  (Infermedica: children and adults, a mode for parents and carers, 5 care levels, MDR certification in 2026), NHS 111
  online ("call 999 now" for life-threatening signs; median triage 79 s), ChatGPT Health (7 Jan 2026: a Health space
  with recent data, suggested questions next to it and past health chats; US records only), Ubie (Japan/US: sex and
  age first, about 20 yes/no questions), teeth photo apps (Scan My Teeth 3 photos, MouthCAM sends photos to a dentist,
  Brushmo plaque map); 28 Dec 10:43 AM run (daily trackers; built: ask before deleting, the check-in's last 7 days):
  Clue (2026: wearable sync for sleep, temperature and heart rate in the paid plan; period tracking stays free; a
  rebuild removed some features and offline records, reviewers complain), WaterMinder (goal from body weight or your own
  goal, reminders, widgets, statistics, a warning when notifications are off), Daylio (2026: "Scales" sliders for sleep,
  stress, energy and pain; mood chart with the scales above it, pinch to zoom; monthly reports), Sleep Cycle (March 2026
  Sleep Score: duration is only part of it; Luma AI coach; Sleep Aid inside ChatGPT). Design compared: Clue (one cycle
  ring on top, calm white space), Daylio (mood faces with a week/month chart), Apple Health Summary (trend sentences
  like "you slept more than last week"); 29 Dec 2:43 AM run (clinic, X-ray and ultrasound; built: medical conditions on
  the emergency card, dental treatments on /clinic and in Find anything, "not for emergencies" in the doctor chat):
  Apex Radiology myRad / I-MED (Australia: book a scan by typing what is needed and uploading a photo of the referral
  slip, staff then confirm; forms before the scan; SMS when the report has gone to your doctor; view and share images),
  Mahajan Imaging (India: book a test online with the prescription uploaded, online reports and receipts, "we never ask
  for OTP"), healow 7.6 (USA: check in and fill forms before arriving, telehealth wait-time counter, "notify me of
  earlier openings"), Aspen Dental's new app (USA: the treatment plan with next steps and progress), Solv (USA: booked
  waits under 8 minutes); news: HUNO (India, 5 Dec 2026: one health score from wearables, labs and food). Design
  compared: Hinge Health (March 2026 redesign: trust first, a layout to find the plan and the care team fast), Mayo
  Clinic app (home = overview of every area with links), Apple Medical ID (allergies, medical conditions, medicines,
  contacts on one card). Our pages held up: one clear card per screen, labelled groups, the same header everywhere.
  29 Dec 10:43 AM run (sign-up, sign-in, password reset; built: the email-link fixes in `ak_signin.py`): Amwell (USA:
  "check your email" step with a spam tip in its sign-up guides), GOV.UK Design System "Confirm an email address" and
  "Create accounts" patterns (resend link, say how long a link works, say where it went), NHS login (UK: a 6-digit code
  by email instead of a link), MyChart (USA: forgot-password codes that expire), Zocdoc (USA: sign-in codes without a
  password, lock after 6 wrong tries), DocOnline (India, Bajaj partner: mobile or email + OTP); news: Sehat Kahani
  (Pakistan, 2026: digital basic health units, e-pharmacy), TruDoc's Super Health App (UAE), HealthPlix's patient app
  (India). Design: our sign-in card matched GOV.UK/NHS (one card, labels above boxes, plain errors in the page).
  29 Dec 6:43 PM run (Me, settings, help, privacy; built: Change my password, Help in 5 groups): NHS App (March 2026:
  Profile → Contact and login details → Login and security: change login email, password, security-code phone, add a
  passkey; the old password is asked), MyChart (Account Settings: change password, notification groups, Personalize),
  Flo (Anonymous Mode under Settings → profile, Delete Account under Settings → My Account), healthdirect (Australia:
  app user account FAQs), Healthera (UK pharmacy app: help centre "manage your account details"); news: Andhra
  Pradesh's Sanjeevani Citizen app (25 Dec 2026: digital health card with family records, OPD token booking), HCG's AI
  platform for 26 hospitals (80+ languages, conversational search), Ragav AI (guided symptom assessments). Design:
  our Me page is grouped like the NHS App's Profile; it is long because the reminders card, text size and the whole
  personal-details form sit on it (NHS App and MyChart open personal details on their own page): suggested, not built.
  30 Dec 2:43 AM run (notifications; built: My notifications with the bell): NHS App ("Your messages" inbox, removed
  messages can be restored; March 2026 "Tap the NHS App" campaign for push alerts; hospital reminders 7 and 3 days
  before, push then SMS/email if not opened by 9 PM), 1800MEDICARE (Notifications tab listing each alert, push for new
  test results), FollowMyHealth (app badges for new information, notification preferences per type), Doctolib
  (prevention reminders also shown on its home screen and Health tab, can be turned off; SMS for booking changes),
  athenaPatient (reviews: emails said a message was waiting but the app gave no alert), Practo (a reviewer asks for at
  most 1–2 notifications a day). Design: NHS App's inbox (unread bold, date under each) and FollowMyHealth's badges
  for new information; ours matches (bold + "New" + time, a gold count on the bell) and each message opens its page.
  30 Dec 10:43 AM run (Hindi on every screen; built: `ak_hindi.py`, see below; built in a clean copy from main so the
  notifications work, which waits for the owner's database approval, stayed out): Truemeds (English, Hindi and Marathi
  in the app, a Hindi health library), MedBeat HealthConnect (asks patients in 6 Indian languages, gives the doctor an
  English summary), Online Chikitsa Mitra (bilingual Hindi/English, rural e-clinics), Wysa's Hindi app for tier 2/3
  cities, eSanjeevani (15 languages, 50 crore consultations), Apple Health's 2026 redesign (11 languages, no Hindi), the
  NHS's community-language framework, and a JMIR 2025 review (Indian-language health apps are rare). Design: the Hindi
  screenshots of Home, Doctor, My health, Ask AI, Me, medicines and a booking look clean; one card per screen holds up.
  30 Dec 6:43 PM run (the clinic's side; built: Copy the last prescription, `ak_rxcopy.py`, see below; again in a clean
  copy from main, so the notifications work stayed out): Cliniko ("copy previous note": the last note of the same type for
  the same patient, since 2014), Jane ("duplicate a previous chart entry", the signature is not copied; shared and
  community chart templates; AI Scribe), Eka Care's doctor app (EkaScribe ambient AI scribe, chosen by the NHA in 2026;
  one-page Rx format), HealthPlix (India's largest EMR, "prescription in 30 seconds", specialty templates), Doctolib Pro
  (agenda and Doctolib Team messaging for staff; AI Consultation Assistant and Phone Assistant in 2025), plus Klin
  ("select drugs from previous consultation") and MediRecords ("edit and re-prescribe"). Design: Jane and Doctolib Pro
  open the practitioner's day on today's schedule; our Bookings list puts two explanation cards (call alerts, video
  calls) above the bookings: suggested (bookings rule), not built.
  31 Dec 2:43 AM run (front page and public pages; built: "How to get there" on the front page, footer links, out-of-date
  lines, `ak_public.py`, see below; again in a clean copy from main): the NHS website's GP surgery pages (overview,
  contact, a weekly opening-hours table, accessibility, parking, "last updated"), Google's guide for medical Business
  Profiles (hours, wheelchair and language attributes; don't tick what doesn't apply), a 2026 audit of 20 pediatric
  practice homepages (trust content was the weakest part; hours and contact one click from the homepage), Nopio's 2026
  clinic-website checklist (phone, address and hours on every page), Mayo Clinic's app page (Express Care Online, lab
  results and radiology images, messages). Design: our front page answers "what, who, how much, how" well (doctors with
  fees, 4 steps, every feature, Call 108); it lacked "where, when, registered" on the first page: built.
  31 Dec 10:43 AM run (doctor pages and the /doctor hub; built: link previews, the prescription line, see "Link previews"
  below; built on top of the 2:43 AM work, which was not live yet): Zocdoc's doctor-bio guide (name and credentials,
  conditions treated, care approach, education, languages near the top, a clear next step to book), Practo (verified
  listing, "Patient Stories" from people who had an appointment, fee, experience, languages, free times), Doctolib
  (spoken languages, biography and history, photos of the practice, card or cash before you go), Apollo's doctor
  listings (experience, qualifications, languages, consultation hours, virtual or clinic), Mayo Clinic's directory
  ("Areas of focus" under each doctor). Design: our doctor page leads with photo, fees, next free time and the time
  picker (like Zocdoc and Practo), then registration, areas, clinic, FAQs; when shared on WhatsApp it showed a bare
  "AK Healthcare" box with no photo (Zocdoc and Practo profiles show the doctor): built.
  **Detail audit of EVERYTHING (owner 2026-12-20, in Hindi: "compare every small thing ... like the booking thing you
  didn't check and I had to tell you", then "not only booking, everything ... the smallest thing, everything")**: every
  run also walks one journey screen by screen in the fake backend and compares every small detail with 3–5 of the best
  apps in the world; results go in "Detail audits" below so nothing is checked twice or missed.
  **Bookings: ask first (owner 2026-12-20: "if there is any change in the booking page, tell me first ... anything in
  bookings or appointments, tell me, then change")**: any change to a booking page, the bookings lists (/visits,
  /telehealth, /manage) or how appointments work is described to the owner first and built only after their yes.
  **Pause 16–20 Dec**: this session was paused from 16 Dec ~10:45 AM to 20 Dec 6:43 PM IST; the 13 runs in between
  fired while it was paused and did nothing, so the app got no update on 17, 18 and 19 Dec. On 20 Dec one catch-up run
  did all the checks and shipped the 16 Dec 10:43 work.
  Design compared so far: Flo (16 Dec: one clear main card, stories) and HotDoc's booking list, Doctolib, One Medical, Clove Dental, Practo, Apollo, Halodoc,
  Oscar Health (built for people who open a health app rarely: the same main actions in several places), Carbon Health,
  Ada (calm, one question at a time), NHS App (WCAG 2.2 AA, booking one step per page, clear add-to-calendar),
  Headspace (warm, friendly, few words per screen, guidance for first-time users), Maven Clinic (price always shown
  before booking, "Request availability" when no time is free), Oura (21 Dec: five tabs cut to three, "One Big Thing"
  for today at the top), Withings (21 Dec: users ask for a simpler dashboard with real numbers and less scrolling).
  21 Dec look at our pages: one clear card per screen, tabs and hubs fine; the one gap was booking-side (ASK (c): on a
  call day the Start video call button was low on the booking page and below Health alerts on Home; fixed 21 Dec).

## Kapoor Clinic page (improvement run 2026-12-15) — `ak_clinic.py`
- The owner's Hindi video says the clinic has X-ray and ultrasound, but the app said nothing about them. `/clinic`
  (public; Doctor tab): what the clinic has (`services()`: Doctor's check-up with Dr. Anil, Teeth with Dr. Siddharth,
  X-ray, Ultrasound; facts only from the registration board), "Ask about X-ray and ultrasound at the clinic. Your doctor
  may also ask for one at your visit.", Book a clinic visit, address + Google Maps + Share, booking times, Add a report,
  registration/HFR, Call 112. (Prices and scan booking came the same day, see the next section.)
- Linked from: the front page ("At Kapoor Clinic" section after the doctors, `front_section()`), the /doctor hub row
  "Our clinic" (`HUB_ROW`, first row of the "At Kapoor Clinic" group since 2026-12-20), /about and /contact (`ABOUT_CLINIC`), the doctor page's clinic
  card, and **Directions to the clinic** (`DIRECTIONS_BTN`) on a confirmed, upcoming clinic-visit booking (not on an
  unpaid one, so the video's pay screen is unchanged).
- Same run: /about and /contact said Dr. Siddharth sees patients only in person (out of date since his video calls on
  13 Dec): fixed. /contact got Hindi; two half-English booking-page lines were split for Hindi ("Please arrive a little
  early.", "💬 <doctor>: chat opens after your appointment."; the `💬 Chat with …` rule in `HI_RULES_JS` used to garble it).
- Test: `tests/test_clinic.py` (58, incl. a Hindi scan of 7 pages with `clinic_hi.js`).

## X-ray / ultrasound booking, clinic WhatsApp, ABHA Scan and Share (owner 2026-12-15: "Add these in the app", "not in the video") — `ak_scans.py`, `ak_clinic.py`, migration `20261215090000_scan_bookings_clinic_settings`
- **`/scans`** (Doctor tab; row "X-ray and ultrasound" on the /doctor hub after "Our clinic"; tiles + button on /clinic;
  `/scans?kind=ultrasound#book` preselects): the patient asks for a time at Kapoor Clinic: X-ray or ultrasound, who it is
  for (`who_field`), body part, "I am pregnant" (ultrasound only), who asked for it (Dr. Anil / Dr. Siddharth / another
  doctor / nobody), the same 10 times and 3 days as doctor bookings (`ak_slots.picker(..., busy_rows=)`), phone, note.
  **Cash at the clinic, never in the app, and no price in the app** (owner 2026-12-15: "the doctor will tell the
  payment ... just click on cash on clinic visit"): the form has a "💵 Cash at the clinic" box ("The doctor will tell you
  the price. Nothing to pay in the app.") and one button **"💵 Book · cash at the clinic"**; tiles, the patient's times,
  /clinic and the "confirmed" push say "Pay in cash at the clinic. The doctor will tell you the price." (`ak_scans.PAY_LINE`).
  Status: requested → confirmed / done / cancelled (the clinic confirms).
  "Before you come" card: photo ID, doctor's slip, tell staff if pregnant before an X-ray, the government form for
  pregnancy ultrasounds, and **"We never tell whether an unborn baby is a boy or a girl. That is a crime under Indian law."**
  (`NO_SEX`, PCPNDT Act; also on /clinic and the staff card: "Pregnancy ultrasound: fill in Form F. Never tell the sex").
- DB `scan_bookings`: own rows or `is_staff()`; patient inserts only the form columns; trigger `scan_bookings_guard`
  (SECURITY DEFINER so the clash check sees other patients' rows) stamps user/status, refuses times beyond the day after
  tomorrow, off the 10-time grid or <10 min away, more than 3 waiting, and a second booking of the same kind at the same
  time ('That time is already taken…'; X-ray and ultrasound at the same time are fine); a patient may only cancel.
  `scan_busy()` (anon) gives only kind + time. Staff can confirm, mark done, cancel, add a note and move to any time.
- Clinic side: Home Clinic list row "X-ray and ultrasound" (owners + reception, "N to confirm" chip) → `/manage#m-scans`
  (`manage_section()`); pushes: new/cancelled request → owners "🩻 …"; confirmed/moved/cancelled → the patient.
- **Clinic settings** `/clinic/settings` (owners; first row of *Clinic · Settings*): only the clinic's WhatsApp number
  (the X-ray/ultrasound price boxes were removed the same day; the app always saves the `xray`/`ultrasound` keys empty,
  the DB still allows them). Stored in `app_settings` key `clinic` (public read; trigger validates). **A number in `PRIVATE_PHONES` is refused
  and never shown** (`wa_number()`): the owner must give a separate clinic number. Nothing set on 2026-12-15.
- **WhatsApp without an account**: "Send on WhatsApp" (`wa_share`, `wa.me/?text=`) on a confirmed clinic visit's booking
  page and on each scan time (the patient sends the time + address + map to family); "Message the clinic on WhatsApp"
  (`wa_button`) on /clinic, /scans and /contact only once a clinic number is saved. Automatic WhatsApp booking/reminders
  need the owner's Meta WhatsApp Business Platform account (per-message fees): suggested, not built.
- **ABHA Scan and Share: not built.** It needs ABDM sandbox keys for the clinic (HFR IN0911572051 and both HPR IDs exist)
  and then ABDM certification, or a ready ABDM HMIS such as C-DAC eSushrut@Clinic. Told the owner the steps.
  **Owner 2026-12-15: "We will not use ABDM or ABHA."** The clinic has no ABDM keys: don't build or suggest ABDM
  linking, Scan and Share or ABHA features any more (improvement runs too). The existing optional "My ABHA number"
  box (/abha) stays as it is unless the owner asks to remove it.
- Test: `tests/test_scans.py` (82, incl. a Hindi scan of /scans, /clinic and /clinic/settings). Harness fakes
  `scan_bookings` (RLS + trigger rules), `scan_busy` and the clinic settings row. The SQL was tried on a local Postgres first.

## "Will you come?" before a clinic visit (improvement run 2026-12-15 10:43, idea from Saudi Arabia's Sehhaty) — `ak_come.py`, migration `20261215110000_visit_will_come`
- From 2 days before a confirmed clinic visit until its time, the booking page asks **Will you come?** ("✓ Yes, I will
  come" / "I can't come"; changeable until the visit). "I can't come" (and changing back) pushes every owner at once
  ("📅 Patient can't come"); the patient is pointed to Change date or time and the refund rules (nothing is cancelled for
  them). /manage shows "Will come" / "Can't come" (`staff_line`). The day-before reminder asks for the answer
  (`/booking/<id>#coming`). Hidden after "I have arrived", on video calls, unpaid/cancelled bookings and further ahead.
- DB `visit_confirms` (one row per booking): own rows or `is_staff()`; insert/update only for an own confirmed clinic
  visit in the next 48 hours; trigger stamps user and time; `delete_my_account()` deletes these rows too.
- Test: `tests/test_come.py` (38).

## Pay later: cash at the clinic, video calls confirmed on the phone (owner 2026-12-15) — `ak_paylater.py`, migration `20261215130000_pay_later_cash_and_phone`
- Owner: "in appointments there should be cash on clinic visit", and for video calls: "they will not pay ... you should
  not go to pay ... tell him a phone number, 9415232231, and there should be a call option ... ask, can I do video call to
  you at this time and this date ... when he touches 'I have called', say wait till he confirms". Owner said "not in the
  video" for the app additions of this day: the Hindi guide videos still show the old pay screen (ask before remaking).
- **Clinic visit: NO online payment** (owner, same day: "Delete online payment from appointment of clinic visit";
  `CLINIC_CASH_ONLY = True`). Booking a clinic visit calls RPC `choose_cash()` at once (`auto_cash` in `book()`;
  SECURITY DEFINER: own unpaid clinic visit, in the future, the same 30-minute-hold/15-minute clash check as
  `bookings_no_clash` → 'taken' → `LATE_MSG`; then confirmed + `pay_later`): "Your appointment is confirmed. Pay in cash
  at the clinic reception." Owners get "📅 New clinic visit … Will pay ₹… in cash at reception." The page says "💵 Pay in
  cash at the clinic reception: ₹…"; steps Booked → Confirmed → Visit → Paid. An older or failed one that is still
  unconfirmed shows only **"💵 Pay at the clinic" + ✓ Confirm my appointment** (`cash_card` → `POST /booking/<id>/cash`,
  push "💵 Cash at the clinic"; Home's upcoming card links to it). `cf-start`, the old Razorpay `checkout` and the UPI
  `paid` routes refuse clinic visits and phone-confirmed video calls (`no_online`, `NO_ONLINE_MSG`). Staff confirming an
  unconfirmed clinic visit on /manage ("✓ Confirm appointment") also marks it pay-later. /pricing "How to pay", /terms,
  /help, /about, /visits, the Fees card, the front page step and the doctor page say: clinic visit confirmed at once, pay
  in cash at the clinic; video call: call the clinic to confirm, then pay online (QR code on WhatsApp). Cashfree stays set
  up (membership, if ever switched on).
- **Video call**: `/book` for a video call no longer sends the patient to pay (`VIDEO_BY_PHONE = True`). The booking page
  shows **"📞 Call the clinic to confirm"** (`call_card`): tap the number, tell them the doctor, date and time, say
  "Please confirm my video call." (Hindi: "आप मेरी वीडियो कॉल कंफर्म कर लीजिए।"). **Only ONE thing to tap at first: the
  big number button 📞 94152 32231** (tel:+919415232231; +91 line for patients abroad; no WhatsApp on this card).
  Owner 2026-12-15: "there should be only one option when you are giving the number ... after the 3 to 5 minutes, that
  button should come": **✓ I have called** shows only 3 minutes (`AFTER_S = 180`) after the number was tapped on this
  phone (`AFTER_JS`, localStorage `akcall-<id>`, survives the trip to the phone app and a reload; without scripts it
  just shows). It does `POST /booking/<id>/called` → awaiting_confirmation, push to owners "📹 Video call booked" →
  `/manage#m-confirm`; refused with `CALLED_LATE` if someone took the time after the 30-minute hold.
  Then the page goes straight to "💳 Online payment" (`/booking/<id>#payqr`, `CALLED_MSG`).
  **The owner asked for 9415232231 on this card (2026-12-15): it is the only place in the app that shows a number from
  `PRIVATE_PHONES`; keep it off every other page** (`test_paylater` checks /telehealth, /visits, /doctor, /clinic,
  /doctors/anil, /contact). /telehealth's button is "Book the video call"; How it works says call the clinic, then tap
  Online payment for a QR code on WhatsApp.
- **Video calls are paid ONLINE, never in cash** (owner 2026-12-15, later: "he has to do an online payment, no cash ...
  click on online payment ... WhatsApp chat on this number 9415232231 ... automatically send ... date, time of the video
  call ... to which doctor ... can you give me the QR code"). After "I have called" (`told_called`) and on an older
  confirmed, unpaid video booking (above the call card) the page shows **"💳 Online payment"** (`qr_card`, `wants_qr`,
  `#payqr`): the patient's WhatsApp number box (prefilled from `contact_phone`, nothing stored), 3 steps and ONE green
  button "💳 Online payment · get the QR code on WhatsApp" → `wa.me/919415232231?text=…` (`WA_URL`). The message
  (`qr_message`, Hindi when the app is in Hindi): "Hello Kapoor Clinic. I want to pay online for my video call. Please
  send me the QR code for the payment." + Doctor, Date and time (India time), Fee, Patient, My number, Booking AK-000123.
  `QR_JS` puts the typed number into the link and blocks the tap under 10 digits. **WhatsApp only lets an app type the
  message: the patient still presses Send** (no app can send it for them). The clinic sends a UPI QR on WhatsApp.
  Summary line: "💳 Pay online: ₹… Get the QR code on WhatsApp"; Home's upcoming card: "💳 Pay online".
- **"✓ I have paid", then the reception confirms** (owner 2026-12-15, later: "as soon as he clicks ... the I have paid
  option ... then say wait ... when the reception, not the doctor, will confirm that you have paid, then the video call
  will be confirmed"; and "the booking list ... video calls come there too ... when they confirm, it is confirmed"):
  on the online-payment card of a called (not yet confirmed) booking, **✓ I have paid** (`#plpaid<id>`) is hidden until
  the green WhatsApp button is tapped on this phone (`QR_JS`, localStorage `akwa-<id>`; no wait). It does `POST
  /booking/<id>/i-paid` → stores the marker `WAQRPAID<id>` in `bookings.utr` (`PAID_MARK`, `said_paid`; patients may
  set `utr` while a booking is not confirmed, so **no database change**), pushes every owner "💳 Video call payment to
  check", and shows **"⏳ Please wait for the reception"** (`wait_card`, `PAID_MSG`: "The reception will check your
  payment. Your video call is confirmed once the reception confirms that you have paid.") with a Call-again button.
  Steps: Booked → Called → Paid → Confirmed → Video call; chips "Pay online" / "Waiting for the reception". The UPI
  `/paid` form can't overwrite the marker.
- **Clinic side (/manage)**: groups "To confirm" and "Waiting for the patient". A called video booking shows "📞 The
  patient says they called the clinic. They will ask for the QR code on WhatsApp …" (or, after I have paid, "💳 The
  patient says they paid on WhatsApp. Check the payment, then tap Payment received.") and ONE button **💵 Payment
  received · confirm video call** (asks "Has the patient paid?"; `booking_confirm` → `confirm_paid_video`: confirmed +
  `pay_later` + `paid_at` at once, push "✅ … We got your payment …"; /manage then says "Paid online (QR code on
  WhatsApp) ✓"). A video call is confirmed only once it is paid. Any other staff confirm still pushes the patient.
  Pay-later bookings show "💵 Pays cash at
  the clinic · ₹… not paid yet" / "💳 Pays online (QR code on WhatsApp) · ₹… not paid yet" and **💵 Payment received**
  (`POST /booking/<id>/money-in`, owners/staff only: sets `paid_at`), then "Paid at the clinic ✓".
- **"Paid" now means money received**: `bookings.pay_later` (patients can't set it: `bookings_guard`; new bookings start
  false: `bookings_insert_guard`). Doctor chat (`chat_unlocked`, `chat_open`), the rating box/policy, rating asks
  (`due_rate_asks`), receipts and /payments count a pay-later booking only after "Payment received" (`ak_visit.paid`,
  `ak_chat.paid`, mirrors the SQL); until then the booking page says "💬 Chat with the doctor opens once the clinic has
  your payment." Reminders, calls, arrivals, "Will you come?" and visit notes (`ak_visit.booked`) only need confirmed.
  Receipt "Paid by": "Paid to the clinic".
- Wording also changed on /visits ("Book this time", "Then pay online, or choose to pay cash at the clinic."), the Fees
  card (`pay_line()`), the front page's step 3 ("Confirm") and the doctor page's "How do I book" answer.
- Test: `tests/test_paylater.py` (152, incl. `paylater_pw.js`: the 3-minute button with Playwright's fake clock, the
  WhatsApp message in English and Hindi, "I have paid" showing only after the WhatsApp tap (`MODE=paid`), the
  reception's one-tap confirm, and Hindi scans of the call, online-payment, wait and cash cards). The SQL was run on a local
  Postgres copy first (guard, choose_cash ok/no/past/taken, anon refused, chat and rating rules, rate asks).

## "Get ready for your video call" (improvement run 2026-12-15 6:43 PM; idea from MDLIVE/Cigna, telehealth.hhs.gov and the American Heart Association) — `ak_ready.py`
- On a CONFIRMED video-call booking, until the call is finished or its window (start + 60 min) has passed, the booking
  page shows a checklist card (`#ready`, after the call card, before the pre-visit form) with 8 things to tick (`ITEMS`):
  quiet place with good light, phone charged, Wi-Fi or good signal, medicines and reports near you (link /reports),
  what to ask the doctor (link `#intake`: the pre-visit form card now has `id="intake"`), test camera and microphone
  (link /call-test), tap Allow, open the page 10 minutes early. "Ready: 3/8"; all ticked → "✓ You are ready for your call."
- Ticks stay on this phone only (localStorage `akrd-<booking id>`): no server call, **no database change**. Not shown on
  clinic visits, unconfirmed video calls (that page's one job is "call the clinic" / pay), cancelled or past calls.
- Test: `tests/test_ready.py` (47, incl. `ready_pw.js`: ticks, reload, per booking, all 8, the #intake link, Hindi scan).
  Browser tests must scroll a row to the middle before tapping: the fixed bottom menu otherwise catches the tap.

## "📷 Add a photo of the problem" (improvement run 2026-12-16 2:43 AM; idea from Push Doctor, Halodoc, Practo) — `ak_photo.py`
- The pre-visit card on a booking page (`ak_visit.reports_line(n, bid)`, clinic visits and video calls) has **📷 Add a
  photo of the problem** ("A rash, a wound, a swelling, an eye or a tooth? …") → `/reports?photo=1&next=/booking/<id>`.
- `/reports?photo=1`: the normal report page with a photo card (`start_card`: 4 tips: good light, close and sharp,
  one close and one further away, circle the spot with the drawing tools, keep the share tick on), title and type
  "Photo of the problem" (Hindi users: "तकलीफ़ की फ़ोटो"; type Other + `kind_other`, so **no database change**),
  shared with the doctors ticked. Saving goes back to `/booking/<id>#intake` ("Saved. The clinic's doctors can see it
  before your visit." / "Saved. Only you can see it."). `safe_next()` only allows `/booking/<digits>`; errors go back
  to the photo page.
- Owners' /manage booking cards: "📎 Shared with the doctors: …" (`staff_reports` + `staff_line`: the patient's
  shared reports from the last 30 days, 3 links + "+N" → /reports/all; not on cancelled or past bookings; reception
  doesn't get it, like the pre-visit form). RLS already limits staff to shared reports.
- `rcard()` now keeps the report type in its own `<span>` so it is translated. Harness: report uploads
  (`/storage/v1/object/reports/…`, `POST /rest/v1/reports`, signed links).
- Test: `tests/test_photo.py` (54, incl. `photo_pw.js`: tap the button, choose a photo, save, back on the booking).

## Clearer booking list (improvement run 2026-12-16 10:43, shipped 2026-12-20; ideas from HotDoc, Patient Access, MyChart) — `ak_bklist.py`
- Booking chips (`booking_chip()`: booking page, /visits, /telehealth list, /manage) now say what is true now
  (`ak_bklist.chip()`, checked before `ak_paylater.chip` and `BSTATUS`): a confirmed booking more than 2 hours past its
  time (`PAST_AFTER`) says **Past** (it said "Confirmed" for ever); an unconfirmed one whose time passed says **Not
  confirmed**; an unconfirmed clinic visit says **Not confirmed yet** (it said "Pay to confirm", but clinic visits are
  never paid in the app). Video calls keep the call-the-clinic chips from `ak_paylater`.
- My bookings (/visits): a booking with the doctor's notes gets **📝 Doctor's notes** under its row (`note_ids()`,
  `notes_link()`, one extra query in the same `par()`).
- **Doctor's notes** row also under My records (My health → My records, right after My reports; Me → My records):
  `NOTES_ROW`. /health/records now has 27 rows in all (`test_organized`).
- Hindi: "Past" keeps the existing "पिछली"; new: "Not confirmed yet" = "अभी पक्की नहीं", "Your doctor's notes" (the notes
  card heading, had no Hindi), and the doctor choices on /visits ("Dr. Anil Kapoor · ₹1,000" is one text node inside
  `<option>`, so `HI_PAIRS` makes them from `SERVICES`). No database change.
- Test: `tests/test_bklist.py` (48, incl. "Write visit notes" once confirmed and a Hindi scan of /visits, /booking/2, /booking/5 and /health/records).

## Changing or cancelling a booking (owner 2026-12-20: "आप ऐड कर दो।", the 4 changes from detail audit 1) — `ak_bkchange.py`
- **Pushes both ways**: a patient cancels → every owner gets "❌ Patient cancelled a booking" (patient · doctor, time,
  the reason if given, and for a paid one "Paid ₹X: full refund due (cancelled 24+ hours before)" or "no refund (less
  than 24 hours before)") → `/manage#m-past`; a patient moves → owners "📅 Patient moved a booking" (from … to …) →
  `/manage#m-upcoming`. The clinic cancels on /manage → the patient gets "❌ Your booking was cancelled … The clinic
  cancelled it." (+ "You get all your money back." when paid) → `/booking/<id>`; the clinic moves → "📅 New time for
  your booking". Messages: "Booking cancelled. The clinic has been told." / "… The patient has been told." and the same
  for "New time saved".
- **No changes once the time has passed** (`is_past`, `stop_change`): the booking page hides "Need a different time?"
  and the server refuses a patient's move/cancel (`PAST_MSG`: "This time has passed … You can book a new time.").
  Staff on /manage can still cancel or move a past booking. A cancelled one refuses both (`GONE_MSG`).
- **In-page cancel step** (`cancel_box`, replaces the English-only browser pop-up): "Cancel booking" opens a box with
  the doctor and time, what happens to the money for THIS booking (`money_box`: nothing paid → "you lose nothing";
  paid 24 h+ before → "You get all of it back within 5 to 7 working days"; later → "the money is not returned. Instead,
  you can move the booking …"; link to /refunds), an optional reason (`REASONS`, "Only the clinic sees your reason."),
  **Yes, cancel this booking** and **No, keep this booking**. Staff see "The patient gets a message on their phone."
  and no reason box. The reason goes only into the owners' push: **no database change**.
- **Book a new time** (`new_time_btn` → `ak_visit.book_again_url`) on a cancelled booking's page; the small "Book
  again" row no longer shows on cancelled bookings. The cancelled card's three lines got Hindi (they had none).
- Test: `tests/test_bkchange.py` (53, incl. pushes, past/cancelled refusals, the staff box and Hindi scans of the
  cancel step and the cancelled page).

## Find anything, back links, smaller lists (owner 2026-12-20: "हमारा ऐप ज़्यादा ऑर्गेनाइज्ड है बाकी हेल्थ केयर ऐप से") — `ak_find.py`
- Measured first (Playwright walk of every page, patient + owner): 125 patient pages, none deeper than 3 taps, but 67
  inner pages had no way back (an installed app has no browser back button) and nothing listed the whole app. Compared
  with MyChart (menu of every activity in categories + search field, 4 shortcuts on Home), the NHS design system (Back
  link at the top left of inner pages) and One Medical.
- **`/find` "Find anything"**: every place in the app in labelled groups (`groups()`: See a doctor, Talk to your
  doctor, At Kapoor Clinic, Read and learn, Ask AI, the five My health groups, the Me groups, About us and rules; owners
  and reception get the Clinic groups first, without counts), each place once. A search box filters as you type
  (`FIND_JS`): the row's own words (English or Hindi on screen) + extra words in `KEYS` ("bp", "dawa", "parchi", बीपी,
  दवा …), every word must match, empty groups hide, "Nothing found" → Ask a health question / Feedback; `?q=` keeps the
  word. **Home: the search box sits right under the "Good evening, <name>" block for everyone** (owner 2026-12-20:
  "उस पूरे ब्लॉक के नीचे आए फाइंड एनीथिंग", and "the patient should also get it"; `home_box()`); on every other
  signed-in page a 🔍 button in the header (`find_btn`, before the language button; not on Home). New feature →
  it appears on /find by itself when it is a row of a hub; add search words to `KEYS`.
- **Back link** `← <parent>` at the top of inner pages (`back()`, hooked in `A.page()` as `A.BACK_LINK`; `parent()`:
  sub-pages via `SUB`, owners' clinic tools → Home, Doctor-tab rows → Doctor, My health rows → their group page, Me
  rows (`ME_PATHS`) → Me, else the tab). **Booking pages and lists too since 2026-12-21** (owner: "Add the back link
  and rename Visits to My bookings"): /booking/<id> → My bookings, /visits, /telehealth and /scans → Doctor,
  /doctors/<key> → Our doctors, /manage → Home (`SUB` + `NO_BACK`). Not on the "Check your booking" step (its Change
  button goes back with the choice kept), receipts, tab pages, gates, calls, chats (they have their own ←), the notes
  writer, the doctor-profile editor, or pages that already have a Back link. Signed-in pages only.
- **Smaller labelled lists**: the Doctor tab's 11 rows are 4 groups (`ak_home.doctor_groups()`: Your visits, Talk to
  your doctor, At Kapoor Clinic, Read and learn; the Book card and upcoming card above are unchanged); My records'
  10 rows are 3 parts (`ak_home.GROUP_SPLIT`: For your doctor, Papers and IDs, Plans and downloads). The Me rows are
  `A.me_groups()` and the clinic rows `ak_home.clinic_groups()`, shared by their pages and /find.
- **/visits is called "My bookings"** (owner 2026-12-21; heading and browser tab; it said "Visits" while every link
  called it My bookings); its bookings card is now "Upcoming" ("No upcoming bookings." when only past ones), and the
  cancelled booking's button says "Back to My bookings".
- Test: `tests/test_find.py` (131, incl. `find_pw.js`: typing on Home, the 🔍, bp/dawa/X-RAY/two words/nothing found,
  Hindi typing, and a Hindi scan of /find, /doctor, /health/records, /water). (/water's day labels got Hindi on 21 Dec.)

## 📅 Medicine times in the phone's own calendar (improvement run 2026-12-21; idea from the new HMG app's calendar sync) — `ak_medcal.py`
- For patients whose app reminders don't arrive (iPhone without the app on the Home Screen, battery savers, no
  internet). On /meds, after the reminders card, a folded card **"📅 Medicine times in my phone's calendar"** (`card()`;
  only when an active medicine has a time): tick box "Show the medicine names in my calendar" (on; unticked → every
  event just says "💊 Medicine time (AK Healthcare)"), **📅 Add to my calendar** → `GET /meds/calendar.ics` (one daily
  repeating 10-minute event per dose time with an alarm at that minute, all medicines of that time in one event, free
  time, on the patient's own clock `A.my_tz()`, a VTIMEZONE only for zones with one offset all year, stable UIDs so
  adding again updates instead of doubling; iPhone, Samsung Calendar, Outlook: "open the file and tap Add all"), and
  one button per time for **Google Calendar** (`/meds/gcal?t=HH:MM`, opens Google's add page in a new tab with
  `recur=RRULE:FREQ=DAILY` and `ctz`). The text asks the patient to tick the dose in the app (link to /meds, always
  https on the live site). Hindi titles when the app is in Hindi. Nothing stored, nothing sent anywhere: **no database
  change**. "Keep the app reminders on too: only the app can tick your doses."
- Same run: an empty /meds shows a big **+ Add a medicine** button to the form (`#addmed`, like Medisafe), and /water's
  day labels keep the day word in its own `<span>` (Hindi सोम…रवि). "calendar"/कैलेंडर finds /meds on Find anything.
- Test: `tests/test_medcal.py` (68, incl. a Hindi scan of /meds and /water).

## Today's doses on /meds and "only when needed" medicines (improvement run 2026-12-22 6:43 PM; ideas from Apple Health Medications, Medisafe, MyTherapy) — `ak_medtoday.py`
- The Today card on /meds starts with **"1 of 3 doses taken today"** and a green bar (`role=progressbar`), and says
  **"✓ All of today's doses are ticked."** when done. A ticked dose shows **"✓ Taken · 8:05 AM"** (`medicine_logs.taken_at`
  on the patient's own clock, `A.my_tz()`); a dose whose time has passed today and is not ticked shows an amber
  **"Not ticked yet"** (never "missed": the patient can still tick it). Later doses show nothing extra.
- The medicine form has a tick box **"Only when needed (no fixed time)"** (`prn_box`; "like an inhaler … no reminders;
  on your list for your doctor and the medicine checks"). Such a medicine is saved with no times (the prescription's
  "Only when needed" already did this), so it has no dose rows, reminders or calendar events, and is listed under All
  medicines as "only when needed" (now in its own `<span>` for Hindi). With neither a time nor the tick: "Pick a time,
  or tick Only when needed." The edit form shows the box ticked for such a medicine.
- No database change. The harness now stamps `taken_at` on ticks like the database does.
- This run was built in a separate clean copy of the code (`/home/user/ak-run`, branch `run-1222` from main) so the
  stopped prescription line/watermark/108 work in `/home/user/ak-colour` did not go live with it.
- Test: `tests/test_medtoday.py` (40, incl. a Hindi scan of /meds).

## Check your booking, search everything, Write prescription (owner 2026-12-21) — `ak_bkcheck.py`, `ak_find.py`, `ak_visit.py`
- **Check your booking (A1)**: `POST /book` for a clinic visit without `ok=1` shows `ak_bkcheck.page()` (h2 "Check your
  booking", "Nothing is booked until you tap Confirm booking."): doctor, Date/Time/Type "Clinic visit"/Fee tiles, For,
  Mobile number, Where (clinic address), "💵 Pay in cash at the clinic reception when you come. Nothing to pay in the
  app.", the member note, `COME_LINE`, then **✓ Confirm booking** (the same form again with `ok=1`) and **Change**
  (`/visits?service=..&slot=..#book`). A time taken meanwhile goes back with `TAKEN_MSG`. Video calls are unchanged
  (no check page). No back link on it (bookings rule). **A2**: `SERVICES` names "Clinic visit with Dr. …", `kind_label`
  "Clinic visit", fee rows, /visits ("Book a clinic visit"), Home card, cash card ("✓ Confirm my clinic visit"), toasts
  ("Your clinic visit is confirmed. Pay in cash at the clinic reception."), About, Delivery, calendar titles.
  **A3**: `ak_paylater.UPCOMING` for the new-visit and cash pushes. **A4**: `ak_bkcheck.COME_LINE` on a confirmed,
  not-past clinic visit's booking page.
- **Find anything finds everything** (owner: typing "doctors" must bring every doctor option, not one page):
  `ak_find.extras()` adds rows shown only while typing (section "More in the app", class `fxr`): each doctor's page,
  clinic visit with each doctor, video call with Dr. Siddharth, X-ray and ultrasound booking, Call 112, every Help
  question, every after-care sheet, published articles. `MATCH_JS` (both boxes) matches plurals/singulars (English and
  Hindi endings). **Home shows live results under the box** (`HOME_JS` loads `/find?frag=1` once, top 8, title matches
  first, then "See all results" or "Nothing found for this word." → Ask a health question). Hints say "like doctor,
  medicine or BP".
- **Write prescription** (owner: "राइट विजिट नोट्स मत रखो, उसकी जगह रखो राइट प्रिस्क्रिप्शन"): the /manage button is
  **✍️ Write prescription** (then "Prescription sent ✓"); the writer is a prescription pad (`.rx.rxpad`: clinic and
  doctor with qualifications/registration, patient, date, consultation, allergies from the pre-visit form, complaint,
  findings and diagnosis, ℞ medicines, tests, advice, follow-up, after-care, the doctor's name) with **📤 Send
  prescription to the patient**; push "📝 Dr. … sent your prescription". Same `visit_notes` table: **no database change**.
  "Doctor's notes" is now **"Doctor's prescription"** everywhere a patient sees it (rows, My bookings link, /notes);
  doctors see "Prescriptions you wrote". Later the same day (owner asked again "is it the prescription format?"):
  "Medicine 1" kept on one line in the pad (`.mnum`), "That prescription was not found.", and /aftercare says
  "add these steps to your prescription". (The patient's own "My visit notes" on /visits is a different thing and stays.)
- **The prescription page** (owner: "पूरा प्रिस्क्रिप्शन ... नीचे क्लिनिक कहाँ पे है ... प्रिंट और शेयर बटन"): the whole
  sheet, the clinic's name, address, registration and Google Maps link at its foot (`RX_FOOT`, also on paper), then two
  big buttons **🖨️ Print** and **📤 Share** (patient only; `share_text()` = the whole prescription + clinic address as
  text → the phone's share sheet, or WhatsApp when the phone has none). Nothing is sent by the app itself.
- **Medico-legal line and watermark** (owner 2026-12-21: "प्रिस्क्रिप्शन के नीचे एक लाइन ... दिस पेपर इज नॉट फॉर मेडिको
  लीगल पर्पस" and "प्रिस्क्रिप्शन के ऊपर AK हेल्थ केयर का वाटर मार्क भी बना दो"): the last line of every prescription is
  **"This prescription is not valid for medico-legal purposes."** (`ak_visit.NOT_ML`/`RX_ML`; Hindi "यह पर्चा मेडिको-लीगल
  (कानूनी) काम के लिए मान्य नहीं है।"), on screen, on paper, at the end of the Share text and on the doctor's writing pad.
  A faint AK Healthcare logo and name sit diagonally in the middle of the sheet behind the writing (`RX_WM`, opacity
  .07, .09 on paper). The sheet's logos use their own colour id `lgrx` (`RX_LOGO`): the page header holds the first
  `id="lg"` and is hidden on paper, which made the printed logo lose its wine square. Built 21–22 Dec; the owner said
  Stop twice, then "Yes" again on 27 Dec, and it went live on 27 Dec together with the 108 change below.
- Test: `tests/test_bkcheck.py` (101, incl. `bkcheck_pw.js`: tap a time → check page → confirm, Home "doctors",
  Share text, Hindi scans of the prescription, the writer and the check page).

## Test before your video call: camera, microphone, sound, internet (improvement run 2026-12-21 10:43; idea from the NHS Near Me test call) — `ak_calltest.py`
- `/call-test` (moved out of `ak_tools.py`; title still "Test camera and microphone", so every link still fits): one
  tap on **Start the test** checks the **camera** (picture starts; else blocked / busy in another app / none found /
  no picture), the **microphone** (hears the patient within 12 s, else "We cannot hear you yet") and the **internet**
  (2 small pings, a 200 KB download and a 100 KB upload to `/api/net-test`, then whether a video connection can be made
  on this network with the same servers as a real call, `/api/net-test/ice` → `ak_calls.ice_servers()`: no srflx/relay
  candidate → "Video may be blocked", no RTCPeerConnection → "Video calls not possible here"). **Sound**: "▶ Play a
  sound" plays a chime made on the phone (WAV, `<audio>`), then "Did you hear the sound?" Yes / No.
- Each row ends as a green "works" chip, amber warning or red problem, with plain steps under it (`FIX`, from the NHS
  Near Me troubleshooting guides). After all four: "✓ Everything works. You are ready for your video call." or "Some
  things need fixing" + "Tell us on Feedback" (no phone number on this page). The last result is kept in localStorage
  `akct` on the phone only.
- `/api/net-test` serves random bytes (no-store, max 256 KB) and counts uploaded bytes; it only checks that a sign-in
  cookie is present (no database trip, so the timing is the network). Nothing is recorded, stored or sent: **no
  database change**. The booking-page link and the Get-ready checklist are unchanged (bookings rule).
- Test: `tests/test_calltest.py` (84, incl. `calltest_pw.js` in 5 modes with a fake camera/microphone and a stand-in
  video connection: good, camera refused, offline, network blocks video, Hindi).

## Six video-call booking fixes (owner 2026-12-21: "Make all six video call booking fixes", detail audit 3 ASK a–f) — `ak_vcfix.py`
- **(a)** /telehealth "My video calls": each row says the doctor ("Dr. Siddharth Kapoor · ₹500").
- **(b)** /telehealth's header: "Video call with a doctor" until a doctor is chosen; `?doc=anil` / `?doc=sid` → "Video
  call with Dr. …" (the doctor choice links, Dr. Anil's video buttons on the doctor page, AI pages, Book again and the
  call's "Book another video call" now carry `?doc=anil`). Dr. Anil is still preselected in the form. The chosen doctor
  is kept through "Add them to My family first" (`ak_vcfix.BACKS`, `who_field` quotes the address) and error returns
  of `/book` (`back` = `/telehealth?doc=anil|sid`).
- **(c)** Call day (`call_day()`: a confirmed video call on today's India date, before start + 60 min): the booking
  page's top card shows **📹 Start video call** under "Starts in …" (`top_start()`, `#callnow`; a disabled one with "The
  button turns on at 10:50 AM, 10 minutes before your time." before the window), and the lower "Your video call is
  confirmed" card then has no second button (it still reloads the page when the button turns on). Home puts the
  upcoming card above Health alerts on that day (`home_first()`, unless the consultation is already finished).
- **(d)** `ak_paylater.steps`: a phone video call (no `pay_id`, no real UPI reference) keeps Booked, Called, Paid,
  Confirmed, Video call after the reception's "Payment received"; old online-paid bookings keep their 4 steps.
- **(e)** `ak_visit.booking_extras`: "Add to calendar" on a video call only once it is confirmed (clinic visits unchanged).
- **(f)** The patient's call screen /call/<id> starts the camera on opening and shows the patient's own picture full
  screen, mirrored, video only and muted (no sound comes back): "This is you. The doctor will see you like this." /
  "Sit in good light and keep your face in the picture." + the green "📞 Call Dr. …" (CALL_JS `preview()`, `.cs.pre`).
  Mute and camera buttons work before calling; tapping Call reuses the same camera (asked once), moves the picture to
  the small tile and rings as before. Camera refused → the old screen with the green button. The doctor's screen is
  unchanged. Nothing is sent before the tap.
- Hindi: the call screen's plain words (Starting your camera…, Connecting…, Mute, Recording, the sub line …) and rules
  in `HI_RULES_JS` for "Video consultation with Dr. … (10 minutes) …", "📞 Call Dr. …", "Ringing Dr. …", plus "Who is
  this for?" options ("Me (name)", "name (Child)", "Add someone else"), which had no Hindi. No database change.
- Test: `tests/test_vcfix.py` (80, incl. `vcfix_pw.js` in 3 modes: good, camera refused, Hindi; and a Hindi scan of
  /telehealth, /booking/1, /booking/4 and Home).

## Emergency number 108 (owner 2026-12-22: "Change emergency 112 to 108", "Then make it live"; Stop, then "Yes" on 27 Dec; live 27 Dec) — `ak_sos.py`
- Every "Call 112" / `tel:112` / "Emergency · 112" in the app now says **108** (India's ambulance number), so lines
  that said "ambulance or police" now say "ambulance". Hindi: `ak_sos.py` (28 pairs, merged only where the app has no
  Hindi yet). Search words for "112" still find the Call 108 row on Find anything.
- **Patients outside India** (`ak_world.here_sos()`): their own country's number from `SOS`, or **112** for countries
  not in that list (most mobile phones send 112 to the local emergency service); WORLD_JS now swaps 108 (never a reading
  like 182/108 or "108 mg/dL"). A phone on India time (VPN) keeps 108. /abroad still says "In most other countries, 112
  works from a mobile phone." Tele-MANAS 14416 is unchanged.
- Store listing text (`store/guide.html` and the store guide page): "In an emergency, call 108." Both Hindi guide
  videos were remade on 27 Dec: only the emergency-card screen and its caption ("एक टैप में 108 पर कॉल") changed;
  the voice never says the number, so the sound and timing stayed the same (`node capture_hi.js card`, then render).
- Tests: test_world (Russia gets 112, India keeps 108, `world_pw.js` with 182/108), test_clinic, test_scans, test_find,
  test_bkcheck.

## Kapoor Clinic prescription pad for Dr. Anil (owner 2026-12-27, with a photo of the clinic's paper pad) — `ak_pad.py`
- Owner (Hindi): "Dr. Anil Kapoor's prescription should be this one, this is the prescription pad ... whatever the doctor
  writes should come out on this pad. Dr. Siddharth Kapoor's I will send tomorrow." So `PAD_DOCS = {"anil"}`: Dr. Anil's
  prescriptions (patient page /notes/<id>, print, and the doctor's writing form) look like the paper pad: blue
  "Kapoor Clinic" band with the address "Opp. Kamal Cinema, Palia Kalan, Kheri-262902" and an orange line, the KC logo
  with a faint stethoscope and "रविवार बन्द", the doctors' column as printed (Dr. A.K. Kapoor M.B.B.S., M.D. (Med.) Lko.,
  U.P.M.C. 17204, Consulting Physician; Dr. Siddharth Kapoor M.D.S., मुख व दंत रोग विशेषज्ञ; Dr. Chandni Kapoor B.D.S.,
  Dental Surgeon), Date, R<sub>x</sub>, the doctor's writing, and the pad's bottom band "Permitted for management /
  Address and Identity - Not Verified". The medico-legal line, the watermark and "call 108" stay. One A4 page in print.
- **Dr. Siddharth's phone number printed on the paper pad is left off** (PRIVATE_PHONES rule). His own prescriptions keep
  the old AK Healthcare sheet until the owner sends his pad photo: then add `"sid"` to `PAD_DOCS` (and his own column
  if his pad differs). The Share text starts "Prescription · Kapoor Clinic" + Dr. A.K. Kapoor's line + the address.
- The pad's printed words are `translate="no"` (LG_JS now skips anything inside `translate="no"`, like ak_lang already
  did), so in Hindi the pad stays as printed. Hindi: "Follow-up" = "फ़ॉलो-अप" (was missing).
- The pad says closed on Sunday ("रविवार बन्द"): the owner said yes to closing Sundays in the app too (27 Dec), see
  "Closed on Sunday" below.
- Same `visit_notes` table: **no database change**. Test: `tests/test_pad.py` (29, incl. `pad_pw.js`: Hindi keeps the
  pad as printed, print to PDF = 1 page).

## Owners who are not doctors write prescriptions in the doctor's name (owner 2026-12-27: "Ans 1 yes") — `ak_visit.py`, migration `20261227120000_owners_write_rx_sunday_closed`
- Asked: "Should Dr. Anant's and Chandni's accounts also be able to write prescriptions, in the booked doctor's name?"
  Owner: yes. So every owner account can open ✍️ Write prescription on /manage. A doctor (`my_doc()`) writes as
  themselves and changes only their own; an owner who is not a doctor (Dr. Anant, Chandni) writes in the BOOKED
  doctor's name (`write_as(b, cur)`: the booking's doctor, or the existing prescription's doctor) and may change it.
  Reception and patients still can't. The writer shows "You are writing for Dr. …. It goes to the patient in the
  doctor's name. The clinic keeps a note that you typed it." and the signature line "The doctor's name and
  registration go on the prescription." (`SIG_PROXY`). The patient sees only the doctor's name, push and pad included.
- DB: `visit_notes.written_by` (uid) + `writer` (`owner_name()`), stamped by the trigger `visit_notes_stamp` on insert
  and whenever the content changes (the follow-up cron's `follow_up_sent` update keeps them). Insert policy "clinic
  owners write notes" (`is_owner()` and either the doctor is me or I am not a doctor; the trigger picks the booking's
  doctor), update policy "the doctor or an owner who is not a doctor changes them". Clients can't set `writer` by hand.
- Clinic only (/notes/<id> for owners, not the patient): "Typed by Chandni Kapoor. Only the clinic sees this."
  (`typed_by()`), when the writer isn't the doctor. Dr. Sid can't change Dr. Anil's prescription ("Only Dr. Anil Kapoor
  can change this prescription."). Hindi pairs in `ak_pad.HI_PAIRS`. Test: `tests/test_ownerrx.py` (31). The SQL was
  run on a local Postgres copy first (Chandni/Anant write in the booking's doctor's name, Sid refused on Anil's,
  patient/reception/locked owner refused, `writer` can't be set by hand, the cron keeps the writer).

## Closed on Sunday (owner 2026-12-27: "Ans ... 2 yes") — `ak_slots.py`, same migration
- The clinic's pad says "रविवार बन्द", so patients can't book a clinic visit, a video call or an X-ray/ultrasound on a
  Sunday, or move a booking to one. `ak_slots.CLOSED = {6}` (Python weekday): the day row still shows 3 days, a Sunday
  tile says **Closed** (Hindi बंद) with no times, and tapping it says "The clinic is closed on Sunday. Please pick
  another day." (`SUN_MSG`); "Next free" skips Sundays; the note under "Pick a day" adds "Closed on Sunday."
  (`CLOSED_LINE`), and `TIMES_LINE` is "Times: Monday to Saturday, 11:00 AM to 1:00 PM and 3:00 to 5:00 PM (India
  time). Closed on Sunday." The server (`when()`, `why()`, `refused()`) and the database refuse a Sunday for patients
  (`bookings_no_clash` after the staff check, `scan_bookings_guard` on insert). **Reception and owners can still book
  or move to a Sunday** (owner 2026-12-14: staff may book any day and time). Existing Sunday bookings stay. To close
  another day, change `CLOSED` and the two SQL checks (isodow 7 = Sunday) together.
- Tests run on any weekday: the harness closes the day 4 days ahead (never in the window), and `CLOSED=0/1/2` closes
  today/tomorrow/the day after for `tests/test_sunday.py` (34, incl. `sunday_pw.js`: the Closed tile, the message,
  Hindi; run with `CLOSED=1`). The Hindi guide videos' step 4 was recaptured (the Sunday tile and note show) and its
  third chip now says "रविवार को क्लिनिक बंद" (the voice is unchanged).

## "Explain every line" was REMOVED (owner 2026-12-28) — `ak_readrx.py` is now only two redirects
- Owner (Hindi, with a screenshot of the live page showing "The AI could not answer right now (error 503)"): "ये सब
  डुप्लीकेट्स मत बनाओ। जब आस्क एआई कर रहा है तो ये क्यों डाला ... ये चीज़ हटा दो। अगर कोई भी डुप्लीकेट चीज़ मत रखो ऐप में".
  So the "🔎 Explain every line" button (report page) and "🔎 What does my prescription mean?" (clinic prescription)
  are gone. Ask AI is the one place to ask about a paper: the report page's button is "Ask AI a question about it"
  (`/helper?report=<id>`). Old links: `/reports/<id>/read` → `/helper?report=<id>`, `/notes/<id>/read` → Ask AI with
  "Please explain my prescription in simple words." `tests/test_readrx.py` was deleted.
- **Rule from now on: never build a second page that does what an existing feature already does** (check Find
  anything and the hubs first). The harness still has the unused "REPORT READER" fake answer.

## The full prescription (owner 2026-12-28) — `ak_rxfmt.py`, `ak_pad.py`, `ak_visit.py`, migration `20261228130000_prescription_details`
- Owner (Hindi): every owner prints, patients print and share with family, an Apollo-level format, the prescription in
  the video call, Dr. Siddharth's pad with the dental chair as its watermark, Share sends the whole prescription as a
  PDF, and "when the doctor sends it, put the medicines in the patient's app even if they never open it".
- The writer has the doctor's readings (age, sex, weight, height, BP, pulse, temperature, SpO₂, sugar) and allergy
  (`visit_notes.details`, checked by `rx_details_ok`); medicines show as a table with the Indian code (1 - 0 - 1), the
  generic name and "till <date>". Dr. Anil's prescriptions use the Kapoor Clinic pad, Dr. Siddharth's the Kapoor Dental
  Clinic pad (`ak_pad.dental_sheet`, dental chair watermark `public/pads/sid-chair.webp`; his mobile and email are left
  off). A QR code (tappable on the phone) opens `/rx/check/<signed token>`: a public page that says the prescription is
  real (doctor, date, RX number, the patient's initials only). One **📤 Share PDF** button (`RXPDF_JS`, html2canvas in
  `public/js/`, the phone's share sheet or a download) + **🖨️ Print** (1 or 2 A4 pages). The doctor's call screen has
  a 📝 Prescription button that opens the writer inside the call.
- **The database does the adding** (trigger `visit_notes_to_app`, so it works with the app closed): the readings go
  into My readings, the allergy into the profile, the medicines into My medicines with reminders (`medicines.rx_booking`,
  `until`; `due_doses` stops a finished course), and `rx_report_sync()` puts the prescription in **My reports** (title
  "Prescription: <diagnosis>", the visit's date, the whole text in the notes, one row per booking via
  `reports.rx_booking`, updated when the doctor changes it, `shared = false`). Patients can't create or move such a row
  (`reports_rx_insert`, `reports_guard`). In My reports it says "From the clinic" and opens `/notes/<booking>`.
- Duplicates removed (owner: "don't keep any duplicate thing"): the second "how to take" timetable (the table says it),
  Save PDF (Share PDF saves it on phones without a share sheet), the "Tests to do" line of the Added card, and the
  patients' separate prescription list: `/notes` sends patients to My reports (owners keep it), and the "Doctor's
  prescription" rows on the Doctor hub and My records are gone (the five My health pages now have 27 rows; the
  Doctor tab 10). The next follow-up shows
  on My reports (`ak_visit.followup_card`).
- Test: `tests/test_rxfull.py` (51, incl. `rxfull_pw.js`: Share PDF on a phone without a share sheet, 360 px phone,
  print pages, Hindi).

## Papers saved in My reports by themselves (owner 2026-12-28) — `ak_papers.py`, same migration
- Owner (Hindi): a paper is saved by itself with the date on it and a title saying what it is; the same paper is never
  saved twice ("look at everything written, not only the date"); Ask AI gets an attachment button and a medical paper
  sent there is saved too; nothing from a prescription needs the patient's permission; a photo of Dr. Anil's paper is
  typed onto his pad, Dr. Siddharth's (or Dr. Chandni's) onto the dental pad; a paper from any other doctor or place
  goes on an **AK Healthcare pad** with that doctor and place, and **never shows Anil Kapoor, Siddharth Kapoor or
  Chandni Kapoor**.
- My reports: the title is optional. After saving, the report page reads the photo by itself (`READ_JS` →
  `POST /api/reports/<id>/read`, Gemini `gemini-2.5-pro` first, "copy only, never add"): title "Prescription: Fever and
  cough" / "Blood test: Thyroid test", the paper's date, the doctor. Then `apply()`: not medical → nothing; the same
  paper (same file hash, the same content key over date, doctor, place, complaint, diagnosis, tests, advice, medicines
  and lines, or the same RX number) → the copy is deleted and the page says "This paper is already in My reports";
  otherwise the typed copy is stored with `report_rx_put()` (server secret, own report only, `reports.rx_data` + `pad`)
  and, for the patient's own paper, medicines (not unclear lines, not ended courses, not names already listed; a paper
  for someone else adds "For <name>"), readings ("Paper · <doctor>") and allergies are added at once. The page shows
  "✓ Added to your app", the pad (`pad_html`: anil / sid → the clinic pads with "Typed by the app from your photo of the
  paper …", else `ak_sheet()`), Print and Share PDF, and the photo folded under "See the photo of the paper".
- The AK Healthcare pad: "AK Healthcare · Typed copy of your paper", the other doctor, qualifications and place, patient,
  date, vitals, allergy, complaint, diagnosis, medicines, tests, advice, "Written on the paper" lines, the typed-copy note,
  "This typed copy is not valid for medico-legal purposes.", and the place + address + Google Maps only when the paper
  gives an address. Our doctors' names are scrubbed (`OURS`, `scrub()`; a line like "Referred by Dr. Anil Kapoor" is
  dropped).
- Ask AI: 📎 Attach a paper (`ATTACH`, shrunk in the browser); the AI answers about it and `save_attached()` saves a new
  medical paper the same way ("📁 Saved in My reports: …" under the answer); a paper already there is not saved again.
- DB: `reports.file_hash`, `content_key`, `rx_data`, `pad`, `read_at`; `medicines.from_report` (cleared when the paper
  is deleted). The SQL was run on a local Postgres copy first.
- Test: `tests/test_papers.py` (55; the harness answers "PAPER CHECK" from a `PAPER:<tag>` marker in the fake photo:
  anil, sid, other (a lab), otherrx (another doctor's prescription for Ramesh), xray, rash).
- **Old papers** (owner: "जितने भी पुराने प्रिस्क्रिप्शंस ... नए तरीके में चेंज कर दो"): a paper saved before this
  (a file, no `read_at`, not a clinic prescription) is typed onto the new pad by itself when the patient opens My reports
  (`old_papers()`: up to 10 a visit, one at a time through `/api/reports/<id>/read`, "Typing your saved papers onto the
  new pad… N / M", then the page reloads; only after the AI agreement; a paper the AI could not read is tried again
  only the next day on that phone, localStorage `akold-<id>`). A copy that turns out to be the same paper as
  another is removed, like a new one. The clinic's own prescriptions changed with the migration (`rx_report_sync`).
- Report titles keep the kind word in its own `<span>` (`title_html()`: "पर्चा: Fever and cough" in Hindi); the
  report list shows the paper's date as "Mon 28 Dec 2026" (it said "2026-12-28").

## Paper reading fixed: eye papers, eye drops in Ask AI (owner 2026-12-28 10:19 PM) — `ak_papers.py`, `ak_ai.py`
- Owner (Hindi, 3 screenshots): "ना ही AI ये सही से पढ़ रहा है, इसमें आई ड्रॉप्स मेडिसिन बता नहीं रहा है ... ये आई चेकअप वाला ...
  तुमने बोला था ये पैड में आ जाएंगे, कुछ आया ही नहीं है". Dr. Anil's account had 6 "Eyes check up" photos (reports 2–7,
  an eye-hospital prescription and eye-field printouts); none was ever read (no `read_at`), and Ask AI said "several eye
  drops and capsules" without names.
- Found in the live logs: about 20 reads in half an hour, each answered 200 with an error: `gemini-2.5-pro` was still
  writing at the 60 s read timeout (it copied every number of the eye-field charts), and the other models were refused
  at once (many papers read at the same time). The real AI path for papers had only been tested with the fake AI.
- Fixed: the reader prompt keeps `lines` to 25 and reads a printout with charts (eye field, hearing, ECG) as its summary
  numbers and printed result, and eye/ear drops say which eye and how many drops; `read()` waits up to 95 s for the
  first model (100 s in all, later models 60 s); `gemini_parts` tries a busy model (429/503) once more after 3 s, uses a
  cut-off JSON answer (`loads_loose`), and with `log="paper"` writes each failed try to the server log ("[ai paper]
  gemini-2.5-pro: error 429 …", no patient data); `api_read` reads one paper at a time per report (`READING`, "busy")
  and at most two at once per server (`GATE`), prints why a paper was not read, and a paper already read just opens;
  the page waits while another open page reads the same paper and has **Try again now**; the old-papers loop uses a new
  next-day key (`akold2-`), so papers that failed before are tried again at once; `vercel.json` lets the app run up to
  300 s (`functions.app.py.maxDuration`).
- **Ask AI reads out the medicines written on the patient's own paper** (attached or chosen): `PAPER_RULE` (the one
  exception to `NO_MED_RULE`): every medicine as written, one line each, "Written on the paper: …" (Hindi "पर्चे पर लिखा
  है: …") with a few words on what that kind of medicine is for, then tests, results, advice and follow-up; never a new
  medicine, never a dose change. `safe_text(rx=True)` for any attached or chosen paper, so those lines pass and anything
  else that names a medicine is still replaced. Answers with a paper may be 3,500 tokens.
- Test: `tests/test_paperfix.py` (25; the harness's "EYEDROPS" answer has two paper lines and one medicine not on the
  paper, which must be removed).

## Ask AI about a prescription, the loud voice, the AI's name hidden (owner 2026-12-28) — `ak_voice.py`, `ak_visit.py`, `ak_app.py`
- Owner (Hindi, with a screenshot of the prescription page): "एक ऑप्शन आना चाहिए आस्क द एआई। और कुछ लोगों को कम
  सुनाई पड़ता है, इसलिए एआई को लाउड होना चाहिए।" The patient's prescription page has **Ask AI about this prescription**
  (`/helper?rx=<booking>`: its My reports row is picked, the question is "Please explain my prescription in simple
  words.", and the whole prescription goes to the AI as text). `/notes/<id>/read` now opens the same.
- **Loud, slow voice**: Listen under an Ask AI answer asks `POST /api/speak` (the answer + its HMAC `data-vs`, part
  number) for real speech: Gemini TTS (`MODELS`: 2.5 flash TTS, 3.1 flash TTS, 2.5 pro TTS; voice Kore; "Say slowly and
  very clearly, in a loud, warm and kind voice"), in parts of ≤420 letters cut at sentence ends, returned as WAV, played
  back to back through Web Audio with gain 2.8 and a limiter (DynamicsCompressor), so it is louder at the same phone
  volume without crackling. The phone's own voice can't go above volume 1.0, so it is only the fallback (full volume,
  rate 0.85) when the AI voice fails. The route reads only the app's own (filtered) answers; nothing is stored.
  "🔊 Loud, slow voice. Turn up your phone's volume too."
- **The AI company's name is not shown** (owner: "किसी को बताओ मत कि आस्क एआई कौन से एआई से ये सब पूछता है", then "जो
  बेस्ट एआई रहेगा उसे चूज़ कर लो, पर उसका नाम मत दिखाओ"): every "Google Gemini" on screen became "our AI service"
  (Hindi "हमारी एआई सेवा"); the Privacy page says "an outside AI service that the app uses" (honest, no name).
  The owner then asked the Privacy page to say only "your privacy stays with you": it is now headed **"Your privacy
  stays with you"** with that line first, but the one line about the outside AI service stays (India's DPDP Act notice
  and Apple's App Store rule 5.1.2(i) need apps to say when personal data goes to an outside AI); the owner was told.
- **Owners see patients' prescriptions** (owner, same evening): owners already open and print every clinic prescription
  (`/notes` "Clinic prescriptions"); a paper saved from Ask AI is now shared with the clinic's doctors like a My
  reports upload (`shared: True`; it shows on /reports/all "Patient reports" and on /manage), and Ask AI says so
  before attaching. The patient can still untick it on the report to keep it private. The
  best AI we can use is kept (it reads handwriting and Hindi best and costs nothing more). We never used ChatGPT. Our
  own AI would need a rented GPU server (₹40,000–1,00,000 a month) and would answer and read worse: not built.
- Same day: `ak_ai.unsafe()` now also replaces a sentence that gives a dose next to the patient's own medicine unless
  it is that medicine's own dose ("Take paracetamol 500 mg" when the doctor wrote 650 mg), because prescriptions now
  fill the medicine list by themselves.
- Test: `tests/test_voice.py` (43, incl. `voice_pw.js` in Chromium: the loud voice with gain and limiter, the phone's
  voice when the AI voice fails, Hindi words).

## Change a family member's details (owner 2026-12-28: "Yes", the first gap of detail audit 12; "don't do the second one") — `ak_famedit.py`, migration `20261228180000_vaccines_follow_family_name`
- /family: each member has **Change** next to Remove → `/family/<id>/edit` "Change family member": the add form filled in
  (`ak_tools.member_form(m)`: name, relation, sex, the "Other" words, date of birth; shared checks `member_row()`),
  "Their vaccine records move to the new name too. Bookings already made keep the name they were made with.",
  **Save changes** → back to My family ("Saved"). Back link "← My family" (`ak_find.SUB`).
- A new name moves the person's vaccine records (`vaccinations.person` holds the name): the migration grants patients
  `update (person)` only; the existing "vaccines: own" policy keeps it to their own rows. A name already used by another
  member, or "Me", is refused ("You already have someone with this name. Please use another name.") because two people
  with one name would mix their vaccine records. Only the patient's own members ("That person was not found.").
  Bookings and saved health checks keep the name they were made with.
- The owner said no to a Share button on the vaccine list. Test: `tests/test_famedit.py` (50, incl. `famedit_pw.js`:
  Change on a 390 px phone, Other opens its box, save, Hindi scans of My family and the change page). Also "Your family"
  (the list's heading) got Hindi. The SQL was run on a local Postgres copy first (own rows renamed, other columns and
  other patients refused, empty name refused, anon refused).

## Health check for the family, Call 108 first, body map in Hindi (improvement run 2026-12-28 2:43 AM; ideas from Ada, Symptomate, NHS 111 online) — `ak_symcheck.py`
- **/check "Who is this for?"** (`who_field`): Me (age from `profiles.birth_date`), each My family member
  (`data-age`/`data-sex` fill the boxes, `WHO_JS`), Someone else; "Checking for your child or parent? Add them to My
  family" (`/family?next=/check` comes back here: `/check` is in `ak_vcfix.BACKS`). The AI gets `who_lines()`: "Who this
  is for: the person's child" and a baby's age in months, **never a name**. The check's own options now have fixed
  values (`opt()`), so Hindi words on screen don't change what is sent.
- **Emergency first**: when the AI's urgency is Emergency now (also Hindi इमरजेंसी/आपात in `urgency_chip`), the result
  starts with `EMERGENCY` ("This may be an emergency." + Call 108), unless the typed words already showed the 108 banner.
- **Teeth go to the dentist**: `next_buttons()` uses `ak_checks.DENTAL` (tooth, gum, jaw, दाँत, मसूड़ …): Video call
  Dr. Siddharth Kapoor, Clinic visit with Dr. Siddharth Kapoor, Teeth photo check; else Dr. Anil as before. These are
  links to the existing booking forms; no booking page changed.
- **Body map in Hindi** (`parts_hi()`, `SYMPTOMS_HI`, `BODYMAP_UI`, merged into the Hindi dictionary at import): every
  part (both sides, right word forms: दायाँ घुटना, दाईं आँख, बाएँ घुटने का पिछला हिस्सा), every feeling, every line. The
  pictures are "Front view"/"Back view" (आगे से / पीछे से; "Back" was वापस). `ak_bodymap.render(url, hi)` gets the
  Hindi words when the app is in Hindi, so the feeling sent to the check is Hindi ("दर्द (बायाँ घुटना)", "तकलीफ़ (…)").
- Nothing stored: **no database change**. Test: `tests/test_symcheck.py` (65, incl. `symcheck_pw.js`: tap parts in
  English and Hindi, no English left on the Hindi body map and check, the baby fills age 0 and Female, the Hindi
  emergency card). The harness answers the health check with an "Urgency:" line (EMERG / MILD in the words).

## My health checks: saved health-check results (owner 2026-12-28: "Yes" to "Shall I add the health-check history?"; idea from Ada) — `ak_chkhist.py`, migration `20261228090000_health_check_history`
- /check has a tick box **"Save this check in My health checks (only you can see it)"**, ticked at first. Ticked, the
  result is saved after the no-blame filter (exactly what the patient saw) and the result card says "✓ Saved. Only you
  can see it. Open it in My health checks"; unticked, nothing is kept. The note under the form now says "The app keeps
  the result only when Save is ticked". Once one is saved, /check shows a "📋 My health checks" button.
- **/check/history** "My health checks" (row on My health → Something wrong?, right after Smart health check; Find
  anything words history/इतिहास …): newest first (60, then "Show older checks"), each row the problem, the time, who it
  was for (Me / the My family name and relation / Someone else) and the urgency chip; "+ New health check".
- **/check/history/<id>**: the answers (for, age, sex, how long, how bad, other symptoms, existing conditions), the
  result with `AI_NOTE`, who to see next (`ak_symcheck.next_buttons`, teeth → Dr. Siddharth), a not-printed "call 108
  first" card on an Emergency check, **🖨️ Print** (header, tabs and buttons hidden on paper), **📤 Share** (the whole
  check as text → the phone's share sheet, else WhatsApp; ends "It is not a diagnosis … call 108", the local number
  abroad) and an in-page **Delete this check** step (Yes, delete this check / No, keep it). Back link → My health checks.
- The **Report for my doctor** gets a "Health checks in the app" card: the patient's own checks ("Me" only, not a
  child's or someone else's) in the report's 30/90 days, newest 10. /export, Delete my account ("health checks" in its
  list) and /privacy ("Saved health checks are private.") include them.
- DB `health_checks`: own rows only (RLS "health checks: own"), insert only the form columns (the database stamps
  `user_id` and `created_at`), no update, at most 300 (`per_user_limit`), length checks; `delete_my_account()` deletes
  them. The name of a family member is stored for the patient only; the AI still never gets it. The SQL was run on a
  local Postgres copy first (own rows, other patient sees none, anon none, no update/backdating, 300 limit, delete account).
- Test: `tests/test_chkhist.py` (65, incl. `chkhist_pw.js`: Share sheet text, print view, the delete step, Hindi scans
  of the list, a saved check and /check). The harness fakes `health_checks` with the same rules.

## Ask before deleting, and the check-in's last 7 days (improvement run 2026-12-28 10:43 AM, detail audit 11) — `ak_daily.py`
- **"Delete this …?" asked in the page, in the app's words and in Hindi.** Delete buttons used a browser pop-up
  ("Delete this?") that stayed English for Hindi users, and the food log's and mood results' ✕ deleted at once. Now a
  form with `data-ask` carries hidden words (`A.ask(question, yes="", note="This cannot be undone.")`: `askq`, `asky`,
  `askn`), and `ASK_JS` (added by `page()` only when a page has `" data-ask>"`) opens one `<dialog>`: the question, the
  line, **Yes, delete** (or the form's own words: "Yes, remove", "Yes, stop") and **No, keep it** (focused first;
  Escape also keeps it). The words are in the page, so the Hindi dictionary translates them on load ("यह रीडिंग मिटा
  दें?", "हाँ, मिटा दें", "नहीं, रहने दें"). No script: the form is sent as before. Used on readings and sugar
  (`del_form(table, id, ask)`), medicines ("Its reminders stop too."), reports, health plans, family alerts (stop,
  remove), periods, vaccines, insurance, family members, articles (owners), food log and mood results.
  **Booking pages keep their own steps** (owner's rule): the personal visit notes on /visits (`del_form` without `ask`),
  the X-ray time cancel on /scans and "Has the patient paid?" on /manage still use the browser question.
- **Daily check-in: Last 7 days** (`week(rows)`, under the form and under today's result on /pulse; like Daylio's mood
  chart): each day's feeling (face + word), score and bar, "Not checked in" for missed days, "5 of 7 days checked in ·
  average score 62"; feeling Unwell or Sick on 3 or more of the 7 days → a gentle amber line with Smart health check and
  See a doctor (no medicine named). Day labels keep the day word in its own `<span>` for Hindi.
- No database change. Harness: `pulse_logs` fake + `/fake/pulse` to seed past days. Test: `tests/test_daily.py` (95,
  incl. `daily_pw.js`: no browser pop-up anywhere, No/Escape keep the meal, Yes deletes it, periods, the Hindi question
  and buttons, the week card in English and Hindi with no English left).

## Medical conditions on the emergency card, dental treatments, chat not for emergencies (improvement run 2026-12-29 2:43 AM) — migration `20261229090000_profile_conditions`
- **Medical conditions** (Apple Medical ID and Android emergency information list them next to allergies): Me → My
  personal details has a box after Allergies ("For example diabetes, high BP, asthma", "Long-term illnesses a doctor
  should know about in an emergency. They show on your emergency card."), saved as `profiles.conditions` (spaces
  tidied, at most 300 letters, empty = null; DB check 1–300; own-row RLS as before, no new grants). Shown on
  /emergency-card between Allergies and Medicines ("None recorded" when empty), on the report for my doctor (only when
  set), and in the AI's patient record as "Long-term medical conditions (written by the patient, not checked by a
  doctor)". `/export` includes it with the profile. The SQL was tried on a local Postgres first.
- **/clinic Teeth tile**: "Root canal, fillings, braces, implants and more" (from Dr. Siddharth's pad); **Find
  anything** finds his page for root canal, RCT, filling, cleaning, scaling, braces, implant, denture, crown, bridge,
  extraction, wisdom, gum, pyorrhoea, whitening, jaw, laser and Hindi रूट कैनाल, फिलिंग, ब्रेसेस, इम्प्लांट, नकली, मसूड़े.
- **Doctor chat**: under the patient's chat (not the doctors'): "Not for emergencies. In an emergency, call 108 at
  once." + Call 108 (`.cemerg`).
- Hindi in `ak_hisimple.PAIRS` (also "None recorded" = "कुछ नहीं लिखा", which had no Hindi). Test: `tests/test_conds.py`
  (33, incl. a Hindi scan of the card, Me, /clinic and the chat).

## How to get ready for an X-ray or ultrasound (owner 2026-12-29: "Yes", detail audit 13 ASK (i)) — `ak_scanprep.py`
- /scans: the existing "Before you come" card (not a second card) ends with **How to get ready** (`#prep`): X-ray (most
  need nothing special; no metal near the part, the clinic may give a gown; take off jewellery, watch, hair clips), then
  each ultrasound (`ROWS`): whole tummy = no food for 6 hours + full bladder; liver or gall bladder = no food for 6 hours,
  plain water is fine; lower tummy, bladder, kidneys, womb or prostate = full bladder; pregnancy first 3 months = full
  bladder, later nothing special; neck, thyroid, breast, muscles or a lump = nothing special. "Full bladder" = 4 to 5
  glasses of water (about 1 litre) 1 hour before, no urine until the scan is over. "Have diabetes? Ask your doctor before
  you stay without food." and "The clinic may tell you something different for your test. Then do what the clinic says."
  **No medicine is named** (the test runs every line through `ak_ai.safe_text`). The doctors should read the steps once.
- Under each of the patient's own upcoming times: only that test's steps (`group(kind, part, pregnancy)` reads the typed
  body part in English, Hinglish or Hindi: पेट, किडनी, गर्भ …); an ultrasound with no part shows "Not sure what to do for
  your test? See How to get ready". Link "How to get ready for your test" under the booking form; the clinic's
  "confirmed" push ends "See how to get ready in the app." Find anything: preparation, fasting, full bladder, तैयारी.
- No database change. Test: `tests/test_scanprep.py` (18, incl. a Hindi scan of /scans).

## 🧪 Write lab report (owner 2026-12-29: "लैब रिपोर्ट्स के लिए जैसे वाइट प्रिस्क्रिप्शन है ना, वैसे ये राइट लैब रिपोर्ट्स भी डाल दो उधर ही उसी बटन के साथ। 3 बटन डाल दो") — `ak_lab.py`, migration `20261229120000_clinic_lab_reports`
- /manage: on a confirmed booking, owner accounts (doctors, Dr. Anant, Chandni; not reception) have one row of buttons:
  💵 Payment received (when it shows), ✍️ Write prescription (or "Prescription sent ✓"), **🧪 Write lab report**, then
  "🧪 <title> ✓" for each report already sent (`ak_visit.staff_actions`, `ak_lab.staff_btns`; the prescription button
  moved out of `staff_extra` into this row). Clinic lab reports are left out of "📎 Shared with the doctors".
- `/labs/<booking>/write` (owners): kind (Blood test, Urine test = other + "Urine test", X-ray, Ultrasound, ECG, Other +
  typed name), name of the report (empty = the kind), date of the test (not in the future), a results table (Test,
  Result, Unit, Normal range; 8 rows, "+ Add a row" up to 30; a result needs the test's name), "What the report says"
  (X-ray/ultrasound findings), note for the patient, the lab's paper as a photo or PDF (optional, to `reports/clinic/`).
  **📤 Send lab report to the patient** → RPC `clinic_lab_put` → the report is in the patient's My reports at once
  (shared with the clinic's doctors, `read_at` set so the AI never re-reads the photo), push "🧪 Your lab report is
  ready" → `/reports/<id>`. `?id=<report>` changes one already sent (same report; a new file replaces the old one).
- The patient's `/reports/<id>` is the clinic's sheet (`sheet_html`: Kapoor Clinic, "Lab report", patient, date, test,
  LAB-000123, the table, what the report says, the clinic's note, "Ask your doctor what these results mean for you … call
  108", the clinic's address, "This lab report copy is not valid for medico-legal purposes." like the prescriptions),
  🖨️ Print, 📤 Share PDF, the lab's paper, **Ask AI about this report** (the AI gets the clinic's typed results,
  `ai_text`). No change form, no delete. My reports shows "From the clinic". Owners see "Change this lab report" and who
  typed it ("Only the clinic sees this").
- DB: `reports.lab_booking`, `lab_data` (checked by `lab_data_ok`: results ≤ 30 with name/result/unit/range, findings ≤
  3000, note ≤ 1000), `lab_by`, `lab_writer`. `clinic_lab_put` (SECURITY DEFINER, `is_owner()`, a confirmed booking,
  file path `clinic/<24 hex>.<ext>`, anon revoked) sets `ak.labput`; `reports_rx_insert` refuses lab columns otherwise and
  `reports_guard` refuses any change to what the clinic sent (the patient may still untick sharing). Storage: owners put
  and delete files in `reports/clinic/`; the patient whose report points at a file, and owners, can open it. The SQL was
  run on a local Postgres copy first (owner sends and changes; patient, reception, anon refused; patient can't fake or
  change a clinic report; other patients see nothing; file rules).
- Not yet: a lab report on an X-ray/ultrasound time (`scan_bookings`) — only doctor bookings for now.
- Test: `tests/test_lab.py` (46, incl. a Hindi scan of the sheet, the writer and My reports).

## Sign-up and password emails easy to follow (improvement run 2026-12-29 10:43 AM, detail audit 14) — `ak_signin.py`
- **Email links** (`LINK_JS`, a global in `ak_app.py` that `ak_signin` replaces; on every page): the sign-up
  confirmation link (Supabase sends the patient back to `/#access_token=…&type=signup`) now opens `/login?confirmed=1`
  "✓ Your email is confirmed. Sign in to start." with the email filled in (read from the link in the browser, kept in
  `sessionStorage` `akem` only) and the sign-in codes gone from the address bar; before, it opened the front page with
  no message. An expired or used link (`#error_code=…`) opens `/login?link=expired`: "This email link has expired or
  was already used." + "Already confirmed your email? Then just sign in below." + Send the confirmation link again /
  Forgot password? Get a new link (on `/reset` the page's own "Get a new link" stays). A reset link still opens /reset.
- **Send the link again** (GOV.UK pattern): on the check-email page after sign-up, under the "Please confirm your
  email first" error on sign-in (with the typed email), and at `/signup/resend` (Supabase `/auth/v1/resend`, type
  signup). Asking again too soon (Supabase 429) says `SLOW` "We sent one a moment ago. Please wait a minute …".
- **Forgot password** now shows a page that stays (`sent_page`, `#reset-sent`): "Check your email · If this email has
  an account, we sent a link … to: <address>" (never says whether the account exists), "Open the link on this phone
  soon …", Back to sign in, **Send it again**, "Is this address wrong? Type it again". Before, a 3.5-second message.
  The email typed on sign-in is filled in on /forgot (`EMAIL_JS`, sessionStorage). /reset ends on `/login?pw=changed`
  or `/login?pw=same` (banners that stay, not toasts).
- **The place typed at sign-up is kept** (it was asked again on /my-place after the first sign-in, because "Confirm
  email" gives no session at sign-up): sign-up sends it in the account's `user_metadata.place`; the first sign-in
  (`keep_place`) saves it to `profiles` only when the profile has no country yet, sets the `akcc` cookie, and then
  always removes it from `user_metadata` (PUT /auth/v1/user `{"data":{"place":null}}`). A place that fails
  `ak_place.read_place` is not saved (asked on /my-place as before). **No database change.**
- Sign-up shows "See how we keep your data private: Privacy policy · Terms" under the button.
- Hindi: 21 pairs in `ak_signin.HI_PAIRS`. Harness: unconfirmed@example.com (not confirmed), newbie@example.com /
  secret1 (= tok-n1 with a place in its sign-up record), slow@example.com (429), `/fake/signin`.
- Test: `tests/test_signin.py` (58, incl. `signin_pw.js`: the confirm and expired links in Chromium, the sent page
  still there after 4 s, the email carried to /forgot, and a Hindi scan).

## Change my password, Help in groups (improvement run 2026-12-29 6:43 PM, detail audit 15) — `ak_account.py`
- **Me → Settings → Change my password** (`/account/password`; NHS App and MyChart have it, we only had Forgot
  password): current password + new password (6 characters, one "Show passwords" tick for both, the account email
  hidden for password managers). The current password is checked by one background sign-in (`check_current`, password
  grant), which is ended at once (`/auth/v1/logout?scope=local` with that check's own token); then PUT /auth/v1/user
  with the patient's OWN session token, so they stay signed in (and an owner's fingerprint-lock session is kept).
  Wrong current / too short / same password: plain messages in the page (`WRONG`, `PW_NEEDS`, `SAME`). Success →
  `/account/password?done=1`, a page that stays: "Your password is changed." + Back to Me. "Forgot your current
  password?" → Email me a link (POSTs the account's email to /forgot → ak_signin's Check your email page). Back link
  "← Me" (`ak_find.ME_PATHS`), lock icon in the header, search words password/पासवर्ड.
- **Help**: 17 questions in 5 groups (`GROUPS`: Getting started, Doctors and bookings, Medicines and reminders, Your
  records, account and privacy, Emergency), each with a button to the place it talks about (`PLACE`; `A.HELP_ITEMS`
  draws them). 11 new questions (`NEW_FAQ`): confirmation email not received, bigger words, language, booking for a
  child or parent, change or cancel a booking, getting ready for a video call, the doctor chat, reminders that don't
  come, where prescriptions and lab reports are, change password, download data or delete account. The booking
  answers only describe what the app already does (no booking page changed). "Is my health data private?" now says
  the clinic's doctors see a report only when its share tick is on (it said reports are seen only by the patient).
  Find anything lists every help question while typing (`ak_find.extras`).
- Hindi: 47 pairs in `ak_account.HI_PAIRS` (existing words reused: अक्षरों का आकार, दिन या समय बदलें, मेरी रिपोर्टें …).
  No database change. Harness: patient@example.com / oldpass1 (the password check), `/auth/v1/logout`, `pwputs` /
  `pwchecks` / `logouts` in `/fake/signin`.
- Test: `tests/test_account.py` (54, incl. a Hindi scan of /help, the change page and the done page, every help
  button opening its page, and Show passwords in Chromium).

## 🔔 My notifications (improvement run 2026-12-30 2:43 AM, detail audit 16) — `ak_notif.py`, migration `20261230090000_notifications_inbox`
- Before, a message the app sent ("🧪 Your lab report is ready", "❌ Your booking was cancelled", "📝 Dr. … sent your
  prescription" …) lived only on the phone's lock screen: swiped away, it was gone; a phone that never shows them
  (iPhone without the Home Screen app, notifications off, battery saver) never saw it at all.
- Now `ak_calls.push_to` first calls `ak_calls.KEEP` (= `ak_notif.keep`), which keeps a copy through RPC `notif_add`
  (server secret) **even when no phone receives the push**. Kept: messages to a patient's user id, and family
  missed-dose alerts (email + `"keep": True` in `ak_more.send_missed`). Not kept: `t` dose (medicine alarms; Today is
  on /meds), call/stop/ring, fb, test messages, anything to "owners" or to an owner's email (doctor chats). A message
  with the same tag replaces the older one and is unread again (like the phone). Kept 60 days, newest 200. Links must
  start with one "/" (anything else becomes "/"). A copy that can't be kept never stops the push.
- `/notifications` "My notifications" (Me → My account, after My bookings; back link "← Me"; search words bell,
  inbox, नोटिफ़िकेशन …): newest first, unread bold with "New", time on the patient's clock (`A.fmt_dt`), "N new",
  **Mark all as read**, **Remove all** (asked in the page, `A.ask`), empty state, "About these messages" (60 days, even
  if the phone did not show them; medicine reminders are on My medicines; Turn on reminders → /account#rem-card).
  Tapping one (`/notifications/<id>`) marks it read and opens its page; another patient's id → "That notification was
  not found."
- **Bell 🔔 in the header** of every signed-in page (`A.FIND_BTN` wrapped: bell, then 🔍; Home has the bell only), with
  a small gold count of unread ones loaded after the page (`BELL_JS` appended to `A.REMIND_JS` → `GET /api/notifs/new`,
  remembered 60 s in sessionStorage `aknn`; the list page sets it, a tap clears it), so pages are not slower. Fits a
  360 px phone in English and Hindi. **Not on owner accounts** (`for_me()`: `g.user`, or on public pages the sign-in
  cookie's email, no network): their messages go to "owners" and are not kept, so their bell would always be empty
  (keeping the clinic's own messages belongs to audit 18). The header got room for it: on phones ≤400 px the round
  buttons are 34 px and the gaps 6 px, and a long AI-translated app name (Malayalam, Russian …) shortens with "…"
  instead of pushing the bar off the screen (the crawl found this); "AK Healthcare" / "एके हेल्थकेयर" stay whole.
- DB `notifications` (user_id, tag unique per user, kind, title, body, url, created_at, read_at): RLS own rows; patients
  may select, delete and update only `read_at`; no insert (only `notif_add`, SECURITY DEFINER, anon/auth execute with
  the secret, like `push_targets`). `delete_my_account()` = the 28 Dec version + one line for notifications (checked
  against the live function first). /export includes them; Delete my account lists "The messages kept in My
  notifications"; Privacy: "Notifications are kept for you." The SQL was run on a local Postgres copy first (secret,
  email lookup, bad link, unknown user, other patient, mark/remove own only, no insert, 60 days/200, delete account).
- Hindi: `ak_notif.HI_PAIRS` (page, bell, buttons, privacy line, and the fixed message titles such as "🧪 Your lab
  report is ready"). **A message's own changing words (names, medicines, times) stay English for Hindi users** (pushes
  are made in English; storing the patient's language would need a column): next step.
- Harness: `_rec_push` also calls `C.KEEP`; fake table `notifications` and RPC `notif_add` with the same rules.
- Test: `tests/test_notif.py` (57, incl. `notif_pw.js` in Chromium at 360 px: the count on Home and /meds, header fits
  in English and Hindi, tap → page opens and the count goes down; and a Hindi scan).

## Hindi on every screen (improvement run 2026-12-30 10:43 AM, detail audit 17) — `ak_hindi.py`
- A Playwright scan opened all 606 screens in Hindi (visitor, two patients, a doctor, reception, an owner) and listed the
  text still in English. Fixed for patients (not the booking pages, not the clinic's own tools):
  - **Whole pages**: /refunds and /delivery had no Hindi at all; the /privacy line before the Feedback link.
  - **Report page** (/reports/<id>): "Patient:", "No file added yet.", "No note from a doctor yet.", Change this report,
    Date of the report, My notes, Replace the file, Ask AI a question about it, Delete report. The header's date said
    "2026-11-20"; it now says "Fri 20 Nov 2026" (`ak_visit.date_word`), each part in its own `<span>`; "From <doctor>"
    became "Doctor: <doctor>".
  - Doctor chat's two empty-state lines, the alarm screen's "Open my medicines", the six "That page is only for …"
    messages a patient sees on a clinic-only page.
  - **Typing hints** (placeholders on vaccines, family alerts, food, insurance) and **screen-reader labels** (Home's
    search results, Ask AI's Remove the file, water glasses, walking minutes).
  - **Day names** on /sleep and /move ("Mon 28" → `<span>Mon</span> 28`, so "सोम 28").
  - **The tab name** (browser tab, app switcher, the first thing a screen reader reads): `LG_JS` now translates
    `document.title` part by part ("मेरी दवाएँ · एके हेल्थकेयर"). /share's tab says "एके हेल्थकेयर शेयर करें" (`FIX`).
  - **Country names** (sign-up, Where I live, the /abroad emergency-number table): `LG_JS` takes them from the phone
    itself (`Intl.DisplayNames`, any language: नेपाल, रूस, संयुक्त अरब अमीरात), for `<select name=country>` options
    (value = ISO code) and any element with `data-cc`. **State names stay English on purpose**: their `<option>` has no
    value, so a Hindi word would change what the form sends (`ak_place` checks the English name); the test checks this.
  - **Messages that leave the app**: the /share message (and its WhatsApp link) is Hindi when the app is in Hindi;
    a saved health check's 📤 Share text has Hindi labels and values (`ak_chkhist.share_text(r, hi=None)`, follows the
    app's language; what was typed and the AI's result stay as saved). `ak_hindi.tr(text)` = the app's own Hindi for one
    line, for server-made text like this.
- Left as written: names, emails, places, brand names (UPI, WHO, Cashfree, Star Health …), units, language names, the
  clinic's own tools (journey 18). **ASK**: the Delivery page's "Your booking is confirmed as soon as your online payment
  goes through" is out of date (clinic visits are cash, video calls are confirmed by the reception), so it got no Hindi
  and waits for the owner; booking pages (/scans "For example: chest, knee, tummy", /telehealth's "Choose the doctor"
  label, the booking and scan WhatsApp share texts, the browser pop-ups on /scans and /manage) need the owner's yes.
- No database change. Test: `tests/test_hindi17.py` (28, incl. `hindi17_pw.js`: 19 pages in Hindi with no English
  text, hint, label or tab name left; country names in Hindi and still English in English; Where I live still saves in
  Hindi). `test_world` now looks for `<td data-cc="US">`.

## 📋 Copy the last prescription (improvement run 2026-12-30 6:43 PM, detail audit 18) — `ak_rxcopy.py`
- Ideas from Cliniko (copy previous note), Jane (duplicate a chart entry), Klin and MediRecords (re-prescribe). A
  returning BP, sugar or thyroid patient often gets the same medicines again, and the doctor typed every line again.
- In the prescription writer (/notes/<booking>/write), on a NEW prescription only, a dashed card **"📋 Same as last
  time?"**: the same doctor's last prescription for the same person (date, diagnosis, how many medicines, their names)
  and **📋 Copy the last prescription** (`?copy=<booking>`, `?frame=1&copy=` inside the video call). The same person =
  the booking's patient name without the "(7 years, child)" part (`person()`), so a child's prescription is never
  offered for the parent, and the child's next booking gets the child's own last one.
- Copied (`copied()`): diagnosis, medicines (name, generic, dose, days, times, food, note), tests, advice, after-care
  steps, and from the details only sex, height and allergy, plus the age when the last one is under 6 months old. **Not
  copied**: readings (BP, pulse, temperature, SpO₂, sugar, weight), the complaint (today's, from the pre-visit form), the
  follow-up date. A green line says "Copied from the last prescription (date) · Check every medicine, dose and number of
  days before you send it" + **Start empty instead**. Nothing goes to the patient until the doctor taps Send.
- Not on a prescription already sent (it would overwrite it); `?copy=` of another doctor's, another person's or an
  unknown one is ignored. An owner who is not a doctor (writing in the booked doctor's name) gets that doctor's last one.
- The folded list is now "Earlier prescriptions for this patient" (was "Earlier notes …") and names the person when
  it is someone else on the same account. Owners' back links: Clinic prescriptions (/notes) and Patient reports
  (/reports/all) go back to Home (they said Me and My health; `ak_find.OWNER_HOME`).
- Hindi for the clinic's own screens the audit's Hindi scan found in English: recordings ("Video calls and recordings",
  storage line, "No video calls yet."), chats ("No messages yet"), Patient reports' intro, the doctor-profile form's 4
  hints, "Age / Sex" on the prescription, the QR code's label. The Bookings list's English lines wait (bookings rule).
- Only reads `visit_notes` and `bookings`: **no database change**. Test: `tests/test_rxcopy.py` (62, incl. a Hindi scan
  of the writer before and after copying, recordings, chats, patient reports and the doctor-profile form).

## Front page: where, when, registered (improvement run 2026-12-31 2:43 AM, detail audit 19) — `ak_public.py`
- The front page's "At Kapoor Clinic" section has **How to get there** (`find_card()`, `#findus`) after the four tiles:
  the clinic's name and address, `ak_slots.TIMES_LINE` (the booking days and times, "Closed on Sunday", the same line as
  /clinic and the doctor pages) and **Registered clinic RMEE2108430**. It shows booking times, not opening hours: the
  dental pad's visiting hours (9–3, 5–8) differ, so "open now" is not shown until the owner confirms the clinic's hours.
- The footer of every page links **Our doctors** (/doctors) and **Our clinic** (/clinic) after About us (`A.FOOT_LINKS`).
- Out-of-date lines fixed: the front page's "Patients outside India" now says the international video call is with
  Dr. Anil Kapoor or Dr. Siddharth Kapoor (both since 13 Dec); /about's "What you can do" says "book clinic visits and video
  calls with our doctors" (it said "book and pay ... online"; /about was in the owner's 15 Dec list of pages to reword).
- Hindi: "What is AK Healthcare?" = "एके हेल्थकेयर क्या है?" (`ak_front.FRONT_HI`); the Terms payment line's page names
  are Hindi (प्राइसिंग पेज, रिफ़ंड और कैंसिलेशन पॉलिसी, फ़ीडबैक पेज; `ak_paylater.HI_PAIRS`).
- Left for the owner (payments and policy pages, see audit 19): /delivery, /abroad, /privacy and /refunds still describe
  paying online in the app (Cashfree); patients abroad can't pay an Indian UPI QR code.
- No database change. Test: `tests/test_public.py` (27, incl. a Hindi scan of /, /about, /terms and /clinic);
  `test_world` allows the registration number on the Hindi front page.

## Link previews and the doctor page (improvement run 2026-12-31 10:43 AM, detail audit 20) — `ak_public.py`
- **Link previews** (Open Graph): `A.HEAD_META` (a hook in `page()`, default = the old one-line description) is
  `ak_public.head_meta()`. The front page, /doctors, /clinic and /doctors/anil|sid get their own description, og:title,
  og:description, og:image, og:url, a `summary` card and a canonical address on https://akhealthcare.site (`PREVIEWS`;
  doctor pages from `_doctor()`): a doctor's page uses the doctor's photo (`ak_doctors.photo`, 480×480) and the real
  qualifications from `doctor_profiles` ("Dr. Anil Kapoor, MBBS, MD (Medicine), Lucknow. Video call or clinic visit at
  Kapoor Clinic, Palia Kalan. See free times and book in the AK Healthcare app."; the role word when empty), the others
  the app icon. So "Share this doctor", "Share the clinic" and links sent on WhatsApp show the doctor's photo and a
  line (WhatsApp makes the preview on the sender's phone, so Vercel's bot check doesn't matter). Every other page keeps
  only the plain description: nothing private ever goes into a preview, and no phone number.
- The doctor page's "what you get" line said "The doctor's notes and medicines" (renamed to prescription on 21 Dec):
  now **"Your prescription in the app · Its medicines go into My medicines by themselves, with a reminder for each
  dose."** (true since 28 Dec: `visit_notes_to_app` adds them, "For <name>" for a family member). Hindi in
  `ak_public.HI_PAIRS`.
- No database change. Test: `tests/test_public.py` (now 59: previews on 5 pages, none on /about, /meds, a booking,
  404 and the edit page; real qualifications; the new line; Hindi scan of the doctor pages).

## Detail audits (owner 2026-12-20: compare EVERY small thing with the world's best health apps)
Each improvement run takes the next journey not yet done, walks every screen in the fake backend tapping every button,
and compares each small detail with 3–5 of the best apps. Mark each detail: have it / fixed (date) / ASK (needs the
owner; booking and appointment changes always need the owner's yes first). Journeys, in order:
1. Changing or cancelling a booking — **done 2026-12-20 (Zocdoc, NHS App, Doctolib, MyChart, HotDoc)**:
   - **All 4 below: the owner said yes ("आप ऐड कर दो।") and they were fixed 2026-12-20** (see "Changing or cancelling
     a booking" above):
   - Fixed: a patient cancels or moves a booking → the clinic gets no push (only "I can't come" does); the clinic cancels
     or moves one on /manage → the patient gets no push. Sources: Zocdoc (email after every change), Practo's clinic
     tool (SMS to patient and doctor on reschedule/cancel), HotDoc (slot re-opens and practice sees it).
   - Fixed: "Change date or time" and "Cancel booking" still show on a confirmed booking whose time has passed (Zocdoc and
     the NHS App block changes once the appointment time arrives).
   - Fixed: the cancel question is a browser pop-up ("Cancel this booking?"), English only even in Hindi, and says nothing
     about money. Now: an in-page step with the refund rule for this booking (paid: full refund 24 h+
     before, none later; nothing paid: nothing taken), an optional reason (NHS App Wales/hospital) and "Yes, cancel".
   - Fixed: a cancelled booking's page has no "Book a new time" button (only Back to visits).
   - Have: add to calendar, directions, share on WhatsApp, "Will you come?" 2 days before (like Zocdoc's 48-hour
     confirm), day-before and hour-before reminders, pre-visit form, reports and photo before the visit, receipt.
2. Booking a clinic visit — **done 2026-12-21 (Zocdoc, NHS App, Doctolib, Practo, HotDoc)**:
   - Have: confirmed at once ("Your appointment is confirmed. Pay in cash at the clinic reception."), owners' push
     "📅 New clinic visit … Will pay ₹… in cash at reception", booking page with tiles, steps, address, "Starts in …",
     add to calendar, directions, send on WhatsApp, "Will you come?", pre-visit form, reports and photo, change/cancel
     with the refund rule, day-before and hour-before reminders, "I have arrived", receipt.
   - **A1–A4: the owner said yes ("Make all four booking changes") and they were fixed 2026-12-21** (see "Check your
     booking" below):
   - Fixed A1: no "Check your booking" step: one tap booked and confirmed (Zocdoc "Review and book", NHS App "Check your
     appointment details", Doctolib show doctor, day, time, place and price first, then "Confirm").
   - Fixed A2: three names for one thing: the list said "Appointment with Dr. …", the doctor card "Clinic visit", the
     booking page "At the clinic". Now "Clinic visit" everywhere.
   - Fixed A3: the owners' "New clinic visit" push opened /manage#m-confirm, which said "None." (the visit is already
     confirmed); it now opens #m-upcoming.
   - Fixed A4: "Please come 10 minutes early. Bring your old prescriptions and reports." on the booking page (Practo, HotDoc).
   - Owner action: no clinic phone/WhatsApp number is saved (Clinic settings), so patients can't call the clinic about
     a clinic visit; Zocdoc, Practo, HotDoc and the NHS App all show the practice's number.
3. Booking, paying for and joining a video call — **done 2026-12-21 10:43 run (NHS Near Me, Zocdoc, Doxy.me, Oladoc,
   Marham, Teladoc)**; walked as tok-p2: /telehealth → Book → call card → I have called → online payment (QR on
   WhatsApp) → I have paid → wait card → reception's "Payment received" on /manage → confirmed page → call day →
   Home → /call/<id> → /call-test:
   - Have: fee and next free time on the doctor choice, call-to-confirm card, payment card with steps, wait card, one-tap
     reception confirm, "Starts in …", Get-ready checklist, recording notice on the call screen, receipt, add to
     calendar, test link, Emergency 112 note.
   - Fixed 2026-12-21: /call-test only showed the camera picture and a microphone bar. NHS Near Me's test call checks
     camera, microphone, speakers and connection and says what to do when one fails. Now camera, microphone, sound and
     internet, each with steps to fix it (see "Test before your video call" above).
   - **(a)–(f): the owner said yes ("Make all six video call booking fixes") and they were fixed 2026-12-21** (see
     "Six video-call booking fixes" above):
   - Fixed (a): /telehealth's "My video calls" rows showed date, time, fee and status but not the doctor's name (both
     doctors do video calls now).
   - Fixed (b): the /telehealth page header said "Video call with Dr. Anil Kapoor" before any choice, and the chosen
     Dr. Siddharth was lost after adding a family member.
   - Fixed (c): on the call day "📹 Start video call" sat low on the booking page (inside the confirmed card), not next to
     "Starts in …" at the top; on Home the upcoming card came after Health alerts. Zocdoc, Doxy.me and Near Me put
     "Join" first.
   - Fixed (d): the progress steps went from 5 (Booked, Called, Paid, Confirmed, Video call) to 4 after confirming;
     "Called" disappeared.
   - Fixed (e): "Add to calendar" showed on a video booking that was not confirmed yet.
   - Fixed (f): the call screen /call/<id> showed no picture of yourself before "Call Dr. …"; Near Me shows your own
     video in the waiting area.
4. Booking page before and after a visit: **walked 22 Dec 2:43 AM run (Kaiser Permanente/MyChart, HSE Health App,
   HealthHub SG, Zocdoc)**; tok-p1's bookings 1–6 in the fake backend + a prescription written for past booking 5. Nothing
   built in this run: the owner had said Stop to the 108 change and its going live, so no code was changed or deployed.
   - Have: before: tiles, "Starts in …", steps, directions, WhatsApp share, calendar, "Will you come?", "I have arrived",
     pre-visit form, reports and photo, change/cancel with the refund rule, Get-ready list for video calls. After: Past chip,
     receipt, Book again, chat with the doctor, prescription card (diagnosis + follow-up date) → Open prescription (Print,
     Share, Book the follow-up), rating box; change/cancel hidden once the time has passed.
   - To fix (part of the owner's approved "Doctor's prescription" rename): the empty card on a finished visit still says
     "Doctor's notes … they appear here and on the Doctor's notes page" (`ak_visit.py` around line 192, Hindi in
     `ak_home.py` line 569).
   - To fix (Hindi gap): "Follow-up" (`<span>Follow-up</span>` on the prescription card and in the sheet) has no Hindi pair.
   - ASK (c): a past visit is still headed "Your clinic visit is confirmed" (chip says Past). Kaiser/MyChart and the HSE
     app say the visit happened ("Past appointment" / "Your visit on …").
   - ASK (d): after a visit, show the prescription card first (right under the summary). Kaiser and MyChart put the
     After Visit Summary first in a past appointment; ours is below "confirmed" and the chat button.
   - ASK (e): the prescription card on the booking page shows the follow-up date but no "Book the follow-up" button
     (only /notes/<id> has it). MyChart and Zocdoc offer "Schedule follow-up" right on the past visit.
   - ASK (f): an older unconfirmed clinic visit (cash) shows steps "Booked, Paid, Confirmed, Visit" and "Add to calendar";
     a cash visit's steps are Booked → Confirmed → Visit → Paid elsewhere.
5. Home: **walked 22 Dec 10:43 AM run (NHS App 4.58 new home screen, Kaiser "Health Feed", HealthHub SG "needing your
   attention", Samsung Health 2026 home)** as tok-p1 (patient), tok-p2 (new patient), tok-o1 (doctor), tok-s1 (reception),
   in English and Hindi (Hindi scan clean: only names and site names stay English). No build (Stop still holds).
   - Have: greeting + Emergency, Find anything with live results, the next appointment with one action (call day: above
     the alerts), Health alerts with Ask AI / Talk to the doctor, four big buttons, chats/checks only when there are some;
     clinic list in three labelled groups with count chips; one clear card per thing (like NHS App's "most-used areas").
   - Small fix (later, not bookings): an owner who logs their own readings sees "Talk to Dr. Anil" under their alerts,
     also when they are Dr. Anil (`ak_ai.alerts` buttons).
   - ASK (g): the doctors' Home has no "today at the clinic" line. The Bookings list chip counts only video calls waiting
     for "Payment received"; today's clinic visits, who has arrived and unconfirmed clinic visits are only on /manage.
     HealthHub's "needing your attention", Kaiser's Health Feed and Teladoc's "Patient waiting" put that first.
   - ASK (h): a new prescription has no place on the patient's Home (it is in My records and on the booking page); the
     NHS App's new home shows prescriptions among the most-used areas. Would need the owner's OK (Home rule).
6. Medicines, reminders and the alarm: **walked 22 Dec 6:43 PM run (Apple Health Medications, Medisafe, MyTherapy,
   Tata 1mg)**: empty /meds, the add form and its errors, Today, tick and untick, All medicines (pause, change, delete),
   reminders card, alarm card, calendar card, family alerts, doses left.
   - Have: reminder at the dose time + "did you take it?" 30 minutes later (Apple's follow-up is also 30 min), ✓ Taken
     in the notification, full-screen alarm with the patient's name and a siren (like Apple's Critical Alerts; iPhone web
     apps can't), test notification, phone-calendar backup, AM/PM picker with quick picks, doses left + "running low"
     push, family alerts (Medisafe's Medfriend), interaction alerts, Medisafe-style empty state, prescription → "Add these
     medicines to my reminders".
   - Fixed 22 Dec (`ak_medtoday.py`): no count of today's doses on /meds (Home had it; Apple/Medisafe/MyTherapy show
     progress first) → "1 of 3 doses taken today" + bar + "✓ All of today's doses are ticked."; a ticked dose didn't say
     when (Apple logs the time) → "✓ Taken · 8:05 AM"; a dose whose time had passed looked the same as a later one
     (Medisafe/MyTherapy mark it) → amber "Not ticked yet"; a medicine taken only when needed (inhaler) could not be added
     by hand (Apple "As needed"; the prescription could already add one) → tick box "Only when needed (no fixed time)".
     The All medicines line keeps "only when needed"/times in its own span (Hindi).
   - Next (small, not bookings): "Delete" asks with an English-only browser pop-up ("Delete this?") on every list, even in
     Hindi (`del_form`; the booking cancel pop-up was replaced on 20 Dec); no history of earlier days on /meds (Apple's log,
     Medisafe's calendar; the report for my doctor has 14 days); no "Skip" with a reason (Apple, MyTherapy; needs a new
     column); no "Snooze 10 minutes" in the reminder (Medisafe).
7. Readings and sugar: **walked 23 Dec 2:43 AM run (BeatO, OMRON connect, Glucose Buddy, mySugr)**: /vitals and /sugar
   as tok-p1. No build: the owner had said Stop (twice) to the 108 work just before this run.
   - Have: a tile per reading with the latest value, a High/Low chip and a small line of earlier values; "Tap to add"
     tiles for empty kinds; add by hand with date and time; newest 5, older folded; Bluetooth BP, heart-rate and sugar
     meters; estimated HbA1c (mySugr); health alerts on Home; printable report for my doctor (OMRON and Glucose Buddy
     share a report); colour meaning chips.
   - Next (small, not bookings): a sugar reading can't say "before food / after food / at bedtime" (BeatO, Glucose Buddy,
     mySugr; our own range note says it depends on fasting or eating; needs a new column); no note on a reading (BeatO);
     /sugar has no chart and /vitals only tiny lines (OMRON's colour graphs, Glucose Buddy's week and month view); the
     readings tile says "Glucose" while the rest of the app says "sugar"; "Delete" is the English-only browser pop-up.
8. Reports, records, emergency card, report for my doctor, download my data: **walked 23 Dec 10:43 AM run (Australia's
   1800MEDICARE / My Health Record, Android Health Connect medical records, DRiefcase, Apple Medical ID)** as tok-p1:
   /health/records, /reports, /emergency-card, /report, /notes, /export. No build: the owner's Stop still held.
   - Have: My records in 3 labelled parts; add a report by photo or file with type, date, doctor, drawing and notes;
     "Let my doctors see this report" tick; emergency card (name, blood group, age, allergies, medicines, emergency
     contact, Call, print, lock-screen tip); report for my doctor (30/90 days, print or PDF, averages, HbA1c, medicines);
     prescriptions list; download my data.
   - Next (small, not bookings): the report list shows its date as "2026-11-20" (ak_app.py `rcard`, around line 2383),
     not "20 Nov 2026" like the rest of the app; "Download my data" gives only a JSON file a patient can't read (Glucose
     Buddy gives CSV, MyChart a readable copy); sharing a report has no end date (DRiefcase lets you share until a
     chosen date); "Glucose" naming on the report.
   - Fixed 29 Dec (`profiles.conditions`): the emergency card had no "medical conditions" (Apple Medical ID, Android
     emergency information) → a Medical conditions box on Me → My personal details, shown on the card, the report for
     my doctor and in the AI's record (see "Medical conditions on the emergency card" below).
9. Doctor chat and doctor checks: **walked 23 Dec 6:43 PM run (Spruce Health, MyChart messages at Johns Hopkins /
   UC Davis / Premier Health, Lybrate, HealthTap)** as tok-p1 (/chat, /chat/d/anil, /chat/d/sid, /checks) and tok-o1
   (/chat). No build: the owner's Stop still held.
   - Have: chat only with the booked doctor, after a paid visit, 7 days to send (Lybrate and HealthTap also tie chat to
     a consult), typed and voice messages, unread counts, read-only view for the other owners ("Every owner account
     can read these chats. Only the doctor the patient wrote to can answer."), a clear closed note ("You could send
     messages for 7 days … book another appointment"), doctor checks of AI answers with "up to 3 waiting" and an
     emergency line, teeth photo check.
   - Fixed 29 Dec: the chat page had no emergency line (MyChart and every clinic guide say messages are never for
     emergencies) → under the patient's chat: "Not for emergencies. In an emergency, call 108 at once." + Call 108
     (`ak_chat.conv_html`, patients only; abroad the local number via WORLD_JS).
   - Next (small, not bookings): a patient can't send a photo in the chat (Spruce, MyChart and Lybrate allow photos or
     files; needs a storage folder rule).
   - ASK: no "when will the doctor reply" line (MyChart clinics promise 1–3 working days; Spruce sends an automatic
     "we reply within …" message, also after hours). The doctors must choose the promise, e.g. "within 1 day".
10. Ask AI, health check, body map, teeth check: **walked 28 Dec 2:43 AM run (Ada, Symptomate/Infermedica, NHS 111
   online, ChatGPT Health (Jan 2026), Ubie, teeth apps Scan My Teeth / MouthCAM / Brushmo)** as tok-p1 in English and
   Hindi: /ai-agree, /helper (ask, answer, Listen, next steps, doctor check), /health/unwell, /check (form, result),
   /bodymap (front, back, head, every part), /teeth, /checks, /insights.
   - Have: one-time AI agreement, answers that use the patient's record (untick for privacy), voice questions in many
     languages, Listen, next-step buttons, "Get this answer checked by a real doctor" (free), urgency chip on the health
     check (Symptomate has 5 levels, we have 4), Call 108 banner for urgent words, stricter rule for children, pregnancy
     and over 65, body map with 77 parts and a chest-pain warning, teeth photo check with photo tips and "send to
     Dr. Siddharth" (like MouthCAM), the no-blame medicine filter everywhere.
   - Fixed 28 Dec (`ak_symcheck.py`): the body map was English for Hindi users (77 part names, 49 feelings, every line;
     the back picture was called "वापस", the word for going back) → all Hindi, and the feeling sent to the check is
     Hindi ("दर्द (बायाँ घुटना)"); the check had no "Who is this for?" (Ada: assessments for family members; Symptomate:
     a mode for parents and carers) → me / a family member / someone else, fills age and sex, the AI gets "the person's
     child" and a baby's age in months, never a name; an "Emergency now" result showed no Call 108 button unless the
     typed words sounded urgent (NHS 111 online puts "call 999 now" first) → the Call 108 card comes first; a tooth
     problem pointed to Dr. Anil → Dr. Siddharth (video, clinic visit) and the teeth photo check; in Hindi the sex and
     "how long" choices sent the Hindi words (the options had no value) → fixed values; the age starts filled from the
     date of birth.
   - Fixed 28 Dec (owner said yes, `ak_chkhist.py`): health-check results were not kept (Ada keeps assessment history
     and a report to share with the doctor) → "My health checks" with Print, Share and delete.
   - Next (small, not bookings): no "Ask the doctor to check" under a health-check result (Ask AI has it); Ask AI's
     "Try asking" chips are fixed (ChatGPT Health suggests questions next to the person's latest data, e.g. "What does
     my BP 150/95 mean?"); the health check, body map and teeth check are only under My health → Something wrong?, not
     on the Ask AI tab; an Ask AI conversation is gone after leaving the page (ChatGPT Health keeps past conversations).
11. Daily trackers: **walked 28 Dec 10:43 AM run (Clue, WaterMinder, Daylio, Sleep Cycle, Apple Health)** as tok-p1
   and tok-p2 (empty) in English and Hindi: /health/daily, /health/body, /water, /food, /sleep, /move, /breathe,
   /cycle, /mind, /pulse; tapped + glass, add and delete a meal, save a period and delete it, delete a reading in Hindi.
   - Have: water glasses with a goal bar and 7 days, food log by meal with "Not written yet" and a healthy plate,
     sleep hours + how it felt + 7-night average and "tell your doctor if", walking minutes with +10/+30 and WHO 150 a
     week, calm breathing ball, periods with a cycle ring, next period and own average (Clue-like), PHQ-9/GAD-7 with
     Tele-MANAS, daily check-in in four taps with a streak; Hindi on every tracker.
   - Fixed 28 Dec (`ak_daily.py`): deleting asked with an English-only browser pop-up even in Hindi, and the food log
     and mood results deleted at once (Apple Health, Daylio and Clue ask first, in the app) → one in-page question in
     Hindi too; the daily check-in showed only today (Daylio and How We Feel show the week) → Last 7 days with feelings,
     scores, days checked in, average, and a gentle line after 3 unwell days.
   - Next (small, not bookings): water goal is fixed at 8 (WaterMinder: own goal or by body weight; a doctor may set
     less for kidney or heart patients); no water or period reminder push (WaterMinder, Clue; needs the cron); only
     today's water can be changed; trackers show 7 days only (Daylio monthly reports, Apple Health trends "more than
     last week"); periods can't log flow or pain (Clue; needs a column); sleep has no bedtime/wake time (Sleep Cycle).
12. Family, vaccines, insurance: **walked 28 Dec 6:43 PM run (U-WIN, India's vaccine portal; MyChart proxy access; NHS
   App linked profiles and vaccination history)** as tok-p1: /family, /vaccines, /insurance, /insurance/claim. No build:
   the run was spent putting the owner's prescription work live ("Just make everything live").
   - Have: up to 10 family members with relation, sex, date of birth and age; Remove asks first; "Who is this for?" in
     bookings and the health check; vaccines per person with common names, dose, date, note, Print and "ask your doctor
     which are due"; insurance with policy details, tap-to-call helpline, Active / Ends in N days / Ended chips, on the
     emergency card, printable claim papers.
   - Fixed 28 Dec (owner: "Yes", only the first; `ak_famedit.py`): a family member couldn't be changed (only removed
     and added again) → Change → the same form filled in → Save changes; vaccine records follow a new name.
   - The owner said NO to Share on the vaccine list (28 Dec: "don't do the second one"): don't build it.
   - Next (small, not bookings): a person's vaccine list has no Share (for school or another doctor,
     like the health-check Share); removing a member doesn't say what happens to their vaccine records; an insurance
     policy can't be changed.
   - ASK (needs a column or the owner's choice): the next dose date typed from the vaccine card with a reminder
     (U-WIN sends SMS for due doses; our rule so far: no schedule); an insurance renewal reminder; a photo of the
     insurance e-card.
13. Clinic page, X-ray and ultrasound: **walked 29 Dec 2:43 AM run (Apex Radiology myRad, I-MED, Mahajan Imaging,
   Practo/Google clinic pages, Clove Dental, healow)** as a visitor, tok-p1 and tok-p2 (booked an ultrasound for
   tomorrow 11:30 AM, empty form first) and tok-o1 (/manage#m-scans, /clinic/settings), plus /contact; Hindi scan clean.
   - Have: /clinic with four tiles, X-ray and ultrasound booking with the same 10 times and 3 days, "Tap a time first."
     and the phone box checked before sending, "Sent. The clinic will confirm your time.", my times list with status
     chip, directions, Send on WhatsApp and cancel, cash-at-clinic box, Before you come card, the PCPNDT line, add a
     report, directions and Share the clinic, registration and HFR, Call 108; staff confirm, move, note, done, cancel,
     with pushes both ways; clinic WhatsApp number setting (refuses the doctors' numbers).
   - Fixed 29 Dec: the Teeth tile said only "Tooth pain and dental care" (Clove Dental and Practo list treatments) →
     "Root canal, fillings, braces, implants and more" (from Dr. Siddharth's pad); typing "root canal", "braces",
     "implant", "RCT", "denture" or रूट कैनाल on Find anything found nothing → they find Dr. Siddharth Kapoor's page.
   - Fixed 29 Dec (owner said yes): (i) "how to get ready" per test (I-MED, RadNet and Radiology Ltd show prep per
     exam) → `ak_scanprep.py`, see "How to get ready for an X-ray or ultrasound" above.
   - ASK (bookings): (ii) attach a photo of the doctor's slip when booking (Apex myRad, Mahajan Imaging; needs storage);
     (iii) a reminder push the day before and an hour before an X-ray/ultrasound time, and "Add to calendar" (clinic
     visits have both; I-MED sends SMS); (iv) "Cancel this time" asks with the English-only browser pop-up (the rest of
     the app now asks in the page, in Hindi too); (v) "Your report is ready to collect" push when the clinic marks a
     scan done (I-MED tells you when the report has gone to your doctor).
   - Owner action: photos of the clinic (front, waiting area, X-ray room) for /clinic, like Practo and Google; the PIN
     code 262902 is on the pad but not in the app's address (shared with the booking pages, so ask first); the dental
     pad's visiting hours (9–3 and 5–8) differ from the app's booking times.
14. Sign-up, sign-in, password reset, check-email page: **walked 29 Dec 10:43 AM run (GOV.UK Design System, NHS
   login, MyChart, Zocdoc, Amwell, DocOnline)** as a new visitor, unconfirmed@, riya@ and a wrong password, in English
   and Hindi, with real confirm/expired links in Chromium:
   - Have: one sign-in card with labels, Show password, 6 characters, plain errors in the page with the typed name and
     email kept, the check-email page with the address and "Create the account again", country/state/city/address at
     sign-up, "That is already your password", Hindi on every screen.
   - Fixed 29 Dec (`ak_signin.py`): Forgot password's "check your email" vanished after 3.5 s (GOV.UK and MyChart show
     a page) → a page that stays with Send it again; the confirm link opened the front page with no message and left
     the sign-in codes in the address bar → "Your email is confirmed. Sign in to start." with the email filled in; an
     expired link said nothing → what to do; no way to get the confirmation email again (GOV.UK "resend") → Send the
     link again (3 places); the place typed at sign-up was asked again after the first sign-in → kept; no Privacy/Terms
     link on sign-up (GOV.UK, NHS) → added.
   - ASK: sign in with a code by SMS or email, no password (Zocdoc, DocOnline, NHS login; needs an SMS provider and
     money, or switching Supabase to email codes); Sign in with Google (needs the owner's Google Cloud setup); messages
     at the top of every page (toasts) vanish after 3.5 s app-wide (WCAG 2.2.1 says let people read them; would change
     every page, so ask first); lock after many wrong passwords (Supabase already limits how many sign-in tries come from one internet address).
15. Me, settings, language, text size, install, help, feedback, privacy, delete account: **walked 29 Dec 6:43 PM run
   (NHS App, MyChart, Flo, healthdirect, Healthera)** as tok-p1 in English and Hindi: /account, /language, Text size,
   /install, /help, /feedback, /privacy, /terms, /share, /account/delete.
   - Have: Me in 5 labelled groups (like the NHS App's Profile), language list with 80+ languages and a note on AI
     translation, text size with 3 sizes, reminders card with a test notification, install steps per device, Help with
     Send feedback and Call 108, feedback with kinds and an emergency line, Privacy in plain words, Terms, Share,
     Delete my account with what is deleted and what the clinic keeps, Download my data first; back link on every page.
   - Fixed 29 Dec (`ak_account.py`): no way to change the password while signed in (NHS App, MyChart) → Change my
     password; Help had 6 questions and no groups (MyChart and the NHS App group their help) → 17 in 5 groups with a
     button each; the privacy answer said reports are seen only by the patient → it now explains the share tick.
   - Next (small, not bookings): the Me page is long (reminders card, text size and the whole personal-details form on
     one page; the NHS App and MyChart open personal details on their own page); the Privacy page repeats its title as
     its first line (the owner asked for that heading: leave unless the owner wants it changed); /help has no search
     box of its own (Find anything already finds every question).
   - ASK: change the sign-in email (Supabase sends a confirm link to the new address; NHS App has it); Flo-style
     "anonymous mode" is not possible for a clinic app (bookings need a name), so not suggested.
16. Notifications: **walked 30 Dec 2:43 AM run (NHS App, 1800MEDICARE, FollowMyHealth, Doctolib, athenaPatient,
   Practo reviews)**: every push the app sends (`ak_calls.push_to` and its 26 callers), the reminders card, the test
   notification, the medicine alarm, as tok-p1 and tok-p2 in English and Hindi.
   - Have: medicine push at the minute + "did you take it?" 30 minutes later with ✓ Taken, full-screen alarm with the
     patient's name, booking reminders (day before, hour before, 10 minutes before, at the time), running low, family
     missed-dose alerts, follow-up due, rate asks only 9 AM–9 PM on the patient's clock, pushes both ways when a booking
     changes, lab report and prescription pushes, test notification, daily re-subscribe, the iPhone Home Screen note,
     tags so a repeat replaces the older message. Quiet hours: visit reminders fall in clinic hours, follow-ups and
     running low from 9 AM; only medicine pushes (the patient's own times) and family missed-dose alerts (60–75 minutes
     after a late dose; Medisafe's Medfriend does the same) can come at night.
   - Fixed 30 Dec (`ak_notif.py`): no place to read a message again (NHS App "Your messages", 1800MEDICARE Notifications
     tab) → My notifications; no sign of new messages inside the app (FollowMyHealth badges) → the bell with a count;
     a message was lost when no phone got it → kept anyway.
   - Next (small, not bookings): a message's own words are English for Hindi users (needs the patient's language saved
     with the account); /notifications has no per-message remove (only Remove all); the NHS App keeps removed messages
     restorable.
   - ASK: an SMS or email when a booking message is not opened (the NHS App falls back to SMS/email by 9 PM; needs an
     SMS service and money); choose which kinds of messages to get (MyChart, FollowMyHealth; turning off booking
     reminders is a bookings change).
17. Hindi on every screen: **walked 30 Dec 10:43 AM run (Truemeds, MedBeat, Online Chikitsa Mitra, Wysa Hindi,
   eSanjeevani, Apple Health, NHS)**: a scan of all 606 screens in Hindi as a visitor, two patients, a doctor, reception
   and an owner, plus Hindi screenshots of the main pages.
   - Have: language button on every page, the state-language banner (Hindi offered for UP), `<html lang="hi">`, dates
     and times in Hindi, Hindi typing in Find anything, voice questions and AI answers in Hindi, in-page delete
     questions in Hindi, error pages, medicine-calendar titles and the video-call QR WhatsApp message in Hindi.
   - Fixed 30 Dec (`ak_hindi.py`, see "Hindi on every screen" above): the tab name, Refunds and Delivery, the report
     page and its ISO date, chat lines, the alarm button, clinic-only messages, typing hints, screen-reader labels, day
     names on sleep and walking, the share message, the health-check Share text, country names.
   - Next (small, not bookings): push messages are made in English, so a Hindi patient's notification is English (the
     service worker could look the title up in the Hindi dictionary; storing the language is cleaner); Supabase's
     sign-up and password emails are English only (one template for everyone); the prescription Share text stays
     English on purpose (for chemists and other doctors).
   - ASK: the Delivery page's out-of-date "confirmed as soon as your online payment goes through"; booking pages:
     /scans' body-part hint, /telehealth's "Choose the doctor" label, the booking and X-ray/ultrasound WhatsApp share
     texts, the browser pop-ups on /scans and /manage.
18. The clinic's side: **walked 30 Dec 6:43 PM run (Cliniko, Jane, Eka Care doctor app, HealthPlix, Doctolib Pro,
   Klin, MediRecords)** as tok-o1 (Dr. Anil), tok-o2 (Dr. Siddharth) and tok-o4 (an owner who is not a doctor), in
   English and Hindi: Home's clinic list, /manage, the prescription writer (empty, copied, in the call), /notes, /chat,
   /recordings, /clinic/settings, /checks, /reports/all, /doctors/anil/edit, /security, /refs, /feedback.
   - Have: clinic list in 3 labelled groups with count chips, count tiles on /manage that jump to their group, one-tap
     confirm, cash and lab buttons, the prescription pad on the clinic's own pad with the interaction box, the patient's
     pre-visit form and shared reports next to the writer, writing inside the video call, typed-by note for proxy writers,
     read-only chats for the other owners, call recordings with storage used, fingerprint lock, feedback for Chandni.
   - Fixed 30 Dec (`ak_rxcopy.py`): no way to start from the last prescription (Cliniko, Jane, Klin, MediRecords) →
     Copy the last prescription (same doctor, same person, readings and follow-up not copied); "Earlier notes" →
     "Earlier prescriptions", naming another person on the account; Clinic prescriptions and Patient reports went back
     to Me / My health → Home; Hindi for recordings, chats, patient reports, the profile form's hints, "Age / Sex".
   - Next (small, not bookings): the writer doesn't fill the patient's age from their date of birth (only a family
     member's age from the booking; owners can't read other patients' profiles, so it needs a small database function);
     saved prescription templates per doctor ("BP standard", "fever child"; Jane, HealthPlix; needs a table); the
     doctor's Home shows the owner's own Health alerts with "Talk to Dr. Anil" (also for Dr. Anil).
   - ASK (bookings): /manage puts the "Video call alerts" and "Video calls" explanation cards above the bookings (Jane
     and Doctolib Pro open on today's schedule); its help line still says "Check each payment in GPay, then confirm"
     (UPI is not used); "At this time the patient calls the owners …" and the staff-email lines have no Hindi; a "today
     at the clinic" line on the doctors' Home (ASK (g) of audit 5). AI scribe that writes the prescription from the
     consultation's voice (Eka, Jane, Doctolib) needs the owner's yes (recording and AI on patient talk, cost).
19. Front page and public pages: **walked 31 Dec 2:43 AM run (NHS website GP surgery pages, Google's medical Business
   Profile guide, a 2026 audit of 20 pediatric practice homepages, Nopio's 2026 clinic-website checklist, Mayo Clinic's
   app page)** as a visitor in English and Hindi at 390 px: /, /about, /pricing, /contact, /clinic, /doctors,
   /doctors/anil, /help, /install, /refunds, /delivery, /terms, /privacy, /abroad, /articles, /aftercare, /scans, /login.
   - Have: hero with two buttons and both doctors' photos, trust chips (free, private, no ads, Hindi), both doctors with
     fees and Book, the four clinic tiles, 4 steps, every feature, latest articles, Call 108, AI note; /pricing with every
     fee and how to pay; /contact and /about with the clinic, registration and HFR; doctor pages with registration,
     FAQs, map and Share; Refunds, Terms, Privacy in plain words; install steps per phone; every page in Hindi.
   - Fixed 31 Dec (`ak_public.py`): the front page had no address, days or registration (NHS pages, Google and the
     pediatric audit put "where, when, can I trust you" first) → How to get there; the footer had no doctors or clinic
     link → Our doctors, Our clinic; "International video call with Dr. Anil Kapoor" → both doctors; /about's "book and
     pay ... online" → "book clinic visits and video calls with our doctors"; Hindi brand on "What is AK Healthcare?" and
     Hindi page names in the Terms payment line.
   - Next (small, not bookings): Dr. Anil's front-page card says "Doctor" (his pad says Consulting Physician); the
     signed-out header has no Doctors link (only the footer); /help has no search box (Find anything is for signed-in
     users only).
   - ASK (payments and policy pages): /delivery says "confirmed as soon as your online payment goes through" and "A video
     consultation with Dr. Anil Kapoor"; /abroad says "You book and pay in the app" and "by card, UPI or net banking";
     /privacy says card and UPI details are handled by Cashfree; /refunds says payments are processed by Cashfree. Since
     15 Dec clinic visits are cash and video calls are paid by a UPI QR code on WhatsApp. **Patients abroad usually can't
     pay an Indian UPI QR code**: the owner must choose how they pay (Cashfree link, card, PayPal, …).
   - Owner action: the clinic's real opening hours (the dental pad says 9–3 and 5–8; the app's booking times are 11–1 and
     3–5), clinic photos, a clinic phone number, and facilities (wheelchair access, parking) like the NHS pages list.
20. Doctor pages and the /doctor hub: **walked 31 Dec 10:43 AM run (Zocdoc bio guide, Practo, Doctolib, Apollo, Mayo
   Clinic)** as a visitor and tok-p1 in English and Hindi at 390 px: /doctor (problem chips, the Book card, the 4 groups),
   /doctors, /doctors/anil, /doctors/sid, and the live /doctors/anil.
   - Have: photo, fees for both kinds of visit, next free time, the tap-a-time picker on the page, stars from the first
     real rating, "What patients say" only after an owner shows real comments (Practo's Patient Stories idea), real
     qualifications and registration with HPR ID, areas of care from the pads, "Book this doctor for" chips, clinic
     address, Google Maps, Share, booking days, 6 FAQs, Call 108; symptom-first chips on /doctor; Hindi scan clean.
   - Fixed 31 Dec (`ak_public.py`): a shared doctor or clinic link had no preview (Zocdoc and Practo show the doctor's
     photo and name) → link previews; "The doctor's notes and medicines" → "Your prescription in the app · Its medicines
     go into My medicines by themselves".
   - Owner action: **languages spoken** and **years of experience** are empty for both doctors (Zocdoc puts languages
     near the top; Practo, Apollo and Doctolib show both). Only the doctors can say (`/doctors/<key>/edit`, owners);
     never fill them in for them.
   - Next (small, not bookings): Dr. Anil's role word is "Doctor" (his pad says Consulting Physician; plain "Doctor" is
     easier for patients, so ask before changing); photos of the clinic (Doctolib shows the practice); the signed-out
     header has no Doctors or Sign in link.
   - ASK (bookings): the FAQ "Can I change or cancel my booking?" doesn't say that a clinic visit is paid in cash (so there
     is nothing to refund); Doctolib says "card or cash" on the profile before booking.
21. Installing the app, offline use and slow networks: /install, the service worker, what a patient sees without
   internet.

## Medicine reminders that arrive with the app closed (2026-12-02, owner's complaint "reminders are not coming")
- Before this, dose reminders only showed while the app was open, and "Turn on reminders" asked for permission but never
  subscribed the phone to push. Now: `due_doses(p_secret)` (migration `20261202170000_medicine_push_reminders`, table
  `dose_reminders`, RLS on with no policies) returns doses due now (within 15 min, IST) and a second "Did you take it?"
  30–45 min later if no `medicine_logs` row today; each (medicine, slot, day, kind) is sent once; only users with push subs.
- The notification has **✓ Taken** (SW posts `/api/dose/taken`, which checks the slot is one of that medicine's times).
- `REMIND_JS` silently re-subscribes the phone once a day when permission is already granted. Saving a medicine,
  booking, paying or sending the pre-visit form asks for notification permission first when the phone hasn't been asked
  (`RX` in `REMIND_JS`, red "Tap Allow" note, the form is always sent after); tested live 2026-12-02 (a dose push
  reached the owner's phones at the exact minute; an expired phone was removed by `push_gone`). `reminder_card()` (on
  /meds and Me) has *Turn on reminders on this phone* + *Send me a test notification* (`/push/test`) + the iPhone note
  (add to Home Screen first, open from there).
- **Medicine alarm with the patient's name (owner 2026-12-14: "2 p.m. metformin reminder ... an alarming sound, like
  the ambulance ... or the police car ... so he will know this is AK Healthcare, my medicine", "and with the patient's
  name")**, migration `20261214170000_medicine_alarm_name` (`due_doses` also returns `who` = the account's full name):
  push title "💊 Riya, medicine time · दवा का समय" (again: "💊 Riya, did you take it? · दवा ली?"), long vibration,
  stays on screen, buttons ✓ Taken / 🔊 Open; tapping opens **`/meds/alarm?m=<id>&s=<HH:MM>`** (own, active medicine
  and one of its times; already ticked today → back to /meds). `ALARM_JS` (every signed-in page, `__NAME__` = first
  name) = full-screen red alarm: "AK Healthcare", "Riya, time for your medicine", दवा का समय हो गया, medicine · dose,
  time, **✓ I took it** (ticks via `/api/dose/taken`), **🔇 Stop the alarm**, Open my medicines; a siren made with Web
  Audio (police wail 650→1300 Hz, then ambulance hi-lo 960/770 Hz, 6 s cycles, at most 1 minute). It also rings by
  itself when a dose becomes due while the app is open (`/api/doses` `fresh` = due in the last 15 min; once per dose
  per day, localStorage `akal-…`) and when a dose push arrives with the app open (SW `postMessage`). Never on `/call/`
  or `/j/` pages. **A web app cannot choose the sound of a notification** (the phone plays its normal sound with the
  app closed), so `reminder_card` has "🚨 Alarm sound for medicine reminders": Try the alarm (`/meds/alarm?test=1`),
  Download the alarm sound (`public/sounds/ak-medicine-alarm.mp3`, made by `scripts/make_alarm_sound.py`, 6 s) and 4
  Android steps to set it as the site's notification sound; iPhone can't. `/push/test` sends a test in the same style.
  Test: `tests/test_alarm.py` (68 incl. `alarm_pw.js`). The Hindi guide videos show this alarm screen in the medicines step.
- **Times always ask AM or PM**: `time_rows()`/`picked_times()` (hour + minutes + AM/PM selects, plus Morning/Afternoon/
  Evening/Night quick picks); times are shown as `t12()` ("8:00 PM"); each medicine has *Change name, dose or times*
  (`/meds/<id>/edit`). Every `datetime-local` box gets a "You picked: Wed 2 Dec, 5:30 PM" line (`WHEN_JS`).

## Visit notes, prescriptions and visit extras (2026-12-02) — `ak_visit.py`, migration `20261202160000_visit_notes_family_ratings`
- **"Write prescription" (called "Write visit notes" until 2026-12-21) shows on /manage as soon as a booking is confirmed** (owner 2026-12-20: "जैसे ही बुकिंग कंफर्म हो
  जाए"; before, only from 1 hour before its time). Rule `booked(b)` in `ak_visit.staff_bits`; the DB has no time rule.
- Doctor writes notes after a consultation at `/notes/<booking>/write` (owner accounts; from the bookings list): complaint,
  findings/diagnosis, up to 12 medicines (dose, days, morning/afternoon/evening/night/when needed, food, note), tests,
  advice, follow-up date. The patient gets a push and sees `/notes/<id>` (printable prescription with the doctor's
  qualifications/registration from `doctor_profiles`), can *Add these medicines to my reminders* (`/notes/<id>/to-meds`,
  skips names already listed), book the follow-up, ask the doctor. `/notes` lists them. A follow-up reminder push goes on
  the follow-up date from 9 am IST (`due_followups`). This is the doctor's own prescription, so the AI no-blame rule
  doesn't block it; the AI may mention these medicines (`prescribed_names`) but never change them.
- DB (`visit_notes`): the trigger stamps doctor (`staff_doctor()`) and patient from the booking; only that doctor edits;
  patient reads own; owners read all. `visit_intake`: the patient's pre-visit form (reason, since when, details, allergies,
  current medicines) on the booking page; shared only when they send it. `visit_ratings`: 1–5 stars after a paid, finished
  booking, once (no update); patients see each doctor's average (see "Doctor stars"). Owners see intake, notes status and stars on /manage (`staff_bits`, `ratings_summary`).
- Booking page extras (`booking_extras`): Add to calendar (Google link + `.ics` with a 15-min alarm), Receipt
  (`/booking/<id>/receipt`, number `AK-000005`, `LEGAL_NAME`, printable), Test camera and microphone, Book again.
  `/payments` lists paid bookings with receipts.
- **After-care sheets** (2026-12-08, `ak_care.py`, migration `20261208060000_visit_notes_care`, idea from Clove Dental's
  post-treatment instructions): 6 sheets (`SHEETS`: extraction, rct, filling, scaling, denture, wound), each "What to do",
  "Call the clinic or come back if" and a 112 line, English + Hindi (`HI_SHEETS`, merged into `ak_home.HI` at import).
  The doctor ticks up to 4 in the notes writer (`writer_field`; Dr. Siddharth sees dental first); saved in
  `visit_notes.care` (DB check: only these keys, ≤4); shown under the notes and in print (`sheets_html`), counted on the
  booking card, sent to the AI (`ai_line`). Public `/aftercare` (Teeth / Wounds) and `/aftercare/<key>` (Print, Book a
  visit), row "Care at home after treatment" on the /doctor hub. **No medicine names** (the test runs every line through
  `ak_ai.safe_text`; "your dentist prescribed" trips the filter, so all sheets say "your doctor prescribed"). A doctor
  should read the sheets once. New sheet = add the key to `SHEETS` and to the SQL check.
- **Reports before the visit** (2026-12-08, like Max MyHealth / NH Care): the pre-visit card says how many of the
  patient's reports are shared with the doctors (`reports.shared`, RLS "doctors read shared reports") with *Add a report*;
  the notes writer lists the reports the patient shared (`A.rcard`). Tests: `tests/test_care.py` (36); harness fakes
  `reports` (one shared, one private for tok-p1).

## Patients outside India (2026-12-08) — `ak_world.py`, migration `20261208100000_patient_time_zone`
Owner: "some patients are international, from Nepal, Russia ... think like every continent ... patients should feel happy,
and the doctor should not be blamed". The app was opened as visitors from RU, NP, US, GB, AE, AU, NG, BR, JP (Playwright
with each time zone, language and `x-vercel-ip-country`). Fixed:
- **Local emergency number**: `SOS` (country → number, from Wikipedia's list of emergency numbers, read 2026-12-08; only
  clear entries, e.g. US/CA 911, NP 102, AE 998, SA 997, GB 999, AU 000; others keep 112). `world_inject` (after_request)
  adds `window.AKSOS`/`window.AKIN` + `WORLD_JS` to every page; the script swaps `tel:112` and "112" next to call/
  emergency words (English and Hindi, after the Hindi words arrive: `LG_JS` now fires an `akl` event), never readings
  like 182/112 or "112 mg/dL", and **only when the phone's clock is not India time** (a VPN user in India keeps 112).
- **India time + "Your time"**: every `datetime-local` box gets "This is India time. Your time (Moscow): …" and booking
  times (`data-at` on the booking summary, upcoming card, video-call list) get "Your time (city): …", only when the
  phone's offset is not +5:30. Bookings are still picked and stored in India time.
- **Medicines on the patient's clock**: the phone's zone goes to cookie `aktz` (→ `A.my_tz()`/`my_now()`/`my_today()`,
  used by /meds, ticks, `/api/dose/taken`, `/api/doses`, Home's dose count; read before `par()`, whose threads have no
  request) and to `profiles.tz` via `POST /api/tz` (zones with India's offset save null; a DB trigger checks the name
  in `pg_timezone_names`). `due_doses`, `due_refills`, `due_missed`, `due_followups` use `user_tz()` = coalesce(tz,
  'Asia/Kolkata'), so nothing changed for patients in India (tested on a local Postgres before applying).
- **Ask AI in any language, still filtered**: `LANG_RULE` makes the AI answer non-English/Hindi questions in English and
  end with `LANG: <language>`; `pop_lang` removes it, `ak_ai.safe_text` checks the English, `translate()` (Gemini,
  "translate only, never add a medicine") puts it into the patient's language and is checked again. The doctor check
  signs the English. Speaking: Nepali, Urdu, Russian, Arabic, French, Spanish added to `HELPER_LANGS`.
- **/abroad** (public; links from the front page, /telehealth): fee ₹2,500, times, paying (rupees; card refused → ask the
  bank or write on Feedback), emergency (your number + table), medicines/prescriptions (Indian names; show a local
  doctor or pharmacist), what a video call can do, reminders on your clock, language, phone with country code.
- **Prescription note** (`rx_note`, under the notes of a patient abroad: IP country, phone clock or a `+` phone number):
  "The medicine names here are the ones sold in India. Before you buy anything, show this prescription to a local
  doctor or pharmacist". Protects the doctor.
- Tests: `tests/test_world.py` (74 incl. `world_pw.js`).

## Place, money, own-time booking, languages, "Other" boxes, shop finder (owner 2026-12-08; live 2026-12-13)
Migration `20261208120000_patient_place_languages` (applied 2026-12-13, right before the deploy).
- **Where the patient lives** (`ak_place.py`): sign-up asks country, state/region, city and full address (compulsory;
  `profiles.country/region/city/address`); existing patients are asked once at `/my-place` (`gate()`; owners never).
  With "Confirm email" on, sign-up returns no session, so the place is asked at `/my-place` after the first sign-in.
  The account's country makes the patient international (₹2,500 video fee) without asking, picks the emergency number
  (`ak_world.SOS`) and the suggested language. Each booking keeps `patient_country/place/address/tz`; the clinic's
  booking card shows "From: …", the patient's own time and the address.
- **Money**: patients outside India see "≈ 27 USD" next to rupee prices (rates from open.er-api.com, daily, cached;
  attribution link). **Payment itself stays in rupees** (Cashfree); a foreign card needs Cashfree International payments.
- **Own time**: booking boxes show the patient's local time next to India time. **Video calls only 9 AM–8 PM India time**
  (DB trigger `bookings_day_hours`; staff can still move one).
- **Languages** (`ak_lang.py`): Hindi stays the hand-made dictionary. ~80 other languages (`LANGS`) + any typed "Other
  language" are AI-translated the first time someone opens a page, stored in `i18n_text` (`i18n_get`/`i18n_counts`;
  only the server writes via `i18n_put` with `APP_PAY_SECRET`) and shared. Only the app's own source strings are sent
  (`known()`), never patient text; a translation that adds numbers is refused. "Translated by AI" note + link to English.
  The country's or Indian state's main language is offered once (banner) and listed first on /language. On /language the
  header menu's links go back to the page's own `next` (they used to nest `/language?next=/language?next=…` without end).
- **"Other" boxes**: every "Other" choice opens a typed box (`care_team.role_other`, `reports.kind_other`,
  `family_members.relation_other/sex_other`, `insurance_policies.kind_other`).
- **Medicine shops** (`ak_shops.py`, replaced the OpenStreetMap search that was often "busy"): Google Maps embed of
  medical stores near the patient or a typed town, worldwide, route drawn in the app. With the Vercel env var
  `GOOGLE_MAPS_KEY` (Places API (New) + Routes API, made by the owner in Google Cloud; **not set yet**) it also lists
  open/closed, hours, phone and minutes by car, two-wheeler, walking and running (walking route at 8 km/h).
- Tests: `test_place.py` (53), `test_lang.py` (36), `test_shops.py` (32, + `shops_pw.js`).

## App video (2026-12-08, sent to the owner 2026-12-13) — `store/video/`
2 min 26 s, 1080×1920, English only (owner: "no hindi in it"; other languages via subtitles), Kokoro TTS voice-over
(Apache-2.0, voice `af_heart`), music made from scratch with numpy, phone screens captured from the test harness with the
sample patient "Riya Sharma" (no real patient data). `store/video/README.md` explains how to remake it (`make.sh` mixes
and joins). The MP4, English .srt, caption and thumbnail were sent to the owner; the MP4 is not in the repo.

## Very simple Hindi (owner 2026-12-13: "the Hindi is very hard to read ... very very simple Hindi in the app also")
- `ak_hisimple.py` (`PAIRS`, loaded LAST by `hi_json()`, so it wins over HI_0..HI_3 and `ak_home.HI_PAIRS`): plain
  spoken Hindi for the main patient screens (sign-up, Home, /doctor, booking + payment, video-call card, doctor's notes,
  /meds, /vitals, /helper, doctor chat, emergency card, /shops, /family). Words people use every day: दवा, पैसे दें,
  बुकिंग, डॉक्टर को दिखाएँ, बीपी, शुगर, धड़कन, इमरजेंसी, प्राइवेसी; not परामर्श, भुगतान, निदान, स्वास्थ्य चेतावनियाँ,
  दंत चिकित्सक, वैकल्पिक, आपातकालीन. The brand shows as "एके हेल्थकेयर" in Hindi. **Next: the same simplification for the
  remaining pages** (the owner asked for the whole app; the video screens were done first).
- `HI_RULES_JS` (in `LG_JS`, Hindi only) translates what a dictionary can't: dates and times ("Sun 13 Dec, 6:57 PM" →
  "रवि, 13 दिसंबर, शाम 6:57"; सुबह/दोपहर/शाम/रात from the hour), "Good evening, <name>" → "नमस्ते, <name>",
  "2 of 4 doses taken today", "1 new", "💬 <doctor>", "<reading> <value> · High", "71 kg" → "71 किलो", and the
  video-call card lines with the doctor's name. `LG_JS` now also translates textarea placeholders.
- **"अकाउंट", not "खाता"** (owner 2026-12-13): `hi_json()` turns the whole word खाता/खाते/खातों into अकाउंट in every
  Hindi line (`_KHATA`; words that only contain the letters, like दिखाते, stay). Sign-up button: "अकाउंट बनाएँ".
- **Update 2026-12-14: 58 s, 13 steps.** Owner 2026-12-14: "the two photos of the doctors should be in the video" →
  a full-screen "हमारे डॉक्टर" scene right after the logo (both photos large, names, roles, own voice line), and both
  photos small next to the phone number on the end screen. Owner 2026-12-13: "you can also book from the app, and by calling 9415232231"
  and "add the photos I sent". New step 4 "फ़ोन से भी बुकिंग" (screen `callbook`: both doctors with photos and the new
  fees, then "📞 फ़ोन करके अपॉइंटमेंट 94152 32231"), the number also on the end screen, and step 3 shows the two
  doctors' photos as big cards. **That number (one of the two in `PRIVATE_PHONES`) appears in the video, at the
  owner's request, and since 2026-12-15 also on the "Call the clinic to confirm" card of an unconfirmed video-call
  booking (owner's request, see "Pay later"); nowhere else in the app or website.** All screens recaptured with the photos and the new fees.
- **Videos follow the app (owner 2026-12-14: "If you are making any changes in the app, then add these changes in the
  video")**: whenever a patient-visible screen changes (booking, paying, calls, medicines …), recapture that step and remake
  BOTH Hindi videos (phone 1080×1920 + TV/laptop 1920×1080) and send them to the owner; the improvement runs do this too.
  It is a **patient guide, not an ad** (owner, same day). End screen: **"आज ही इस ऐप का इस्तेमाल करें"** (owner: remove
  "मुफ़्त"; no "free" anywhere at the end). Wine colours and the white-leaf logo, like the app. **Since 2026-12-14 late night it
  opens on the owner's gold line** **"अब अपॉइंटमेंट लेना हुआ और आसान, एके हेल्थकेयर में"** (logo + gold text in the
  first frame; not on the end screen), then the owner's own lines with real screens: book in the app (time picker),
  medicine reminder (alarm with the patient's name), "app, or call this number, saves your time" (94152 32231), and
  "many facilities, like X-ray, ultrasound" (clinic tiles); then the guide in **11 steps**. The owner removed the queue
  line, "घर बैठे वीडियो कॉल", "बोलकर सवाल पूछें", the video-call step, the prescription step and the whole chat/question
  step: don't add them back. Dr. Anil = "एमडी (मेडिसिन)" in the doctors scene and the voice. 85 s in all
  (`store/video/hi/hook_hi.js`; only real features).
  2026-12-14: 14 steps, 66 s (new step 4 "दिन और समय चुनें" = tap-a-time booking, voice "आज, कल या परसों का दिन
  चुनें। फिर ग्यारह से एक, या तीन से पाँच बजे का, खाली समय दबाएँ।", tomorrow's 10 times with 2 booked;
  the video-call step adds "फ़ोन पूछे तो ‘Allow’ दबाएँ", a tip every other app's guide video gives).
- Hindi app video (2026-12-13, 45 s, 60 fps), a patient's guide in **12 steps** (owner, same day: no "ask the AI" step;
  instead "any question: record it and send it to the doctor; the doctor will make time and answer", shown on the
  doctor chat with the 🎤 button, with "it opens after you meet the doctor" on screen because that is how the chat works).
  Two files, same sound: `AK-Healthcare-Hindi-guide.mp4` 1080×1920 (phones) and `…-TV-laptop.mp4` 1920×1080 (owner:
  "if we are using a TV it should cover the full TV screen ... laptop ... every screen"). Voice Kokoro `hf_alpha`
  (lines written for the voice: "ए के हेल्थ केयर", "फ्री"), app screens captured in Hindi from the harness
  (`DEMO_NAME="रिया शर्मा" MEMB=1`; a Devanagari DEMO_NAME also makes the sample profile Hindi; Hindi questions get a
  Hindi sample AI answer). Sources and steps: `store/video/hi/README.md`; working files in `/tmp/claude-0/video/hi/`
  (not kept); only the MP4s were sent to the owner.

## Family, emergency card, BMI, camera test, share (2026-12-02) — `ak_tools.py`
- `/family`: up to 10 family members (trigger `family_members_limit`; own rows only). Booking forms on /visits and
  /telehealth have "Who is this for?" (`who_field`); the booking's patient name becomes "Riya Kapoor (7 years, child)".
- `/emergency-card` (blood group, age, allergies, medicines, emergency contact, Call 112; print / lock-screen screenshot),
  `/bmi` (Indian cut-offs 18.5/23/25, healthy weight range, waist check men ≥90 cm, women ≥80 cm; feet+inches; height
  remembered in cookie `akh`), `/call-test` (camera preview + mic meter, nothing recorded), `/share` (WhatsApp, share, copy).
- Competitor comparison done 2026-12-02 (Apollo 24|7, Practo, Eka Care, MyChart). Deliberately NOT added: pharmacy
  delivery (licence; no-blame), insurance, membership/wallet, lab home collection, vaccine schedules (no-blame),
  articles, clinic map (needs the owner's address), ABHA (needs NHA registration).

## From the wide comparison with 27 apps (2026-12-03) — `ak_more.py`, migration `20261203100000_refills_buddies_trackers`
Comparison page (artifact): https://claude.ai/artifact/BvZK7sism4TXiv4coEsnnr. Every table is private (RLS + column grants).
- **Doses left** (`medicines.stock`, optional field in the medicine form): trigger `medicine_stock_track` counts down on a
  tick and back on an untick. List shows "12 left · about 6 days" (light-red chip at ≤3 days). `due_refills()` (9 o'clock
  hour IST, once a day per medicine, stock ≤ 3 × times a day) → push "💊 Running low: …", worded so the doctor decides.
- **Family alerts** `/buddies` (`med_buddies`, max 3, `per_user_limit` trigger): the patient adds a family member's
  sign-in email + the name they see; `due_missed()` pushes to that email when a dose is unticked 60–75 min after its time
  (only doses due after the medicine was added). The family member sees "You get alerts for" and can Stop; only the
  medicine name and time are shared. Linked from /meds.
- **Report for my doctor** `/report?days=30|90` (printable; /health and /doctor hubs): profile basics, readings per kind
  (count, average + chip, range, latest), weight change, estimated HbA1c, medicines with doses ticked in 14 days, check-ins,
  water, the clinic doctors' diagnoses. No phone or email on it.
- **Estimated HbA1c** (`est_a1c`, card on /sugar and in the report): (avg mg/dL + 46.7) / 28.7 over 90 days, only with
  ≥14 readings over ≥7 days; "the lab HbA1c test is the real number".
- **I have arrived** (`visit_arrivals`): button on the booking page of a confirmed clinic visit, 3 h before to 2 h after;
  pushes the booked doctor (`ak_chat.push_doc`); /manage shows "At the clinic · Arrived 10:42 AM" to all staff (`staff_bits`).
- Day-before / hour-before visit reminders add "Tap to tell the doctor why you are coming" when no pre-visit form was sent
  (`due_visit_reminders` returns `form`).
- `/risk` Indian Diabetes Risk Score (MDRF; age, waist by sex, activity, parents): <30 low, 30–50 moderate, ≥60 high →
  sugar test + book Dr. Anil. Nothing stored; never names a medicine.
- `/water` (`water_logs`, goal 8 glasses, last 7 days; kidney/heart note), `/cycle` (`cycle_logs`: average cycle from up to
  6 gaps of 15–60 days, default 28; "not a method of birth control"), `/vaccines` (`vaccinations`, for Me + family members,
  common names as suggestions; a record only, **no schedule**, "ask your doctor which are due").
- Cron reply now also has `refills` and `missed`. Health hub groups: Every day (+Water, Periods), Something wrong?,
  Check yourself (BMI, Diabetes risk), My records (+Report for my doctor, Vaccines). New tables are in `/export`.

## Interaction alerts, ABHA, insurance, articles, mood check, food log (2026-12-06) — `ak_rx.py`, `ak_plus.py`
Migration `20261203140000_abha_insurance_articles_mind_food` (applied). Every new table is own-rows RLS + column grants +
`per_user_limit`.
- **Medicine interaction alerts** (`ak_rx.py`): `GENERIC` spellings + ~150 Indian `BRANDS` → generics; 25 `RULES` (bleeding,
  sildenafil+nitrate, potassium, lithium, statin+macrolide, serotonin, QT, …), same-kind pairs and paracetamol twice.
  Patients see `meds_card()` on /meds ("Keep taking every medicine as your doctor prescribed. Do not stop or change…",
  "Ask your doctor"); doctors get a live box in the prescription writer (`writer_box`, `WRITER_JS` → `POST /api/rx-check`).
  Owners see every rule and brand at `/rx-pairs` (a doctor should review it). No-blame wording: never tells anyone to stop.
- **ABHA** `/abha`: number (14 digits, shown 91-1234-5678-9012) and address (`@abdm`) on `profiles`; shown on the emergency
  card, the report for my doctor and claim papers; explainer + link to abha.abdm.gov.in. Real ABDM linking needs HFR (clinic),
  HPR (both doctors) and ABDM sandbox keys (owner pastes them into Vercel), not built yet. HFR and HPR IDs now exist
  (see "The clinic" under App stores); only the ABDM sandbox keys are missing. **Dropped by the owner 2026-12-15 ("We
  will not use ABDM or ABHA"): no ABDM linking will be built.**
- **Insurance** `/insurance` (`insurance_policies`, max 10): records only, **the app never sells insurance** (IRDAI).
  On the emergency card. `/insurance/claim` = printable claim papers (paid bookings, receipt numbers, diagnosis, medicines,
  tests, total, ABHA, policy). Sums use Indian grouping (`inr()`: ₹5,00,000).
- **Articles by our doctors** `/articles` (public, no sign-in; topic chips), `/articles/<id>`, write/edit/delete for the two
  doctors only (`articles`: trigger stamps the doctor from `staff_doctor()`, only the author edits, drafts seen only by owners).
  Optional AI first draft (`NO_MED_RULE` + `safe_obj`) that the doctor must check. Safety note under every article.
- **Mood and stress check** `/mind`: PHQ-9 and GAD-7 (free to use), score bands, optional private history (`mind_checks`).
  If PHQ-9 item 9 is not 0, the Tele-MANAS 14416 / 112 help card comes first. Never names a medicine.
- **Food log** `/food` (`food_logs`): meals per day, last 6 days, a simple healthy-plate card.
- Health hub rows: Food log (Every day), Mood and stress check (Check yourself), ABHA + My insurance (My records); /doctor hub
  and the owners' Clinic list: Health articles; Clinic list also: Medicine pairs the app checks.
- Doctor photos: done 2026-12-13 (owner sent them).

## Fingerprint / face lock for doctor accounts (2026-12-06) — `ak_lock.py`, migration `20261206150000_owner_fingerprint_lock` (applied). Opt-in
- A doctor turns it on at `/security` (Me row + Clinic list row "Fingerprint lock", owner accounts only) with the phone's
  fingerprint, face or screen lock (WebAuthn platform key, `userVerification: required`; up to 5 phones/computers per
  account). Then a password alone is not enough: **the database** treats the account as a patient until this sign-in
  session is unlocked, for 12 hours (`lock_ok()` inside `is_owner()`, `is_staff()`, `staff_doctor()`, the 4 feedback/
  app_reports policies, and `push_save` for owner accounts). Unlocking is per Supabase session (JWT `session_id`), so a
  new sign-in asks again. With no keys, `lock_ok()` is true and nothing changes.
- Server side (no extra library): `cbor()` reads the attestation, `cose_key()` takes P-256 / RSA / Ed25519 keys (stored as
  SPKI DER base64 in `owner_locks`), `check_client()` checks type, challenge and origin, `check_auth_data()` checks the
  rpId hash (host without `www.`) and the UP+UV flags, `verify_sig()` checks the signature. Then `lock_add()` /
  `lock_verified()` (both need `APP_PAY_SECRET`; `lock_verified` refuses a sign counter that went backwards) record the
  session in `owner_lock_sessions`. Challenges live 5 minutes in the signed cookie `lkc` (bound to session + user, used once).
- App side: `A.authed` calls `LOCK_GATE` → `ak_lock.gate()`: a locked owner goes to `/lock?next=…` (JSON calls get 423),
  except `/lock*`. The signed cookie `lk` only remembers "off" (5 min) or "unlocked until" to save a database trip; it
  can't unlock anything. The /lock page runs no background scripts (`g.lock_page`).
- Lost phone: another unlocked owner switches it off at /security → Other doctors (`lock_reset`); removing your last
  phone also switches it off. Incoming calls still ring by push; the doctor unlocks, then answers.
- Tests: harness `lock_rpc` + `test_lock.py` (software authenticator, 60 checks incl. wrong origin/challenge/rp/UV, bad
  signature, replay, 12-hour expiry, reset) and a Playwright run with Chrome's virtual authenticator.

## Sleep, walking and calm breathing (2026-12-06) — `ak_well.py`, migration `20261206170000_sleep_activity` (applied)
From the third comparison (Samsung Health, Fitbit, Google Fit, Cult.fit, Ultrahuman, Wysa, Headspace, Calm, Practo Plus,
MFine, Pristyn Care, Mayo Clinic, DigiLocker, Aarogya Setu). Rows on the /health hub (Every day, after Food log).
- `/sleep` (`sleep_logs`, one row per day = the morning you woke up, hours 0–16 in 15-min steps, optional quality
  Badly/Okay/Well): last night or the night before, 7-night average, nights with 7+ hours, plain message, tips (folded),
  "Tell your doctor if…" (snoring/stopping breathing, daytime sleepiness, 3+ weeks of bad nights) + Book Dr. Anil.
- `/move` (`activity_logs`: minutes 0–720, optional steps typed from the phone's own health app): "+ 10 min"/"+ 30 min",
  7-day total vs the WHO 150 minutes a week, safety note (heart/lung/pregnancy, chest pain → 112).
  **No step counting or wearable sync** (needs a native app; the web can't read Google Fit/Apple Health).
- `/breathe`: slow breathing ball, in 4 s / out 6 s, 1/2/5 minutes, optional vibrate, screen kept awake; nothing stored;
  Tele-MANAS 14416 / 112 note; links to /mind and /pulse.
- Also: "Daily habits" card in the report for my doctor (`report_lines`), the AI's patient record (`ai_lines`), `/export`.
  `hm()` keeps "h"/"min" in their own spans for Hindi. Tests: `test_well.py` (24) + a Playwright run of the breathing ball.
- **Reference links** (`ak_refs.py`, from the owner's 6 Dec screenshots of "best healthcare websites"): `/refs` for owner
  accounts (Clinic list row "Medical reference sites"): PubMed search box (opens PubMed; "never type a patient's name") +
  UpToDate, OpenEvidence, PubMed, Cochrane, Drugs.com interaction checker, MoHFW. Patients get "More trusted reading"
  under /articles: MedlinePlus, Mayo Clinic, Cleveland Clinic, MoHFW only (no medicine sites: no-blame rule). Plain links;
  the app sends these sites nothing.
- **Doctor photos: received 2026-12-13** (see Doctor profiles). Earlier note: none received yet (checked every picture in the conversation on 6 Dec: Cashfree screens, invoices,
  body map, search-result screenshots).

## Membership (2026-12-06) — `ak_member.py`, migration `20261206120000_membership` (applied). **OFF until the owner switches it on**
- Owners switch it on/off and set price (₹99–99,999, default ₹1,999/year), discount (0–50%, default 15) and doctor-chat days
  (7–365, default 30) at `/membership/settings` (Clinic list row + Me row for owners). Stored in `app_settings`
  (key `membership`; public read, owners update, trigger validates). When off, patients see nothing anywhere.
- Patients: `/membership` (join card, perks, payments; "does not renew by itself"), Me row, a note on the /visits and
  /telehealth booking forms (`price_note()`), a line on /pricing, "Member price: 15% off" on the booking page.
- Pay: `/membership/cf-start` → RPC `member_start()` (row `awaiting_payment`) → Cashfree order `akm<id>_<8 hex>` →
  `/membership/cf-return` or the webhook (`cf_hook` sends `akm…` ids to `ak_member.confirm`) → `member_confirm(...)`
  checks `APP_PAY_SECRET` and the amount; 1 year, a renewal starts when the current one ends. People who paid keep their
  price, discount and chat days even if settings change or membership is switched off.
- **The database takes the discount off** (`bookings_insert_guard` BEFORE INSERT sets `member_discount` and the amount; the
  app always sends the full fee). The same trigger nulls `pay_id`/`pay_order_id`/`paid_at` on insert (closed an old gap
  where a direct insert could unlock chat without paying). `bookings_amount_check` is discount-aware; `bookings_guard`
  locks `member_discount`. Cashfree booking payments are confirmed by `pay_confirm_amount(...)` (checks the paid amount
  equals the booking's own amount) instead of the old fixed-fee check. `member_price()`/`svc_of()` in `ak_app.py` match
  discounted amounts to their service (so a member's ₹2,125 is still an "International video call").
- Chat: `chat_open` allows `member_chat_days()` days (members) instead of 7; the app side is `ak_chat.send_days()`.

## Speed and the new front page (2026-12-06)
- **Speed**: all CSS (`CSS` + `CSS2` + `LG_CSS` + view-transition rules) is served once as `/app.css?v=<hash>` (`css_all()`,
  `css_ver()`; `s-maxage` + `immutable`, so Vercel's edge and the phone keep it) instead of inline in every page, so pages
  are 2–5× smaller. Modules add their CSS with `A.CSS_PARTS.append(...)` at import (ak_front, ak_member); don't put
  `<style>` blocks in page bodies. `SPEC_RULES` (speculation rules, `"eagerness":"moderate"`) prefetches the next page when a link is
  pressed (pointerdown on phones), only for the safe GET paths in `_SAFE`. `drop_flash` doesn't clear the flash cookie
  on prefetches. Cross-page view transitions keep the header and tabs still. `/i18n/<code>.json?v=` is cached for a year.
  If you add a page that changes data on GET, keep it out of `_SAFE`. The biggest remaining delay is India ↔ Sydney
  (Vercel syd1 + Supabase ap-southeast-2); moving both to Mumbai would be a big migration and needs the owner's OK.
- **Front page** (signed out, `ak_front.landing3()`; the old AI-robot page is `landing2_old()` in `ak_app.py`): designed
  after comparing clinic templates (Framer Curely, MediPro, VitalCare), Cleveland Clinic, MedlinePlus, Practo and 1mg.
  Hero "Your doctor and dentist, in your phone" with two buttons, "What is AK Healthcare?" (one paragraph + 4 tiles),
  both doctors with fees and Book, **4 steps** (free account → doctor and time → pay (follows `CF_ON`) → meet the doctor),
  **"Everything the app does"** (owner 2026-12-08: "add what features our app has, how our app works, what our app
  does": `ak_front.FEATURES`, 7 groups with ✓ lines: See a doctor, Medicines, Track your health, Your health records,
  Ask AI, Patients outside India, Safe and simple; Hindi in `FRONT_HI`; only real features, nothing promised that the
  app doesn't do), latest 3 articles, CTA, Call 112, AI note. Small red "eyebrow" labels (`.fr-eye`).
  **Doctor stars only** on the front page (see "Doctor stars" below); real patients' comments appear only on each doctor's page after an owner shows them; nothing may be invented.
- **/doctor hub "What do you need help with?"** (`ak_front.problem_card()`, `/doctor?for=<key>#need`): symptom-first chips
  (fever/cough, BP/sugar/thyroid, child, stomach/skin/pain, stress/sleep/mood → Dr. Anil; teeth → Dr. Siddharth; chest
  pain/breathing/fainting → Call 112) show that doctor's book buttons.

## App stores (owner 2026-12-07: "Play Store, App Store, Microsoft Store, every store"; "used on everything") — `ak_store.py`, `android/`, `store/`
- The owner's company is registered. The store accounts are the owner's to make (I never enter payments or passwords):
  D-U-N-S (free, via Apple's lookup) → Google Play Console **Organization** (US$25) → Samsung Galaxy Store seller (free) →
  Microsoft Partner Center **Company** (free since May 2026) → Apple Developer **Organization** (US$99/yr; guideline
  5.1.1(ix): health apps only from legal entities). Owner's guide with copy-paste texts (EN/HI), pictures and form
  answers: https://claude.ai/artifact/T4g5JEf9K29gD2Gro2aj2a (source `store/guide.html`).
- **Delete my account** (both stores require it in the app; Google also wants a web page): `/account/delete` (public steps
  when signed out; form with a tick box when signed in; small link under Sign out on Me; owners refused). DB
  `delete_my_account()` (migration `20261207120000_delete_my_account`, SECURITY DEFINER): deletes the patient's own health
  rows, removes identities/sessions and soft-deletes the auth user (email `deleted-<uid>@deleted.invalid`, banned) so the
  records the clinic must keep stay valid: bookings/payments/receipts, visit notes, pre-visit forms, doctor chats, calls
  and recordings, doctor checks, memberships. Report files are dropped first through Storage. Test: `tests/test_store.py`.
- **/install** (public, footer link + Me row): one-tap Install button when the browser offers it (`beforeinstallprompt`),
  steps for iPhone/iPad, Android (Samsung, Nokia, Xiaomi, …), Windows and Mac; opens the visitor's device first.
- **Manifest** `/manifest.webmanifest`: id, description, categories, shortcuts, `screenshots` (`STORE_SHOTS`, a fixed
  list of `public/shots/phone-N-1080x1920.png` and `wide-N-1920x1080.png`). Icons 48–1024 px are real files
  `public/icon-N.png` (full-bleed red square, logo inside the maskable safe zone).
- **Pictures and other static files go in `public/`**: Vercel serves `public/**` from its CDN at the same path and leaves
  it out of the Python function; Flask's `static/` folder is NOT served on Vercel (found 2026-12-07). The app can't list
  `public/` at run time, so keep fixed lists (`STORE_SHOTS`, `ak_doctors.PHOTOS`); the Flask routes for `/icon-N.png`
  and `/shots/…` only answer local test runs.
- **Android app** (`android/`, Bubblewrap TWA, package `site.akhealthcare.app`, minSdk 24, target 36, notifications on,
  Custom Tabs fallback): see `android/README.md`. Built and signed 2026-12-07 as version 1.0.0 (code 1). **The upload key
  `ak-upload.jks` and its password were given to the owner and are never committed** (`.gitignore` has `*.jks`).
  `/.well-known/assetlinks.json` lists `ANDROID_CERTS` (upload key SHA-256 `6B:07:…:8E:E0`); after the first Play upload
  add the Play App Signing SHA-256 (Play Console → App signing) to `ANDROID_CERTS` or the env var `ANDROID_CERT_SHA256`,
  or the app shows a browser bar. The same file goes to Samsung Galaxy Store.
- **Store pictures** in `store/` (not deployed: `.vercelignore`): `store/screenshots/` play/iphone/ipad/wide sets of 7
  pages (sample patient "Riya Sharma"), `store/graphics/` feature graphic 1024×500, Play icon 512, Windows logo 300.
- **The clinic** (owner sent its registration board 2026-12-07): **Kapoor Clinic**, Nighasan Road, opposite Kamal Cinema,
  Indra Nagar, Palia Kalan, Kheri (UP); owner and in-charge Dr. Anil Kumar Kapoor; allopathic OPD, general and dental,
  X-ray and ultrasound, no beds. Clinical establishment registration RMEE2108430 (valid till 04/12/2030); **ABDM HFR ID
  IN0911572051**. Doctors on the board: Dr. A. K. Kapoor (reg. 17204, HPR 71-6502-6474-3044), Dr. Siddharth Kapoor
  (reg. 8047, HPR 71-3030-7417-0046), **Dr. Chandni Kapoor (reg. 6996, HPR 71-2411-6106-5739)** (owner 2026-12-07:
  she stays an owner, **patients cannot book her, no fee, no treating** in the app; she handles feedback, see below). Constants `CLINIC_*` in `ak_app.py`; `CLINIC_CARD` on /contact and
  /about; clinic-visit bookings show the address. The two doctors' registration numbers were put in `doctor_profiles`.
  **The board's mobile number is Dr. Anil's personal number: never on the website, store pages or in this repo.**
  Owner 2026-12-07: store name **"AK Healthcare"**, company type "hospital"; the owner made a separate AK Healthcare
  email for store contact (address not given to me). The name on the registration paper is **"Kapoor Clinic"**
  (owner, same day): use it as the legal name for D-U-N-S and the store accounts (Apple shows it as the seller). Legal
  form still unknown: Apple refuses sole proprietorships and trade names as organizations ("enroll as an individual"),
  and health apps must come from a legal entity (5.1.1(ix)), so if Kapoor Clinic is one person's business, Apple may
  need a company/LLP/partnership; Google Play only needs a D-U-N-S whose name and address match the payments profile.
  Owner agreed 2026-12-07 for the D-U-N-S and store forms: legal name Kapoor Clinic + clinic address, contact person
  Dr. Anil Kumar Kapoor with his mobile (forms only; never public, never asked for in chat), the AK Healthcare email;
  "AK Healthcare" is only the app name. On the D&B India form, "Apple Developer" asks for an Apple tracking number
  that Apple doesn't document: pick "Google Developer" there, or use Apple's own lookup tool (same number, free).
  Done by the owner 2026-12-07: an Apple Account for AK Healthcare with the AK Healthcare Gmail, **in Dr. Siddharth Kapoor's name** (owner, same day: the Apple enrollment is in his name, not Dr. Anil's;
  Apple may phone the person who enrols, so his own mobile goes on Apple's form, never public) (next: D-U-N-S through
  Apple's lookup tool, then Apple Developer enrollment once the number reaches Apple). **In India, Apple enrollment
  (and its D-U-N-S lookup) works only in the Apple Developer app on an iPhone/iPad/Mac**: the web page just says
  "Enroll with the Apple Developer app". So the D-U-N-S goes through the D&B India form ("Google Developer" reason);
  enrollment later on any Apple device signed in with the AK Healthcare Apple Account.
  2026-12-07: in the Apple Developer app (iPhone) the enrollment stopped at "This address is not valid. To continue enrolling,
  contact us." A known Apple-side block for many Indian sign-ups (forums, Nov–Dec 2026): only Apple Developer Support
  (Membership and Account → Program Enrollment, usually email) can unblock it; reply to the same case, don't make new accounts. The owner sent the support request
  by email the same day; case ID 103036378714. **Apple answered 23 Dec 3:40 PM IST** (Developer Support, to
  Siddharth): they "reviewed your enrollment and completed the necessary updates on our end" and ask to resubmit a
  valid address in the enrollment, Address Line 1 = street name and building number, Address Line 2 = apartment,
  suite, floor or unit (if any). Owner's next step: in the Apple Developer app, continue the enrollment and type the
  address again (Line 1 "Nighasan Road, Opposite Kamal Cinema", Line 2 "Indra Nagar", city Palia Kalan, state Uttar
  Pradesh, PIN 262902, India); if it still says "not valid", reply on the same Apple email. The organization step
  needs the D-U-N-S number (about 20 Jan 2027), so don't enrol as an individual and don't pay before it comes.
  **D-U-N-S requested 2026-12-07** on the D&B India form (reason Google Developer; contact Dr. Anil, Kapoor Clinic, Palia
  Kalan, UP; free standard route, up to 30 business days, number comes by email): reference DR120720263883431716. The form
  rejects symbols (quotes, brackets, colons, dashes, dots) in the Purpose box: use plain words.
  17 Dec: D&B wrote that a relationship manager was assigned to the request and would call within 2 business days.
  18 Dec: the clinic (signed Siddharth Kapoor) emailed the manager with phone numbers and asked when the number comes.
  20 Dec: a polite follow-up (reference number, clinic details, "free D-U-N-S for Google Play and the App Store",
  "any document needed?") was drafted, and the clinic SENT it the same day (13:21 UTC). D&B's service desk replied
  20 Dec 13:38 UTC: the relationship manager "will connect with you shortly". Nothing newer on 21 Dec. The D-U-N-S is
  free: if D&B offers a paid plan, it is not needed for Google or Apple.
  21 Dec: the clinic sent another reminder; D&B's help desk asked the manager to reply. 22 Dec 9:47 AM IST: the
  manager (Karan Naik, Strategic Account Executive) wrote only a sales offer: the paid "DUNS Registered Solution" gives
  the number in 2 working days; the free standard number takes 30 working days (so about mid-January 2027 from the
  7 Dec request). A Gmail DRAFT reply ("we continue with the free standard process, no paid service; any document
  needed?") was made, and the clinic SENT it on 22 Dec 4:29 PM IST (plus "I want the free one"). The manager replied
  4:33 PM IST: free process about 30 business days; **a link to upload documents comes by email within 19 business
  days of the request (about 5 Jan 2027, later with holidays), and it works for only 5 days: if nothing is uploaded in
  5 days, the request is cancelled automatically**. Questions go to serviceindia. So every improvement run must look for
  that upload-link email first and, if it has come, tell the owner at once (top of the report) with the last day to
  upload; never click the link or upload anything ourselves. Number expected about 20 Jan 2027. A screenshot the owner
  sent on 22 Dec of a "DUNSRegistered VIP Profile" (D-U-N-S 918438805, Mumbai, member since 1995) is **D&B India's own
  profile** (the badge in the manager's signature), not the clinic's number: never use it. The owner asked (22 Dec):
  "if an email has to go to them, make it and keep it in Drafts so I can send it": a second DRAFT (thanks, we will
  upload within 5 days, please send the link to this address, which documents do you need?) was SENT by the clinic at
  4:44 PM IST. D&B's service desk answered 22 Dec 7:34 PM IST: "you will receive the link in 19 working days through
  the automated process. It is a system generated unique link." No list of documents was given.
  **Store mail check** (owner 2026-12-07: "check every day"): since 2026-12-07 the Gmail connector here is the
  **AK Healthcare Gmail itself** (the owner reconnected it; the owner's personal Gmail is no longer visible), so no
  forwarding is needed. Apple's auto-reply for case 103036378714 arrived 2026-12-07; the real answer came 23 Dec (see above). Each
  improvement run (step 1b of the scheduled task) searches for D&B, Apple, Google Play, Microsoft and Samsung mail and
  reports it first. Owner 2026-12-07: "If it has come, you can start the procedure": when D&B, Apple or a store writes,
  the run does our part (saves the D-U-N-S, updates the store guide, gives the owner simple steps) and writes any reply as a
  Gmail DRAFT for the owner to send. Never send, sign in, pay, accept agreements or click email links; never store codes,
  passwords or the AK Healthcare address here.
- Still to do: Windows MSIX (needs the 3 Partner Center identity values), iPhone/iPad app (native wrapper with APNs push,
  built on a GitHub Actions Mac once the Apple account exists; a bare web wrapper is rejected under guideline 4.2),
  a reviewer test account at submission.

## Doctor chat — code in `ak_chat.py`, rules in SQL (`doctor_chat` policies, `chat_unlocked`, `chat_open`)
- The chat appears only **after the appointment time has passed AND it is paid** (online or clinic-confirmed), and only
  with that appointment's doctor: Dr. Anil only, Dr. Siddharth only, or both. Typed and voice messages (≤5 min, `chat-audio`).
- Patient can send for 7 days after the appointment (`SEND_DAYS` / `chat_open`); history stays readable; doctor can always reply.
  Messages are permanent (no edit/delete trigger).
- **All owners read, only that doctor answers (owner's rule 2026-12-07)**: a patient's message to Dr. Anil (or Dr. Siddharth)
  pushes to EVERY owner account (`push_to("owners")`, title "💬 <patient> → Dr. Anil Kapoor") and every owner sees every
  chat in `/chat` (`clinic_threads()`, rows "For Dr. …"), but only that doctor's accounts can reply; other owners get a
  read-only view ("Only Dr. … can answer this chat. You can read it."; API role `viewer` → 403 on text/voice). DB:
  `chat_read` and the `chat-audio` read policy add `(select is_owner())`; `chat_send` still needs `doctor = staff_doctor()`.
  The same for doctor checks (`dc_read` + `dental photo read` add owners; `dc_answer` unchanged; `/checks` lists all for
  owners, read-only `check_page` for others; new-check push to all owners). Test: `tests/test_chatshare.py` (36).
- Pages: `/chat` (list), `/chat/d/<anil|sid>` (patient), `/chat/p/<patient uuid>_<anil|sid>` (owners; `/chat/p/<uuid>` alone
  still opens that doctor's own chat). Two panes ≥860px, one pane below. Unread counts via `chat_reads` (per account).
- `is_staff()` always includes the owner accounts.
- **Owner accounts (owner's decisions 2026-12-02 and 2026-12-07): 6 logins.** `A.OWNER_EMAILS`: doctoranantkapoor (Dr. Anant
  Kapoor: owner, **not a doctor** in chats/checks/notes/articles since 2026-12-07; reads all feedback with Chandni,
  `A.FEEDBACK_READERS`), doctorsiddarthkapoor + doctorsiddharthkapoor (Dr. Siddharth → `sid`), kapoor.anil23@yahoo.com +
  kapoorartianil508@gmail.com (both Dr. Anil → `anil`), chandnikapoor.mbd@gmail.com (Chandni Kapoor: owner, not a doctor).
  **SAFETY RULE: never add an owner email that has no account yet.** Sign-up does not prove the person owns the email
  (Supabase "Confirm email" is off because the built-in sender can't reach patients) and this repo is public, so a listed
  email with no account could be claimed by anyone. The owner asked for drchandnikapoor@gmail.com (and possibly another
  Chandni Gmail) on 2026-12-07; it had no account, so it was added and removed again the same day (migration
  `20261207080000_owners_only_existing_accounts`). Add it only after Chandni signs up and the owner confirms the account.
  Doctor mapping: `ak_chat.DOC_EMAILS` / `EMAIL_DOC` and SQL `staff_doctor()`. In the SQL the owner list is in
  `owner_account`, `is_owner`, `is_staff`, `owner_name` (names), `lock_others`, `lock_reset`, `push_targets`,
  `call_doctors` and `call_invite` (labels "(Yahoo)", "(Gmail)", "(second account)") — migration
  `20261207060000_more_owners_shared_chats`. A new owner email means updating all of these + `OWNER_EMAILS`.
  Owners who are not doctors get everything an owner gets (bookings, recordings, dose calculator, settings, call rings,
  fingerprint lock) and read chats/checks, but cannot write articles (they need `staff_doctor()`). Since 2026-12-27 they
  can write prescriptions in the booked doctor's name (see "Owners who are not doctors write prescriptions").

## AI that beats a generic chatbot (2026-12-01) — `ak_ai.py`, `ak_checks.py`
The owner's goal: answers ChatGPT can't give. Four parts:
1. **Doctor check** (`ak_checks.py`, table `doctor_checks`, migration `20261201140000_doctor_checks`): under every AI answer
   (Ask AI page) the patient taps *Ask the doctor to check*; Dr. Anil (or Dr. Siddharth for teeth,
   auto-picked by `DENTAL`) answers (every owner gets the push and can read it since 2026-12-07), opens `/checks/<id>`, marks the AI answer correct or writes their own; the patient
   sees "✓ Checked by Dr. …" / "✎ Answer from Dr. …". The AI answer is HMAC-signed with the server secret, so a patient
   can't send a made-up "AI answer". DB rules: only that doctor answers (all owners read), the patient can't write verdict/reply
   (column grants), the DB stamps `answered_by/at`, max 3 waiting per patient (`dc_open_count`). **Free: the owner
   decided on 2026-12-01 not to charge for doctor checks or teeth photo checks.** Don't add a fee unless asked.
2. **The AI knows the patient** (`ak_ai.record_text()`): age, blood group, allergies, 30-day readings with averages and
   trends, medicines + doses taken this week, reports + doctor notes, bookings, check-ins, and the doctors' earlier
   answers (the AI must never contradict them). On by default (the Ask AI page has an untick box).
   Name, phone and email are never sent. `ak_ai.alerts()` = rule-based **Health alerts** card on the dashboard (very high
   BP, high BP week / rising, low or high sugar, low SpO₂, unusual heart rate, fever, <70% doses) — shown in Hindi too.
3. **Next steps**: the AI ends with `NEXT: codes` (`NEXT_RULE`); `split_next()` hides that line and shows buttons
   (video call, clinic visit, dentist, teeth check, medicine reminder, add reading, sugar, check-in, Call 112 first when
   urgent). The old "find this medicine nearby" (`shop=`) button was removed on 2026-12-02 (no-blame rule below).
4. **Teeth photo check** `/teeth` (row on My health): up to 3 photos, resized in the browser; Gemini vision returns findings
   (not a diagnosis); *Send to Dr. Siddharth Kapoor* uploads them to the private `dental-photos` bucket and makes a
   `kind='teeth'` doctor check. Photos are stored only when sent; a doctor can open only photos sent to them.

## No-blame rule: the AI never suggests a medicine (owner's request 2026-12-02) — `ak_ai.py`
The owner's worry: a patient says "your app told me to give this medicine and my child got sicker". Every patient feature
stays, but nothing the AI shows may tell anyone to take, give, stop or change a medicine. Four layers:
1. `NO_MED_RULE` is appended to every AI prompt (Ask AI, health check, insights, health plan, teeth photo check). No
   medicine, remedy, supplement or dose; only the doctor decides; for children, pregnancy, older people or anything serious
   say "see the doctor today / call 112". Health check urgency "Self-care at home" became "Not urgent" (never for
   children under 12, pregnancy, over 65).
2. Server filter `safe_text()` / `safe_obj()` replaces any sentence that still names a medicine (`_NAMES`, English, Hindi,
   Hinglish), a dose (`_DOSE`), a dosing schedule with an advice verb, or advises a form ("take a syrup"), with
   "Only your doctor can say which medicine is right for you." Medicines on the patient's own list (`own_med_names()`)
   may be mentioned but never stopped/changed (`_CHANGE`). Readings like mg/dL, vitamin D levels, "insulin resistance"
   are not touched. Applied before the doctor-check signature, so doctors check exactly what the patient saw.
   Explaining an uploaded *prescription* report is allowed (`rx=True`).
3. One-time agreement `/ai-agree` before any AI feature (`agreed()` / `agree_first()`; owners skip it). Table
   `ai_agreements` (migration `20261202140000_ai_agreements`): the patient sends only `version`, the DB stamps user and
   time, no update/delete; owners can read all rows. New wording → bump `AGREE_V` (everyone agrees again).
4. `AI_NOTE` under every AI answer, and the Terms clause "The AI never prescribes". The health check no longer shows a
   "Find a medicine shop" button. Medicines are prescribed only by a doctor in a consultation.
If you add a new AI feature: add `NO_MED_RULE` to its prompt, run its output through `safe_text`/`safe_obj`, gate it with
`agreed()`, and show `AI_NOTE`.

## Child dose calculator (2026-12-01) — `ak_dose.py`, `/dose`, owner accounts only
- **Only owner accounts** (`OWNER_EMAILS`) can open it (`allowed()`; owner's decision — not staff, never
  patients, who are sent home). Links: owner panel, the Clinic list on the owners' home. Nothing is stored: child name/age/sex/
  weight stay in the browser and on the printed slip.
- **Areas** (`CATS`: fever, headache, joints, heart, chest, stomach, skin, ENT, teeth, urine, TB) list their illnesses
  (`COND_CATS`; one illness can be in several areas). 40 illnesses in `CONDS`, 20 medicines in `MEDS`. Emergencies
  (`"emergency": True`: heart attack/MI, heart failure, Kawasaki, SVT, septic arthritis, headache danger signs) give
  **no home doses**, only hospital notes (MI also has adult first aid: aspirin 300 mg chewed). Text-only items
  (`txt()`: ORS, salbutamol inhaler, benzathine penicillin, permethrin …) print as written. Single doses use
  `once_en/once_hi` (endocarditis prevention, croup dexamethasone, albendazole).
- Pick an **illness** → its usual medicines appear with doses for this child; or add any
  **medicine** (`MEDS`). Both boxes accept typing: known names and `syn` words ("bukhar", "bone tb") load the preset;
  anything else becomes the doctor's own illness ("For: …" on the slip) or own medicine (strength + mg/kg, or the dose
  written by hand, which the slip prints as typed). A condition can change a medicine's settings (`set`: mg/kg, doses,
  days, `days_u2` for under 2 years, range text). Every number is editable on the page.
- Rules in the JS: mg/kg per dose or per day, max per dose / per day / mg/kg per day, age bands (cetirizine, zinc),
  minimum age/weight, rounding to 0.5 mL (0.1 mL drops, ½ tablet, whole capsules) never above the cap, a sensible form
  picked automatically, warnings outside the mg/kg range, weight checked against WHO median weight-for-age by sex.
- TB follows NTEP: 2HRZE + 4HRE (12 months for bone/joint TB and TB meningitis), pyridoxine, notify on Ni-kshay.
- Dose slip in English or Hindi (with the illness's "come back if…" warning), printed with the doctor's name.
  **Doses are starting points from IAP/WHO/NTEP/BNFc; keep the "check before prescribing" note.**

## Design: wine red + marigold gold (owner 2026-12-14; before that red and white since 2026-12-01)
- **Owner 2026-12-14**: "our app's color should be different from other apps ... we don't copy others ... you choose
  which is best for us ... our app should attract everyone". Compared 48 health apps (India + world, big and small):
  most are blue/teal/green, several bright red (Lybrate, Tata 1mg, Walgreens, CVS, MyTherapy, Halodoc); none uses wine
  with marigold. So: brand **wine red** `--accent/--brand #8E1C42` (hover `#7D1839`, dark `#6E1534`, deep `#5C1029`,
  light `#A42652`/`#B5386A`), tints `#FBEEF2`/`#FFF8F4`, white cards, **ivory page `#FFFBF6`**, ink `#2B1B21`, muted
  `#6C5960`, lines `#EEDFE0`. The old reds were swapped one-for-one in every `ak_*.py` (not `ak_bodymap.py`/`ak_calls.py`).
- **Gold `--gold #E9A21E` only for small highlights**: rating stars, the "next free" dot (`.nf-dot`), the front page's
  label dots (`.fr-eye::before`), a soft glow on the hero card, the dots in the Play feature graphic. **Never in the
  logo** (owner, same day: the gold leaf "looks very strange" ... "there should be a leaf but in white color").
- `SIGNAL_CSS` (the last part of `css_all()`, so it wins) holds the design layer: meaning colours (green tick chip
  `good` = normal/done, amber `warn` = needs attention, bright red `bad` with a white "!" = danger, grey `off` =
  cancelled), green booking steps and progress bars, stronger outlines on typing boxes/tick boxes/time chips (3:1 on
  white, for cheap screens in sunlight), `prefers-contrast:more` and `forced-colors` rules.
- **Bright red stays ONLY for danger**: Emergency 112 (`.btn.emergency` `#D92D20`/`#B42318`), SOS, the emergency card,
  very high/low readings, the medicine alarm screen (`ALARM_JS`, `#B71C1C`), delete account. Also unchanged on purpose:
  green Answer/WhatsApp buttons in calls (`ak_calls.py`), report drawing colours, body-map skin tones, the QR code.
- Logo = white cross + wine heartbeat + **white leaf** on a wine gradient square (`#B5386A`→`#6E1534`). Never a red
  cross on white (protected Red Cross emblem in India). App icons `public/icon-N.png`, Android `res/` icons/splash and
  `store/graphics/` were redrawn from one 1024 px picture; `_make_png` bytes `\x8e\x1c\x42`; `theme-color` and manifest
  `theme_color` `#8E1C42`, `background_color` `#FFFBF6` (also in `android/twa-manifest.json` and `build.gradle`; the
  Android app is rebuilt with the alarm work). Test: `tests/test_colours.py` (contrast, tokens, logo, icons, danger reds).
- Night/dark mode is NOT built (about 500 fixed colours in the pages); suggested to the owner as a later option.
- **Simple layout for patients (owner's request 2026-12-02: "very simple app and easy to use")** — `ak_home.py`:
  - Bottom menu has exactly 5 tabs (`TABS`): **Home · Doctor (/doctor) · My health (/health) · Ask AI (/helper) · Me
    (/account)**. `page()` lights the tab from the address (`TAB_GROUPS` / `tab_of()`), not from the `tab` argument; add
    a new page's first path part to `TAB_GROUPS`. No floating AI bubble and no header "My account" button (removed).
  - **Home** (`dashboard()`), about one phone screen: greeting + Emergency 112 → owners/staff only: **Clinic** list
    (`clinic_tools`, in three groups for owners since 2026-12-07: *Clinic · Patients* = Bookings list, Patient chats, AI
    answers to check, Call recordings (with count chips); *Clinic · Doctor tools* = Child dose calculator, Medicine
    pairs, Medical reference sites, Health articles, Doctor profiles; *Clinic · Settings* = Membership, Fingerprint lock;
    reception staff get one *Clinic* group with only the Bookings list) → Health alerts (only when there are any) → Upcoming appointment (only when booked; `upcoming_card`
    with one action: Start video call / Pay now / View details) → **four big buttons** (`big_buttons`: See a doctor,
    Ask a health question, My medicines with today's doses, My readings with the newest reading) → doctor chat and
    doctor checks cards only when there are some. Don't add more sections to Home; put new things in a hub.
    (Exception asked by the owner 2026-12-20: the Find anything search box right under the greeting, see `ak_find.py`.)
  - **/doctor** hub: upcoming appointment, `doctors_card` (both doctors, fees, book buttons; no phone numbers), then
    11 rows in 4 labelled groups since 2026-12-20 (`doctor_groups()`: Your visits, Talk to your doctor, At Kapoor
    Clinic, Read and learn).
  - **/health** hub (owner 2026-12-07: "health page has so many things, I will get confused"): only **five big
    buttons** (`HEALTH_GROUPS`, `.bigs.h5`, the last one full width) and then the health score + today's tip. Each
    button opens its own small page `/health/<key>` (`health_group()`, `group_rows(key)`, "← My health" back link,
    the My health tab stays lit): Every day `daily` (readings, sugar, medicines, water, food), Body and mind `body`
    (check-in, sleep, walking, calm breathing, periods), Something wrong? `unwell` (smart health check, My health checks,
    tap where it hurts, teeth photo check, medicine shop), Check yourself `tests` (BMI, diabetes risk, mood check), My
    records `records` (report for my doctor, reports (the clinic's prescriptions are in it), vaccines, ABHA, insurance, emergency card,
    health plan, AI insights, download my data). 27 rows over the five pages (since the evening of 2026-12-28: the
    prescription list went into My reports); `tests/test_organized.py` checks nothing is lost. A new health
    feature goes into one of these groups, not onto /health itself.
  - **Bottom menu stays at 5 tabs** (owner offered more tabs on 2026-12-07; declined for now): phone guidelines say
    3–5, and a 6th tab doesn't fit with Hindi labels or Extra large text. Split a crowded hub into sub-pages instead.
  - **Me** (/account), grouped since 2026-12-07: *My account* (bookings, payments, family, membership when on),
    *My records* (reports, emergency card, download my data), *Settings* (language, owners' fingerprint lock, reminders
    card, text size), *Help and privacy* (help, feedback, privacy, share), *My details* (personal details form), Sign out.
  - **Clinic dashboard** `/manage` (2026-12-07): summary strip first (`.mstats`: To confirm (light red when >0),
    Waiting for payment, Today, Upcoming; each jumps to its group `#m-confirm/#m-waiting/#m-upcoming`), then call alerts
    + one *Calls and recordings* button (the old emoji buttons were removed: those links are on the Home Clinic list),
    Bookings (payment line follows `CF_ON`), and *Past and cancelled* folded in `details#m-past`. A booking card says
    "Paid online" when `pay_id`/`paid_at` is set and "No UPI reference entered yet" only while a UPI payment waits.
  - Recent readings on /vitals and /sugar show the newest 5; older ones fold under "Show older readings" (`fold_older`).
  - Lists use `rows()` (`.mlist`/`.mrow`: icon, title, one plain line, arrow); section labels use `.hsec`. `/visits`
    shows My bookings first and folds the personal visit notes into a `details` card.
- **Tidy pages (2026-12-02)**, same idea everywhere: the thing you use first at the top, extras folded into `details`.
  Ask AI `/helper`: chat, Try asking, question box with Speak + Ask, report/language/send-when-I-stop under *More options*.
  Readings `/vitals` ("My readings"): tiles with readings first, empty kinds as small dashed "Tap to add" tiles, add form,
  recent list, Bluetooth device folded. Medicines `/meds`: Today first, *Add a medicine* folded (open when there are none)
  with Morning/Afternoon/Evening/Night picks (`MED_TIMES`) plus optional typed times. Sugar `/sugar`: latest, add, recent;
  meter/how-to/background folded. Video call `/telehealth`: My video calls, one booking card (doctor, fee, phone, time), How it works.
- **Doctor profiles** — `ak_doctors.py`, table `doctor_profiles` (migration `20261202100000_doctor_profiles`): `/doctors`
  (both), `/doctors/<anil|sid>` (public, no sign-in), `/doctors/<key>/edit` (owner accounts only; DB policy uses `is_owner()`).
  Fields: qualifications, registration, years of experience, languages, main areas of care (commas → chips), about.
  **Nothing is pre-filled and empty fields are hidden: never invent a doctor's qualifications or experience.** Dr. Anil's
  qualifications are **"MD (Medicine)"** (owner 2026-12-14: "डॉक्टर अनिल कपूर MD मेडिसिन है", saved in `doctor_profiles`; Hindi
  "एमडी (मेडिसिन)" in `ak_hisimple`; the harness shows it only with `DEMO_NAME`, for the videos and store pictures).
  **Since 2026-12-28 both profiles carry what the clinic's printed pads say** (owner: "जो पैड में इंफॉर्मेशन है वो भी
  देख के डाल दो"): Dr. Anil "MBBS, MD (Medicine), Lucknow", "Reg. no. 17204 (U.P. Medical Council) · HPR ID …", about
  "Consulting Physician at Kapoor Clinic, Palia Kalan, Kheri."; Dr. Siddharth "BDS, MDS (Hons), MIDA", "Reg. no. 8047 (U.P.
  State Dental Council, Lucknow) · HPR ID …", 16 areas of care from his pad's treatment list, about "Teeth and mouth
  specialist (dental surgeon) at Kapoor Dental Clinic …". Hindi for these exact words is in `ak_hisimple.PAIRS` (change
  both together). Experience and languages are still empty (not on the pads). The dental pad's visiting hours (9–3, 5–8)
  differ from the app's booking times; not changed (booking rule). The public
  table must never hold phone numbers, emails or who edited it. Shown on the /doctor hub card, the video-call card and
  booking headers (`avatar()`, `facts_line()`); cached 60 s per server. **Photos: received from the owner 2026-12-13, live
  2026-12-14**: `public/photos/anil.jpg` / `sid.jpg` (480×480, face and white coat), `ak_doctors.PHOTOS = {"anil", "sid"}`,
  `photo()` adds `?v=PHOTO_V` (bump `PHOTO_V` when a photo changes); `avatar()` shows them everywhere (the AK/SK circle
  is only the fallback). Only use photos the owner sends.
- **Easier to read**: Me page has *Text size* (Normal / Large / Extra large, cookie `akts`, `/textsize/<size>`), drawn by
  CSS `zoom` on `body` (`html.ts-l` 1.12, `html.ts-xl` 1.25) so every page grows the same way. Focus ring is deep red
  `#B71C1C` (visible on white); muted text and the active tab pass 4.5:1 contrast; toasts are `role=status`/`alert` inside
  `<main>`; reduced-motion users get no animations. An axe-core scan of all pages is clean except heading-order (cards use
  `h3` under the page `h1`), a best-practice note left as is.
- Booking page `/booking/<id>`: `booking_summary()` (doctor, Date/Time/Type/Fee tiles, "Starts in…", progress
  Booked → Paid → Confirmed → Video call/Visit via `booking_steps()`), then the payment / call / chat / change cards.
  `/visits?service=anil|sid#book` preselects the doctor.
- **Page headers**: `page()` runs `page_head()`, which turns a page's opening `<h2>`/`<h1>` (plus an optional
  `<p class="muted">` intro) or the old mascot row into one banner (`.phead`). Icons come from `PAGE_ICONS`, default
  subtitles from `PAGE_SUBS` (both keyed by path); paths with no icon (AI pages) show the robot. New pages: just start
  the body with `<h2>Title</h2>` and add the path to those two dicts.
- Each page's browser-tab `<title>` comes from its header (`page()` → `g.page_title`, e.g. "Vitals · AK Healthcare";
  `/account` is "My account"). Unknown addresses, wrong methods and crashes show app-styled pages (404/405/500 handlers).
- Tick boxes are drawn by CSS (`appearance:none`), Help questions are `details.card` with an arrow, the Privacy list
  (`.pts`) shows each point as a card with a green tick.
- **Hindi translation** (`/lang/hi`): `LG_JS` swaps each text node using `HI_0..HI_3` in `ak_app.py` plus
  `ak_home.HI_PAIRS` (plain English → Hindi pairs; the hash is made in Python), keyed by an FNV-1a hash (base 36) of the
  English text. **If you change any English sentence, add the English → Hindi pair to `ak_home.HI_PAIRS`** (or a hash
  line to `HI_3`), or Hindi users will see that sentence in English. Only whole text nodes match, so keep numbers in
  their own node (`{n} <span>waiting</span>`). The dictionary URL carries a version hash, so new lines reach phones at once. Wording rule: short, plain English, "you" voice, no jargon.
- Payment wording follows the active provider: `pay_line()` and the telehealth steps say "confirmed automatically" when
  Cashfree (`CF_ON`) is set, and "the clinic confirms" only for the manual UPI fallback.

## Backend: Supabase
- Project `AK-healthcare`, ref `xpzrzumjjgelhknsayxg`, region ap-southeast-2. Auth via Supabase Auth (tokens in Flask session cookie).
- The anon key in the code is public; data is protected by RLS on every table.
- Tables: vitals, medicines, medicine_logs, appointments, care_team, bookings, profiles, reports (+ storage bucket `reports`),
  feedback, app_reports, staff, health_plans, pulse_logs, doctor_chat (text/voice with doctors `anil`/`sid`), doctor_checks
  (+ bucket `dental-photos`), doctor_profiles (public read, owners edit), ai_agreements, visit_notes, visit_intake,
  visit_ratings, family_members, dose_reminders, med_buddies, visit_arrivals, water_logs, cycle_logs, vaccinations,
  sleep_logs, activity_logs, health_checks, app_code*, app_secret.
- Migrations (in order): core_schema, care_team, feedback, app_reports, bookings_payment_first_and_staff, relax_utr_length,
  profiles_private_details, razorpay_auto_payment_confirm, bookings_contact_phone, staff_two_owners, patient_reports_and_storage,
  reports_doctor_column, app_code_store, health_plans, pulse_logs, doctor_chat, doctor_chat_window, doctor_chat_video_too,
  then the 2026120109–15 files (calls, reminders, chat rules, doctor_checks, international calls), then
  20261202100000_doctor_profiles, 20261202120000_siddharth_second_account, 20261202140000_ai_agreements,
  20261202160000_visit_notes_family_ratings, 20261202170000_medicine_push_reminders (in Supabase these two were applied
  as five steps: visit_notes_family_ratings, family_members_limit_trigger, visit_intake_allergies_meds,
  medicine_push_reminders, visit_day_hour_reminders; the repo files hold the final combined SQL),
  20261203100000_refills_buddies_trackers, 20261203120000_speed_indexes_policies (indexes on 10 foreign keys,
  `(select auth.uid())`/`(select auth.jwt())` in the feedback/app_reports policies; performance advisor clean except
  "unused index" notes and the old app_code backup tables), 20261203121000_feedback_owner_by_email,
  20261203140000_abha_insurance_articles_mind_food, 20261206120000_membership, 20261206150000_owner_fingerprint_lock,
  20261206170000_sleep_activity, 20261207060000_more_owners_shared_chats, 20261207080000_owners_only_existing_accounts,
  20261207120000_delete_my_account, 20261207140000_feedback_to_chandni, 20261208060000_visit_notes_care,
  20261208100000_patient_time_zone, 20261208120000_patient_place_languages, 20261213150000_new_fees,
  20261214090000_booking_slots_no_clash, 20261214140000_doctor_stars, 20261214160000_rate_asks_public_reviews,
  20261214170000_medicine_alarm_name, 20261215090000_scan_bookings_clinic_settings, 20261215110000_visit_will_come,
  20261215130000_pay_later_cash_and_phone (in Supabase the last two, plus the `scan_bookings_guard()` revoke from
  20261215090000, were applied together on 2026-12-15 as one migration `will_come_pay_later_cash`), then
  20261227120000_owners_write_rx_sunday_closed, 20261228090000_health_check_history,
  20261228130000_prescription_details (applied 28 Dec evening, checked: the 9 live function bodies equal the file),
  20261228160000_report_rx_put_not_anon (signed-out visitors can't call `report_rx_put`; Supabase grants new
  functions to anon directly, so `revoke … from public` was not enough),
  20261228180000_vaccines_follow_family_name (patients may update only `person` on their own vaccine records),
  20261229090000_profile_conditions (`profiles.conditions`, 1–300 letters; applied 29 Dec),
  20261229120000_clinic_lab_reports (`reports.lab_*`, `clinic_lab_put`, the guards, `reports/clinic/` file rules).
- **Feedback goes to Chandni Kapoor (owner 2026-12-07: "all the feedbacks and all the problems")**: every message on
  /feedback (problems, ideas, praise, contact and payment questions) pushes "📝 <kind>" + sender + first 110 characters
  to `A.FEEDBACK_TO` = chandnikapoor.mbd@gmail.com (`fb_alert()`; arrives only on phones where she turned on
  notifications in the app: she had none on 2026-12-07). Her Home Clinic list has *Feedback and problems* with a
  "N new" chip. She and Dr. Anant (`A.FEEDBACK_READERS`, `fb_owner()`) read everyone's feedback and mark it done;
  everyone else sees only their own. DB: the feedback and app_reports policies use the same two emails (with
  `lock_ok()`). Before 2026-12-03 these used a fixed account id that no longer existed. Test: `tests/test_feedback.py` (18).
- **Emails (checked 2026-12-07)**: the app sends no email of its own (all alerts are web push). Supabase Auth sends the
  password-reset link (`/forgot`) and, if switched on, the sign-up confirmation. Supabase's built-in sender only delivers
  to the Supabase organisation's team members ([docs](https://supabase.com/docs/guides/auth/auth-smtp)), so before
  2026-12-07 patients' reset emails failed. **Fixed 2026-12-07: custom SMTP = a clinic-only Gmail account** (sender name
  "AK Healthcare", `smtp.gmail.com:587`, a Google *app password*; set by the owner in Supabase → Authentication → Emails →
  SMTP Settings; the address is in that dashboard, not here). Supabase's email limit went from 2/hour to 30/hour. The owner
  tested /forgot and the email arrived. Supabase warns Gmail is for personal mail: if emails start landing in spam or the
  volume grows (Gmail ≈ 500/day), move to Resend/Brevo with DNS records on akhealthcare.site (DNS is at GoDaddy; Vercel
  holds no records). **Sign-up "Confirm email" is ON since about 2026-12-10** (switched on in Supabase, not by code; the
  AK Healthcare Gmail's Sent folder shows the confirmation emails). On 10 Dec one patient's confirmation bounced because
  the address was typed wrong, so since 13 Dec the page after sign-up (`check_email_page()`) shows the address the link
  went to, with "Is this address wrong? … Create the account again". Unconfirmed accounts can't sign in.

## App features (routes in ak_app.py)
Dashboard, vitals (incl. Bluetooth live readings), sugar log, medicines + dose tracking, visits/appointments, care team,
telehealth + paid bookings (`/booking/*`, fees since 2026-12-13: Dr. Anil video ₹1,500 / clinic ₹1,000, Dr. Siddharth
video ₹500 / clinic ₹250, **₹2,500 international video call** with either doctor; see "New fees" below), account/profile,
staff manage page (owners: OWNER_EMAILS), reports upload + doctor notes, AI helper `/helper` (Gemini), insights,
health journey/plans, pulse check-in, body map (`/bodymap`, code in `ak_bodymap.py`: front and back body shown side by side + detailed
face and back of head, 89 small tappable parts, only the touched part glows, then part-specific symptoms open `/check?symptom=...`), PWA (manifest, sw.js, icons), i18n (`/lang`, `/i18n`), export, password reset.
Timezone Asia/Kolkata.

## Business identity & policy pages (needed for Cashfree approval)
- Cashfree asked for the merchant's legal name, email or phone ("any of") on the website. We show ONLY the legal name
  `LEGAL_NAME = "SIDDHARTH KAPOOR"` (constant above `page()` in `ak_app.py`), in every page footer and on `/contact`.
- **Never show Dr. Siddharth's or Dr. Anil's personal phone numbers (or Dr. Siddharth's email) to patients, in the app or on
  public pages** (`PRIVATE_PHONES` replaces Call/WhatsApp buttons with in-app actions; their care-team rows have no phone) (owner's decision: patients would call him
  directly). **One exception, the owner's own request 2026-12-15:** 9415232231 with a Call button on an unconfirmed
  video-call booking (`ak_paylater.call_card`), and as the WhatsApp number for the video-call QR code on that booking
  page (`ak_paylater.qr_card`, only until it is paid). Public contact goes through the in-app Feedback page (`CONTACT_HOW`). If Cashfree insists on an email/phone,
  use a separate clinic support email/number, not his personal ones.
- Public pages: `/about`, `/pricing`, `/contact`, `/privacy`, `/terms`, `/refunds` (refund & cancellation), `/delivery`
  (shipping & service delivery), `/help`, plus redirect aliases like `/refund-policy`, `/contact-us`. Built with `info_page()`.
- Refund rules on `/refunds` (defaults set 2026-12-01; owner may adjust): free reschedule; full refund if cancelled 24h+ before;
  no refund for later cancellation or no-show; full refund if the clinic cancels; refunds in 5 to 7 working days.

## Tap-a-time booking and fuller doctor pages (owner 2026-12-13: "compare seriously every small thing ... make it better") — `ak_slots.py`, migration `20261214090000_booking_slots_no_clash`
- Compared with Practo, Apollo 24|7, MediBuddy, Eka, Tata 1mg, Zocdoc, Doctolib, MyChart, Medisafe (store screenshots + web pages).
  Their booking is "tap a day, tap a time"; ours was a typed date box. Now every patient booking form (/telehealth, /visits,
  Change date or time on the booking page, the doctor's own page) has `ak_slots.picker()`: 3 days ("Today 14 Dec · 27 free"
  or "Full"), then **only 10 times a day per doctor** (owner 2026-12-14: "5 slots afternoon and 5 slots evening, that's
  it", then "11 to 5 PM" (typed by voice as "11 PM to 5 PM"; read as 11 AM): `ak_slots.TIMES` = 11:00, 11:30 AM, 12:00,
  12:30, 1:00 PM and 3:00, 3:30, 4:00, 4:30, 5:00 PM India time, shown in two groups `GROUPS` "11 AM to 1 PM" / "3 PM
  to 5 PM", line `TIMES_LINE` on the video form and the doctor page). Taken times crossed out, "Tap a time first." when
  nothing is picked. The old typed box is hidden for patients (only phones without scripts see it); the server
  (`ak_slots.when`, `on_grid`) and the DB (`bookings_no_clash`, same list) refuse any other time from a patient.
  /manage (staff) keeps the free box and may use any time (owner confirmed 2026-12-14: reception may book any day and
  any time). **To change the times, change `TIMES` + `GROUPS` + the SQL list together** (and the tests). Days off:
  **Sunday** since 2026-12-27 (`CLOSED`, see "Closed on Sunday"). Both doctors share the same 10 times.
- **Book only today, tomorrow or the day after** (owner 2026-12-14: "2 दिन आगे की ही बुकिंग हो सकती है"; e.g. on a
  Tuesday: Tuesday, Wednesday or Thursday, never Friday or later). `ak_slots.AHEAD = 2` (India dates); the form says "You can
  book only today, tomorrow or the day after."; `ak_slots.when(staff)` refuses a later slot or typed time (`PICK_MSG`), also
  when moving a booking; the DB trigger `bookings_no_clash` refuses it too (after the staff check). **Staff on /manage can
  still book or move further ahead** (owner can ask to remove that). The harness mirrors the rule (`_far`).
- **Patients outside India** (phone clock not +5:30) see "You are not in India. Show the times in: India time | Your time
  <city>" (owner 2026-12-14 found "My time" confusing; the city name comes from the phone's time zone). Patients in India
  never see it. Bookings are still stored in India time.
- **No double booking** (DB): `bookings_no_clash` trigger refuses a booking for the same doctor within 15 minutes of another
  ('That time is already booked. Please pick another time.'), with an advisory lock per doctor; an unpaid booking holds its
  time only 30 minutes; staff (`is_staff()`) can still double-book. `busy_times()` (SECURITY DEFINER, anon) returns only
  doctor + time, never who. `cf_start` refuses to take money for an unpaid booking whose time someone else took meanwhile
  (`LATE_MSG`: pick a new time, then pay).
- "Next free: Today, 12:15 PM" on the doctor cards (/doctor hub, /doctors, the doctor page, video-call form).
- **Doctor page** `/doctors/<key>` (like Apollo's): photo, fees, next free, "Book a time" with the picker (tapping a time makes
  the Video call / Clinic visit buttons carry `?slot=` to the booking form, where it is pre-picked), what you get (video in the
  app, clinic visit, free chat for 7 days, prescription in the app), registration, "Book this doctor for" chips, about,
  clinic address + Google Maps link + Share, 6 FAQs. Doctors' qualifications/experience/languages are still empty until a
  doctor fills `/doctors/<key>/edit` (never invent them; owner 2026-12-14: the doctors fill them in themselves).
  Stars: see "Doctor stars" below.
- Tests: `tests/test_slots.py` (104 incl. `slots_pw.js` in Chromium). The harness fakes `busy_times` and the clash rule.
- The Hindi video shows it as step 4 "दिन और समय चुनें" (see `store/video/hi/README.md`).

## Doctor stars (owner 2026-12-14: "Yes, there should be stars. 5 out of 5", "as soon as the first patient rates, you show") — migration `20261214140000_doctor_stars`
- Patients rate on the booking page after a paid visit or video call whose time has passed ("How was your consultation?",
  5 stars + optional note, `#rate`, once per booking; `visit_ratings` rules). After a video call the patient's end screen
  has "⭐ Rate your doctor" (`ak_calls` `finish()`), which opens `/booking/<id>#rate`.
- `doctor_stars()` (SECURITY DEFINER, anon) returns only doctor, count and average (1 decimal): never who rated, the
  booking, the date or the comment. `ak_doctors.stars()` (cached 60 s; `stars_fresh()` after a rating) and
  `stars_html(key)` = "★★★★☆ 4.0/5 (1 rating)", shown **from the first rating** on the /doctor hub card, /doctors,
  the doctor page, the video-call form and the front page. Nothing is shown for a doctor nobody has rated (there were
  no ratings at all on 2026-12-14). 5-star scale (the owner said "5 out of 5 or 10 out of 10"; ratings were already 1–5).
- The rating box says the stars are added to the doctor's rating that other patients see; the name is never shown.
  Owners still see every rating and note on /manage. Never seed or invent ratings (also not in the Hindi video: with
  no real ratings the video's doctor cards show no stars).
- **No fake reviews (owner asked 2026-12-14 for made-up patient comments like "this doctor is awesome"; declined:**
  it misleads patients, India's consumer rules on online reviews (2022 standard, CCPA) forbid it, and the app stores
  remove apps for it). Build only on real patients' words.
- **Asking for stars and real comments** (owner, same day: "ask the patients ... after they meet the doctor") —
  migration `20261214160000_rate_asks_public_reviews`:
  - `due_rate_asks(p_secret)` → `ak_visit.send_rate_asks()` from the minute cron (reply key `rate`): one push
    "⭐ How was your video call/visit with Dr. …?" → `/booking/<id>#rate`, 70 minutes after the booked time of a video
    call a doctor answered (no new call can start then) or 2 hours after a clinic visit; paid/confirmed, not rated,
    within 48 h, 9 AM–9 PM on the patient's clock (`user_tz`), once (`call_reminders.kind = 'rate'`).
  - The booking page now counts a video call as finished when a doctor answered and the call window (start + 70 min)
    is over, even if nobody pressed End (`ak_calls.booking_answered`); before, the rating box only came after a
    doctor's End.
  - Rating box: "How did the doctor help you?" + tick **"Other patients may read what I wrote, with my name."** and
    "Show my name as: <full name> / R. K. (only the first letters)" (owner, same day: "there should be the patient's
    name also"; `visit_ratings.public_ok` + `public_name`, patient insert only; `ak_visit.my_names()` takes the
    account name or the booking's patient name; without the tick nothing is public). Owners get a push "⭐ N of 5 for Dr. …" →
    `/manage#m-reviews` ("Comments for the doctor's page", `ak_visit.reviews_manage()`), where an owner taps **Show on
    the doctor's page** / Hide (`POST /manage/review/<booking>`, `visit_ratings.shown`: owners-only update policy +
    column grant; DB check `shown` needs `public_ok` and a comment). The owners' card asks them to show fair bad
    comments too and leave out only phone numbers, medicine names or rude words.
  - `doctor_reviews()` (SECURITY DEFINER, anon): only shown comments with stars, the name the patient chose
    (`public_name`, else initials made in SQL from the booking's patient name, "R. K."), month. `ak_doctors.reviews_card(key)` = **"What patients say"** on `/doctors/<key>` (after
    the Book card; 6 shown, the rest folded; "Verified visit"; hidden while there are none).
  - Test: `tests/test_stars.py` (77; harness fakes `doctor_reviews`, `due_rate_asks`, owner PATCH, `/fake/call`).
    The SQL was tried on a local Postgres first (who gets asked, once only, night rule, patient can't set `shown`).
- Owner's other answers 2026-12-14: no one-video-per-job Hindi videos; no days off for now.

## New fees and video calls with Dr. Siddharth (owner 2026-12-13, live 2026-12-14) — migration `20261213150000_new_fees`
- `FEES`/`SERVICES` in `ak_app.py`: Dr. Anil (Dr. A.K. Kapoor) video ₹1,500 (`video`), clinic ₹1,000 (`anil`);
  Dr. Siddharth video ₹500 (`video_sid`, **new**: before this only Dr. Anil did video calls), clinic ₹250 (`sid`);
  from outside India a video call is ₹2,500 with either doctor (`video_intl`, `video_sid_intl`; `intl_now()`,
  `video_fee(doc=)`, `VIDEO_KEY`, `INTL_KEY`). `/telehealth?doc=sid` picks Dr. Siddharth (`.docpick` choice on top);
  `fee_rows()` on /visits; `PAY_QR` regenerated for the new amounts (UPI fallback only).
- DB: `bookings_insert_guard` refuses any other fee for a NEW booking ('That fee is not right for this booking'),
  then takes off the member discount as before; `bookings_amount_check` also keeps the old amounts (Anil video 1,200,
  Siddharth clinic 900) valid so older bookings can still be paid/moved/cancelled. Tested on a local Postgres first.
- Calls, chat, reminders and receipts work for Siddharth video bookings (they go by the booking's doctor name).
- Tests: `tests/test_fees.py` (47: fees, migration = SERVICES, QR amounts, pages, server-picked fees, photos, Hindi).

## International video calls (owner's rule, 2026-12-01; fees changed 2026-12-13, see above)
- A video call costs **₹2,500** (`INTL_FEE`, service `video_intl`) instead of ₹1,200 when it is booked from outside India
  (`abroad()`: Vercel's `x-vercel-ip-country` header is not IN) **or** the patient's mobile number is foreign
  (`parse_phone()`: `+countrycode…`, kept as `+14155552671`). The server picks the fee in `book()`; the patient can't.
  Clinic appointments are not affected. Location can be hidden with a VPN; that is accepted.
- DB (`20261201150000_international_video_calls`): each amount is tied to its service (video 1200/2500, Dr. Anil
  appointment 1000, Dr. Siddharth 900) — this also closed an old gap where a booking could be inserted at a lower price;
  foreign phone numbers allowed in `contact_phone`.
- Cashfree: foreign numbers are sent as `+…`; if Cashfree refuses, `cf_start` retries without the `+`. Paying with a
  foreign card needs **International payments** switched on in the Cashfree dashboard.

## Payments & env vars (set on Vercel, never commit values)
- **Cashfree is the active payment provider.** Env: `CASHFREE_APP_ID`, `CASHFREE_SECRET_KEY`, `APP_PAY_SECRET`.
  Routes `/booking/<id>/cf-start`, `cf-return`, `/cf-hook` (webhook). Code is near the end of `ak_app.py` (`CF_ON`, `CF_LIVE`).
  Live vs sandbox is chosen automatically: a secret containing `_prod_` uses api.cashfree.com.
  The owner made a new live secret key on 2026-12-02 (same App ID); it replaced `CASHFREE_SECRET_KEY` on Vercel. To test a key
  without touching money: `GET https://api.cashfree.com/pg/orders/ak0_00000000` with the `x-client-id`/`x-client-secret`/
  `x-api-version: 2023-08-01` headers → `order_not_found` means the key works, 401 `authentication Failed` means it doesn't
  (the cloud environment allows api.cashfree.com for this). Webhooks (`/cf-hook`) are signed with the same secret.
- **Razorpay is NOT used.** Its code is still in `ak_app.py` and its test keys are still set on Vercel, but when Cashfree is
  configured the app forces `ONLINE = False`, so Razorpay can never confirm a booking. Don't build new features on it.
- Bookings are confirmed by the `public.pay_confirm(...)` database function, which checks `APP_PAY_SECRET` against a hash in `app_secret`.
- UPI QR fallback (manual UTR confirmation by clinic) when no online provider is configured.
- `GEMINI_API_KEY` / `AI_GATEWAY_API_KEY` for the AI helper.

## Database schema in this repo
- `supabase/migrations/` holds every Supabase migration (tables, RLS policies, functions, storage buckets), exported
  2026-12-01 and checked byte-for-byte against the database. The `app_secret` hash is redacted because the repo is public.
- A few tables were made outside migrations (`anant`, `app_code_bak`, `app_code_stage`) and aren't in these files.
- New schema changes: add a new file `supabase/migrations/<YYYYMMDDHHMMSS>_<name>.sql` and apply it to Supabase.
- Patient data (bookings, vitals, reports, chats) is NOT stored in GitHub and must never be committed.
- **No leaked-password check (owner's decision 2026-12-06)**: the app used to check new passwords against
  HaveIBeenPwned; the owner found "Not an easy or leaked password" confusing ("how will he know?") and asked to delete
  it, so it was removed (server and phone) along with its Privacy line. Don't bring it back unless the owner asks.
  On 2026-12-07 the owner asked again to delete "that leaked passwords thing": the last three unused Hindi lines about it
  were removed; Supabase Auth's own "Leaked password protection" stays OFF (the security advisor warns about it; that is
  expected). A "found in a data breach" pop-up on a phone comes from Google Password Manager / Chrome, not from this app.
- **Passwords only need 6 characters (owner's decision 2026-12-07)**: the 5-step list from 2026-12-06 (capital letter,
  small letter, number, symbol, "Example: Asha@1990") was **removed** at the owner's request (screenshot of /reset: "This is
  not deleted"). Every new-password box (sign-up `/login?mode=up`, `/reset`) now has `pw_box()` with `minlength=6` and one
  muted line "At least 6 characters"; the server checks only `len >= PW_MIN` (`pw_error()`, message `PW_NEEDS`). Supabase
  Auth has no character rules of its own (default minimum 6). Don't bring the list back unless the owner asks. `/reset`
  shows "That is already your password. Please sign in with it." when Supabase says the new password equals the old one
  (it used to say "link expired"). Sign-in has no hint. Errors re-render the form inline (`login_page()`, name and email
  kept) in plain words (`sign_err()`). Test: `tests/test_pw.py` (11).
