# Hindi patient guide video (81 s with the opening, 14 steps; first made 2026-12-13, updated 2026-12-14)

Owner's request: the whole video in very simple Hindi (voice, words on screen and the app screens), 45 seconds, a
guide that shows patients how to use every main part of the app. Same day, later: say "अकाउंट" (not "खाता"), leave
out "ask the AI" and say instead "any question: record it and send it to the doctor; the doctor will make time and
answer" (the chat with the 🎤 button; it opens after the visit, so the screen says that too), and make a version that
fills a TV or laptop screen. Update 2026-12-13/14: "you can also book from the app, and call 9415232231 to get an
appointment" and "add the photos I sent you": a new step 4 (`callbook`: both doctors with their photos and the new
fees, then the phone number with a call button; the screen is the app's own page with that card put in by
`capture_hi.js`), the number on the end screen too, and step 3 shows the two doctors' photos as big cards (`ph/`
holds copies of `public/photos/*.jpg`). The number is only in this video: the app itself never shows it.
2026-12-14, owner: "the two photos of the doctors should be in the video": a full-screen "हमारे डॉक्टर" scene
right after the logo (2.9–9.15 s, own voice line) with both photos large (`ph/anil_big.jpg`, `ph/sid_big.jpg`, the
1000 px crops), names and roles, and both photos small next to the phone number on the end screen.
So there are two files with the same sound:

- `AK-Healthcare-Hindi-guide.mp4`: 1080×1920 (phones), from `stage_hi.html`
- `AK-Healthcare-Hindi-guide-TV-laptop.mp4`: 1920×1080 (TV, laptop, computer), from `stage_tv.html`
  (step title on the left, phone in the middle, the tips on the right)

14 steps: account, home, doctor, pick a day and time (today, tomorrow or the day after; 11 AM to 1 PM or 3 to 5 PM), book by app or phone, pay, video call, doctor's notes, medicines, BP and sugar, ask the doctor (voice
message), emergency card, medicine shops, family. Everything ran from `/tmp/claude-0/video/hi/` (the English video's
folder is `/tmp/claude-0/video/`, see `../README.md`; `lib/` and the Kokoro model come from there).

1. Start the fake backend with the Hindi sample patient and add the sample data:
   `cd tests && DEMO_NAME="रिया शर्मा" MEMB=1 NEWF=1 ./start_more.sh && python3 ../store/video/hi/seed.py`
2. `node capture_hi.js` — the screens in Hindi (cookie `akl=hi`), plus `boxes.json` with each tapped button's place.
   The chat is captured as the phone shows it (between the header and the tabs) so the 🎤 button is in the picture.
3. `python3 narrate_hi.py hf_alpha 1.0` — one voice line per step (`vo/<n>.wav`), then `python3 build_hi.py` makes
   `narr_hi.js` and `voice_hi.wav` (logo 0–2.9 s, doctors 2.9–9.15 s, each step = its line + an equal gap, outro from 61.25 s, 71.4 s: first the gold line, then the old end line).
   Before step 4 copy the photos: `mkdir -p ph && cp <repo>/public/photos/{anil,sid}.jpg ph/`, plus larger square
   crops of the owner's originals as `ph/anil_big.jpg` and `ph/sid_big.jpg` (about 1000 px) for the doctors scene.
4. `node preview_hi.js <seconds…>` / `node preview_tv.js <seconds…>` for check frames (`preview_hi.js` also writes
   `events.json` for the sound effects), `python3 ../music2.py 14.59 23.14 75.24 80.99 3.35 && cp ../music2.wav music_hi.wav` (music: HK + 0.6, INTRO + HK,
   OUT_AT + HK, TOTAL + HK, and the lift when the opening turns to the answer), `python3 sfx_hi.py`.
5. `node render_hi.js && ./make_hi.sh` (phone), then `node render_tv.js && ./make_tv.sh` (TV/laptop; reuses `mix.wav`).

No real patient data: "रिया शर्मा" is a made-up sample patient in the test backend.

2026-12-14 (owner: "If you are making any changes in the app, then add these changes in the video"): step 4 "दिन और समय
चुनें" shows Dr. Anil's page with tomorrow picked (`capture_hi.js` taps the second day; `seed.py` books 11:30 AM and
3:30 PM tomorrow for another sample patient so two times are crossed out), then the same page after a tap
(`slot-after.png`). The end screen says "आज ही इस ऐप का इस्तेमाल करें" (no "मुफ़्त"); the video-call step tells
patients to tap "Allow" when the phone asks.

2026-12-14, evening: **new colours and a new end line.** The app moved to wine red with small marigold highlights and a
logo with a white leaf (see "Design" in CLAUDE.md), so both stages use the wine colours and `../lib/icon.png` is the new
512 px icon (`public/icon-512.png`). Owner: "add this line: अब अपॉइंटमेंट लेना हुआ और आसान, एके हेल्थकेयर में": voice
line 16 in `narrate_hi.py` (the old end line is now 17), shown in gold (`#ot0`, `#FFD27A`) on the end screen above
"आज ही इस ऐप का इस्तेमाल करें"; `build_hi.py` adds `T2` (when the second end line starts) and the video is 71.4 s.
The medicines step shows the alarm screen with the patient's name. `capture_hi.js` hides the in-app "Medicine time"
pop-up (`#dose-bn`), which appears when screens are captured in the evening. The opening screen says "14 स्टेप".

2026-12-14, night: **an opening that makes people curious** (owner: "our video should attract people to our app ...
they think 'what kind of app is this, let's try it once'"). `hook_hi.js` (loaded at the end of both stages, with
`hook_narr.js` from `build_hi.py`) plays 9.9 s before the logo and moves the rest of the film later by `HK`:
a ticking clock and a long queue, "डॉक्टर को दिखाने के लिए / घंटों लाइन में?" with three pains (लंबा सफ़र,
किराया-भाड़ा, काम की छुट्टी) and "लाइन" struck through; a wine circle opens to "अब घर बैठे" and three real screens
pop in: a video call with Dr. Anil (drawn like the app's call page, with the recording label), the medicine alarm with
the patient's name, and the doctor chat with the 🎤 button; then "ये सब, एक ही ऐप में" and a white flash into the
logo. Voice lines 18–21 in `narrate_hi.py` (speed 1.1). The music gets a soft lift at the turn (5th argument of
`music2.py`), the sound effects a quiet siren under the alarm phone. Everything in it is a real feature of the app.

Same night, owner: "the yellow line at the end should come at the starting": the gold line "अब अपॉइंटमेंट लेना हुआ
और आसान, एके हेल्थकेयर में" (voice clip 16) left the end screen (back to the earlier end layout: logo, "आज ही इस ऐप का
इस्तेमाल करें", site, QR, features, phone number) and now comes right after the queue question: the wine circle opens
on the logo and the gold line, big, while it is spoken (`G` in `hook_narr.js`), then the line moves to the top and the
three phones come in. Line 19 became "घर बैठे, वीडियो कॉल।" (the gold line already says "अब"). Opening 14 s, film 81 s.

Later that night the owner sent his own lines (spelling corrected) and asked to remove: the queue line ("घंटों लाइन
में"), "घर बैठे वीडियो कॉल", "बोलकर सवाल पूछें", the steps "समय पर वीडियो कॉल शुरू करें" and "डॉक्टर का पर्चा ऐप में
मिलेगा", and the whole chat/question step. Now the film **opens on the gold line** with the logo (already there in the
first frame), then his lines 19–22 (speed 1.08), each with a real screen: "अपॉइंटमेंट लेने के लिए, ए के हेल्थ केयर ऐप
का इस्तेमाल करें" (the doctor page's time picker, a tap turns "दोपहर 12:00" wine), "इस ऐप में कई सुविधाएँ मिलेंगी, जैसे कि
दवाई समय पर लेने के लिए, याद दिलाएगा" (the alarm with the patient's name, a short quiet siren), "आप ऐप की मदद से भी
अपॉइंटमेंट ले सकते हैं, या फिर इस नंबर पर कॉल करके, जिससे आपके समय की बचत होगी" (the call screen with 94152 32231, a tap,
"आपके समय की बचत"), "ए के हेल्थ केयर में, बहुत सारी सुविधाएँ उपलब्ध हैं, जैसे कि एक्स-रे, अल्ट्रासाउंड, आदि" (four tiles:
एक्स-रे, अल्ट्रासाउंड, दाँतों का इलाज, डॉक्टर से जाँच, the first two light up when spoken; "कपूर क्लिनिक · पलिया कलाँ":
these are the clinic's, from its registration board). The guide has **11 steps** (`KEYS`/`VO` in `build_hi.py`; no
video-call, prescription or chat step; the end screen no longer lists "डॉक्टर को मैसेज"). Dr. Anil is **एमडी (मेडिसिन)**
(owner) on the doctors scene, in the voice ("डॉक्टर अनिल कपूर, एम डी मेडिसिन") and in the recaptured screens. The hook
music now moves through C G Am F (`music2.py`, LIFT). Opening 29 s, film 85 s; music args `29.73 39.44 79.2 84.95 0.1`.

2026-12-27: **108 and closed on Sunday.** The emergency-card screen was recaptured with "108 पर कॉल करें" and its caption
says "एक टैप में 108 पर कॉल" (`node capture_hi.js card`). Then the clinic closed on Sunday in the app (owner): step 4 was
recaptured (`node capture_hi.js slot`; today's tile says "बंद" on a Sunday, and the note under "दिन चुनें" says "रविवार
को क्लिनिक बंद रहता है।"), and its third chip says "रविवार को क्लिनिक बंद" instead of "कटे हुए समय पहले से बुक हैं" (the
crossed-out times still show on the screen). `seed.py` now books its two taken times with `ok=1`, because a clinic
visit first shows the "Check your booking" step (since 21 Dec). The voice and timing did not change, so only
`python3 build_hi.py` (new page heights and tap boxes), `python3 sfx_hi.py`, then render and make were run again.

2026-12-28 night (owner: "Yes, fix both and send the videos"): two screens no longer matched the app. **Step 6** said
"ऑनलाइन पैसे दें" (pay online first), but since 15 Dec a clinic visit is paid in cash at the clinic and a video call by a
QR code on WhatsApp. Step 6 is now **"बुकिंग पक्की करें"**: the "Check your booking" page (`capture_hi.js` posts a clinic
visit with Dr. Anil at 12:00 without `ok=1`; the date is shown as Mon 28 Dec, the day step 4 picks) with a tap on
"✓ बुकिंग पक्की करें", chips "क्लिनिक विज़िट: पैसे क्लिनिक पर, कैश में" and "वीडियो कॉल: व्हाट्सऐप QR से पैसे दें", and voice
line 7 "बुकिंग पक्की करें। पैसे ऐप में नहीं, क्लिनिक को दें।" (3.36 s; the film is 86 s, music args
`29.73 39.44 80.25 86.0 0.1`). **Step 3**'s doctor page was recaptured (its chest-pain line says 108, it said 112). The
phone-booking card (step 5 and the opening) now says "डॉक्टर चुनें, समय चुनें, बुकिंग पक्की करें।" (it said "ऑनलाइन पैसे दें").
Run: `node capture_hi.js doctor,callbook,pay`, `python3 narrate_hi.py hf_alpha 1.0 7`, `python3 build_hi.py`, the
previews, music, `sfx_hi.py`, then render and make both.
Later the same night (owner: "Anil Kapoor is Dr. Anil Kapoor and Siddharth Kapoor is Dr. Siddharth Kapoor"): voice line 1
said "...और दाँतों के डॉक्टर, सिद्धार्थ कपूर" (no "डॉक्टर" right before his name). It is now "हमारे डॉक्टर: डॉक्टर अनिल कपूर, एम डी
मेडिसिन, और डॉक्टर सिद्धार्थ कपूर, दाँतों के डॉक्टर।" (7.0 s). Film 86.64 s; music args `29.73 40.08 80.89 86.64 0.1`. Every
name on screen already has "डॉ.".
