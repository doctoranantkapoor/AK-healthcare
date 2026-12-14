"""Timing for the 14-step Hindi guide (logo, then "our doctors" with both photos, then the steps): scene lengths from the voice clips, the voice track, and narr_hi.js for the stages."""
import json, numpy as np, soundfile as sf
from PIL import Image
KEYS = ['signup', 'home', 'doctor', 'slot', 'callbook', 'pay', 'video', 'notes', 'meds', 'vitals', 'chat', 'card', 'shops', 'family']
DOC_AT, LEAD = 2.9, 0.2
STEP_X = 7.4  # 2026-12-14: new step 'slot' (tap a free day, then a free time) at the same pace  # owner 2026-12-14: the two doctors' photos in the video -> their own scene after the logo
d = json.load(open('vo/durs.json'))
INTRO = round(DOC_AT + 0.3 + d[1] + 0.75, 2)  # the doctors' line, then the app tour
OUT_AT = round(INTRO + 44.7 + STEP_X, 2)
T2 = 0.6  # owner 2026-12-14 night: the gold line 'अब अपॉइंटमेंट लेना हुआ और आसान, एके हेल्थकेयर में' moved from the end to the start (hook)
TOTAL = round(OUT_AT + T2 + d[17] + 1.0, 2)  # owner 2026-12-14: end line 'आज ही इस ऐप का इस्तेमाल करें' (no 'free'), a little longer
steps = d[2:16]; assert len(steps) == len(KEYS)
# owner 2026-12-14: an opening hook before the logo (the queue problem, then three real features). Clips 18-21; the main film starts at HK.
A_END = round(0.3 + d[18] + 0.15, 3); G = round(A_END + 0.3, 3); V19 = round(G + d[16] + 0.2, 3); P1 = round(V19 + 0.05, 3)
P2 = round(V19 + d[19] + 0.12, 3); P3 = round(P2 + d[20] + 0.12, 3)
HK = round(P3 + d[21] + 0.45, 2)
gap = (OUT_AT - INTRO - sum(steps)) / len(steps)
durs = [round(x + gap, 4) for x in steps]
clips = [[0, 0.32], [1, DOC_AT + 0.3]]; t = INTRO
for i, x in enumerate(durs): clips.append([i + 2, round(t + LEAD, 3)]); t += x
clips.append([17, round(OUT_AT + T2, 3)])
clips = [[18, 0.3], [16, G], [19, V19], [20, P2], [21, P3]] + [[i, round(at + HK, 3)] for i, at in clips]
H = {k: round(Image.open(f'shots/{k}-full.png').size[1] / 3) for k in KEYS}
B = json.load(open('boxes.json')); B = {k: B[k] for k in KEYS}
N = {"DOC_AT": DOC_AT, "INTRO": INTRO, "durs": durs, "OUT_AT": round(t, 4), "TOTAL": TOTAL, "T2": T2, "H": H, "B": B}
json.dump(dict(N, clips=clips, gap=round(gap, 3), HK=HK, A_END=A_END, G=G, P=[P1, P2, P3]), open('narr_hi.json', 'w'), ensure_ascii=False)
open('hook_narr.js', 'w').write('window.HKN=' + json.dumps({"HK": HK, "A_END": A_END, "G": G, "P": [P1, P2, P3]}) + ';')
open('narr_hi.js', 'w').write('window.NARR=' + json.dumps(N) + ';')
sr = sf.info('vo/0.wav').samplerate; out = np.zeros(int((HK + TOTAL) * sr), np.float32)
for i, at in clips:
    a, _ = sf.read(f'vo/{i}.wav', dtype='float32'); s = int(at * sr); out[s:s + len(a)] += a[:len(out) - s]
sf.write('voice_hi.wav', out, sr)
print('gap', round(gap, 3), 'OUT_AT', N['OUT_AT'], 'HK', HK, 'A_END', A_END, 'P', [P1, P2, P3], 'film', round(HK + TOTAL, 2), 'clips', clips)
