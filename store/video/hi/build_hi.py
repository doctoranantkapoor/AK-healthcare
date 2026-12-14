"""Timing for the 14-step Hindi guide (logo, then "our doctors" with both photos, then the steps): scene lengths from the voice clips, the voice track, and narr_hi.js for the stages."""
import json, numpy as np, soundfile as sf
from PIL import Image
KEYS = ['signup', 'home', 'doctor', 'slot', 'callbook', 'pay', 'video', 'notes', 'meds', 'vitals', 'chat', 'card', 'shops', 'family']
DOC_AT, LEAD = 2.9, 0.2
STEP_X = 7.4  # 2026-12-14: new step 'slot' (tap a free day, then a free time) at the same pace  # owner 2026-12-14: the two doctors' photos in the video -> their own scene after the logo
d = json.load(open('vo/durs.json'))
INTRO = round(DOC_AT + 0.3 + d[1] + 0.75, 2)  # the doctors' line, then the app tour
OUT_AT = round(INTRO + 44.7 + STEP_X, 2)
T2 = round(0.6 + d[-2] + 0.4, 2)  # owner 2026-12-14: 'अब अपॉइंटमेंट लेना हुआ और आसान, एके हेल्थकेयर में' first, then the old end line
TOTAL = round(OUT_AT + T2 + d[-1] + 1.0, 2)  # owner 2026-12-14: end line 'आज ही इस ऐप का इस्तेमाल करें' (no 'free'), a little longer
steps = d[2:-2]; assert len(steps) == len(KEYS)
gap = (OUT_AT - INTRO - sum(steps)) / len(steps)
durs = [round(x + gap, 4) for x in steps]
clips = [[0, 0.32], [1, DOC_AT + 0.3]]; t = INTRO
for i, x in enumerate(durs): clips.append([i + 2, round(t + LEAD, 3)]); t += x
clips.append([len(d) - 2, round(OUT_AT + 0.6, 3)]); clips.append([len(d) - 1, round(OUT_AT + T2, 3)])
H = {k: round(Image.open(f'shots/{k}-full.png').size[1] / 3) for k in KEYS}
B = json.load(open('boxes.json')); B = {k: B[k] for k in KEYS}
N = {"DOC_AT": DOC_AT, "INTRO": INTRO, "durs": durs, "OUT_AT": round(t, 4), "TOTAL": TOTAL, "T2": T2, "H": H, "B": B}
json.dump(dict(N, clips=clips, gap=round(gap, 3)), open('narr_hi.json', 'w'), ensure_ascii=False)
open('narr_hi.js', 'w').write('window.NARR=' + json.dumps(N) + ';')
sr = sf.info('vo/0.wav').samplerate; out = np.zeros(int(TOTAL * sr), np.float32)
for i, at in clips:
    a, _ = sf.read(f'vo/{i}.wav', dtype='float32'); s = int(at * sr); out[s:s + len(a)] += a[:len(out) - s]
sf.write('voice_hi.wav', out, sr)
print('gap', round(gap, 3), 'OUT_AT', N['OUT_AT'], 'clips', clips)
