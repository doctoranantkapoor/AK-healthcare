"""Timing for the 13-step Hindi guide: scene lengths from the voice clips, the voice track, and narr_hi.js for the stages."""
import json, numpy as np, soundfile as sf
from PIL import Image
KEYS = ['signup', 'home', 'doctor', 'callbook', 'pay', 'video', 'notes', 'meds', 'vitals', 'chat', 'card', 'shops', 'family']
INTRO, OUT_AT, TOTAL, LEAD = 2.9, 47.6, 52.1, 0.2  # 13 steps (owner 2026-12-13: book by phone too)
d = json.load(open('vo/durs.json'))
steps = d[1:-1]; assert len(steps) == len(KEYS)
gap = (OUT_AT - INTRO - sum(steps)) / len(steps)
durs = [round(x + gap, 4) for x in steps]
clips = [[0, 0.32]]; t = INTRO
for i, x in enumerate(durs): clips.append([i + 1, round(t + LEAD, 3)]); t += x
clips.append([len(d) - 1, round(OUT_AT + 0.6, 3)])
H = {k: round(Image.open(f'shots/{k}-full.png').size[1] / 3) for k in KEYS}
B = json.load(open('boxes.json')); B = {k: B[k] for k in KEYS}
N = {"INTRO": INTRO, "durs": durs, "OUT_AT": round(t, 4), "TOTAL": TOTAL, "H": H, "B": B}
json.dump(dict(N, clips=clips, gap=round(gap, 3)), open('narr_hi.json', 'w'), ensure_ascii=False)
open('narr_hi.js', 'w').write('window.NARR=' + json.dumps(N) + ';')
sr = sf.info('vo/0.wav').samplerate; out = np.zeros(int(TOTAL * sr), np.float32)
for i, at in clips:
    a, _ = sf.read(f'vo/{i}.wav', dtype='float32'); s = int(at * sr); out[s:s + len(a)] += a[:len(out) - s]
sf.write('voice_hi.wav', out, sr)
print('gap', round(gap, 3), 'OUT_AT', N['OUT_AT'], 'clips', clips)
