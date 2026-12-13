# Hindi patient guide video (45 s, 2026-12-13)

Owner's request: the whole video in very simple Hindi (voice, words on screen and the app screens), 45 seconds, a
guide that shows patients how to use every main part of the app. Everything here ran from `/tmp/claude-0/video/hi/`
(the English video's folder is `/tmp/claude-0/video/`, see `../README.md`; `lib/` and the Kokoro model come from there).

1. Start the fake backend with the Hindi sample patient and add the sample data:
   `cd tests && DEMO_NAME="रिया शर्मा" MEMB=1 NEWF=1 ./start_more.sh && python3 ../store/video/hi/seed.py`
2. `node capture_hi.js` — the 13 screens in Hindi (cookie `akl=hi`), plus `boxes.json` with each tapped button's place.
3. `python3 narrate_hi.py hf_alpha 1.0` — one voice line per step (`vo/<n>.wav`), then the timing step in the
   conversation built `narr_hi.js` / `voice_hi.wav` (intro 2.9 s, each step = its line + 0.6 s, outro 4.5 s, 45.0 s).
4. `node preview_hi.js <seconds…>` for check frames (also writes `events.json` for the sound effects),
   `python3 ../music2.py 0.6 2.9 40.5 45` (music), `python3 sfx_hi.py` (sound effects).
5. `node render_hi.js` (60 fps, 4 parts), `./make_hi.sh` → `AK-Healthcare-Hindi-guide.mp4`.

No real patient data: "रिया शर्मा" is a made-up sample patient in the test backend.
