# Hindi patient guide video (45 s, 2026-12-13)

Owner's request: the whole video in very simple Hindi (voice, words on screen and the app screens), 45 seconds, a
guide that shows patients how to use every main part of the app. Same day, later: say "अकाउंट" (not "खाता"), leave
out "ask the AI" and say instead "any question: record it and send it to the doctor; the doctor will make time and
answer" (the chat with the 🎤 button; it opens after the visit, so the screen says that too), and make a version that
fills a TV or laptop screen. So there are two files with the same sound:

- `AK-Healthcare-Hindi-guide.mp4`: 1080×1920 (phones), from `stage_hi.html`
- `AK-Healthcare-Hindi-guide-TV-laptop.mp4`: 1920×1080 (TV, laptop, computer), from `stage_tv.html`
  (step title on the left, phone in the middle, the tips on the right)

12 steps: account, home, doctor, pay, video call, doctor's notes, medicines, BP and sugar, ask the doctor (voice
message), emergency card, medicine shops, family. Everything ran from `/tmp/claude-0/video/hi/` (the English video's
folder is `/tmp/claude-0/video/`, see `../README.md`; `lib/` and the Kokoro model come from there).

1. Start the fake backend with the Hindi sample patient and add the sample data:
   `cd tests && DEMO_NAME="रिया शर्मा" MEMB=1 NEWF=1 ./start_more.sh && python3 ../store/video/hi/seed.py`
2. `node capture_hi.js` — the screens in Hindi (cookie `akl=hi`), plus `boxes.json` with each tapped button's place.
   The chat is captured as the phone shows it (between the header and the tabs) so the 🎤 button is in the picture.
3. `python3 narrate_hi.py hf_alpha 1.0` — one voice line per step (`vo/<n>.wav`), then `python3 build_hi.py` makes
   `narr_hi.js` and `voice_hi.wav` (intro 2.9 s, each step = its line + an equal gap, outro from 40.5 s, 45.0 s).
4. `node preview_hi.js <seconds…>` / `node preview_tv.js <seconds…>` for check frames (`preview_hi.js` also writes
   `events.json` for the sound effects), `python3 ../music2.py 0.6 2.9 40.5 45` (music), `python3 sfx_hi.py`.
5. `node render_hi.js && ./make_hi.sh` (phone), then `node render_tv.js && ./make_tv.sh` (TV/laptop; reuses `mix.wav`).

No real patient data: "रिया शर्मा" is a made-up sample patient in the test backend.
