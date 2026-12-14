"""Energetic, hopeful background music for the AK Healthcare video, made from scratch with numpy (no samples, no copyright).
Shape: tense build under the hook -> impact when the logo bursts in -> airy intro with a riser -> beat drop when the app
tour starts -> full groove (kick, claps, hats, bass, plucks, pad) -> impact and a warm final chord for the end screen.
Usage: python3 music2.py HOOK INTRO OUT_AT TOTAL"""
import sys, wave
import numpy as np

HOOK, INTRO, OUT_AT, TOTAL = map(float, sys.argv[1:5])
LIFT = float(sys.argv[5]) if len(sys.argv) > 5 else None  # 2026-12-14: optional lift inside a long hook (the answer after the problem)
SR, BPM = 44100, 112
beat = 60 / BPM; bar = 4 * beat
n = int(SR * TOTAL); mix = np.zeros((n, 2))
rng = np.random.default_rng(11)


def mtof(m): return 440.0 * 2 ** ((m - 69) / 12)


def tt(length): return np.arange(int(length * SR)) / SR


def adsr(length, a, d, s, r):
    L = int(length * SR); e = np.full(L, s, float)
    A, D, R = max(int(a * SR), 1), max(int(d * SR), 1), int(r * SR)
    e[:A] = np.linspace(0, 1, A)[:L]
    if A < L: e[A:A + D] = np.linspace(1, s, D)[:len(e[A:A + D])]
    if 0 < R < L: e[-R:] *= np.linspace(1, 0, R)
    return e


def add(start, sig, pan=0.0, gain=1.0):
    i = int(start * SR)
    if i >= n or i + len(sig) <= 0: return
    if i < 0: sig = sig[-i:]; i = 0
    j = min(n, i + len(sig)); l, r = np.sqrt(0.5 * (1 - pan)), np.sqrt(0.5 * (1 + pan))
    mix[i:j, 0] += sig[:j - i] * l * gain; mix[i:j, 1] += sig[:j - i] * r * gain


def smooth(x, k):  # simple low-pass (moving average)
    if k <= 1: return x
    return np.convolve(x, np.ones(k) / k, mode="same")


def saw(f, t):  # soft band-limited-ish saw from a few harmonics
    return sum(np.sin(2 * np.pi * f * h * t) / h for h in range(1, 7))


def pad(notes, length):
    t = tt(length); s = np.zeros_like(t)
    for m in notes:
        for det in (-0.08, 0.0, 0.08):
            s += saw(mtof(m) * 2 ** (det / 12), t) * 0.35
    return smooth(s / (len(notes) * 3), 9) * adsr(length, 0.6, 0.4, 0.85, 0.8)


def pluck(m, length=0.45, bright=1.0):
    t = tt(length); f = mtof(m)
    s = np.sin(2 * np.pi * f * t) * np.exp(-t * 7) + 0.5 * bright * np.sin(2 * np.pi * 2 * f * t) * np.exp(-t * 11) \
        + 0.2 * bright * np.sin(2 * np.pi * 3 * f * t) * np.exp(-t * 16)
    return s * adsr(length, 0.003, 0.05, 1, 0.06)


def bass(m, length):
    t = tt(length); f = mtof(m)
    s = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * 2 * f * t) + 0.12 * np.sin(2 * np.pi * 3 * f * t)
    return np.tanh(1.6 * s) * adsr(length, 0.005, 0.12, 0.75, 0.05)


def kick():
    t = tt(0.32); f = 48 + 120 * np.exp(-t * 32)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 8.5) + 0.25 * np.exp(-t * 300) * rng.standard_normal(len(t))


def clap():
    t = tt(0.22); s = np.zeros_like(t)
    for off in (0.0, 0.011, 0.022):
        k = int(off * SR); seg = rng.standard_normal(len(t) - k) * np.exp(-np.arange(len(t) - k) / SR * 28)
        s[k:] += seg
    s = s - smooth(s, 12)  # take the lows out
    return s * 0.5


def hat(open_=False):
    t = tt(0.25 if open_ else 0.05); s = rng.standard_normal(len(t)); s = s - smooth(s, 4)
    return s * np.exp(-t * (14 if open_ else 70)) * 0.45


def boom(length=2.5):
    t = tt(length); f = 38 + 60 * np.exp(-t * 6)
    low = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 1.8)
    crash = rng.standard_normal(len(t)); crash = (crash - smooth(crash, 3)) * np.exp(-t * 2.2) * 0.35
    return low + crash


def riser(length):
    t = tt(length); x = rng.standard_normal(len(t)); out = np.zeros_like(x); steps = 24; L = len(x) // steps
    for k in range(steps):  # brighter and louder as it rises
        seg = x[k * L:(k + 1) * L]; w = max(1, int(40 * (1 - k / steps)) + 1)
        out[k * L:(k + 1) * L] = seg - smooth(seg, w) * (k / steps)
    tone = np.sin(2 * np.pi * np.cumsum(200 + 900 * (t / length) ** 2) / SR) * 0.25
    return (out * 0.5 + tone) * (t / length) ** 2


CH = [(48, [60, 64, 67]), (43, [59, 62, 67]), (45, [60, 64, 69]), (41, [60, 65, 69])]  # C G Am F (root for the bass)
# ---- hook: ticking hats, low drone, a rising swell
for k in range(int(HOOK / (beat / 2))):
    add(k * beat / 2, hat(), pan=0.3 if k % 2 else -0.3, gain=0.10 + 0.06 * (k % 2 == 0))
d = tt(HOOK + 0.3)
add(0, (np.sin(2 * np.pi * 55 * d) * 0.5 + np.sin(2 * np.pi * 82.4 * d) * 0.3) * np.minimum(d / 1.5, 1) * 0.35)
add(0.2, riser(HOOK - 0.5), gain=0.22)
for k, m in enumerate([72, 76, 79, 76, 72, 76, 79, 84]):
    add(0.15 + k * (HOOK - 0.6) / 8, pluck(m, 0.4, 0.6), pan=(-0.4 if k % 2 else 0.4), gain=0.10)
if LIFT:  # a soft hit and a warm chord when the hook turns from the problem to the answer
    add(LIFT - 0.1, boom(1.6), gain=0.22)
    for b in range(int((HOOK - LIFT) / bar) + 1):  # 2026-12-14 night: the hook is ~30 s now, so the chords move (C G Am F) instead of one long chord
        st = LIFT - 0.05 + b * bar; root, ch = CH[b % 4]; ln = min(bar + 0.4, HOOK - st)
        if ln <= 0.3: break
        add(st, pad(ch, ln), gain=0.32)
        for k in range(8):
            if st + k * beat / 2 > HOOK - 0.4: break
            add(st + k * beat / 2, pluck(ch[k % 3] + 12 + (12 if k in (3, 7) else 0)), pan=(-0.35 if k % 2 else 0.35), gain=0.08)
# ---- impact on the red burst, airy intro with plucks, riser into the drop
add(HOOK - 0.25, boom(3.0), gain=0.55)
for b in range(int((INTRO - HOOK) / bar) + 1):
    st = HOOK - 0.25 + b * bar; root, ch = CH[b % 4]
    add(st, pad(ch, bar + 0.4), gain=0.5)
    for k in range(8):
        add(st + k * beat / 2, pluck(ch[k % 3] + 12 + (12 if k in (3, 7) else 0)), pan=(-0.35 if k % 2 else 0.35), gain=0.14)
add(INTRO - 2.2, riser(2.2), gain=0.28)
# ---- the groove from INTRO to OUT_AT
bars = int((OUT_AT - INTRO) / bar) + 1
for b in range(bars):
    st = INTRO + b * bar
    if st >= OUT_AT: break
    root, ch = CH[b % 4]; quiet = b % 16 in (14, 15)  # a short breather every 16 bars
    add(st, pad(ch, bar + 0.4), gain=0.32)
    for k in range(4):
        tk = st + k * beat
        if tk >= OUT_AT: break
        if not quiet or k < 2: add(tk, kick(), gain=0.42)
        if k in (1, 3): add(tk, clap(), pan=0.05, gain=0.26)
        add(tk + beat / 2, hat(open_=(k == 3)), pan=0.25, gain=0.16)
        add(tk + beat / 4, hat(), pan=-0.25, gain=0.07); add(tk + 3 * beat / 4, hat(), pan=-0.25, gain=0.07)
        add(tk, bass(root - 12 + (12 if k == 2 else 0), beat * 0.9), gain=0.30)
    arp = [ch[0] + 12, ch[1] + 12, ch[2] + 12, ch[1] + 24, ch[2] + 12, ch[1] + 12, ch[0] + 24, ch[2] + 12]
    for k, m in enumerate(arp):
        if st + k * beat / 2 < OUT_AT: add(st + k * beat / 2, pluck(m), pan=(-0.4 if k % 2 else 0.4), gain=0.12)
    if b % 8 == 0: add(st, hat(True) * 2.2, pan=0.0, gain=0.25)  # crash every 8 bars
    if b % 8 == 7: add(st + bar - 1.0, riser(1.0), gain=0.14)
# ---- end screen: impact, a warm final chord, gentle plucks
add(OUT_AT - 0.1, boom(3.0), gain=0.5)
add(OUT_AT - 0.1, pad([60, 64, 67, 72], TOTAL - OUT_AT + 0.2), gain=0.55)
add(OUT_AT - 0.1, bass(36, TOTAL - OUT_AT), gain=0.22)
for k, m in enumerate([72, 76, 79, 84, 79, 76, 79, 84, 88]):
    add(OUT_AT + 0.3 + k * 0.42, pluck(m, 0.8), pan=(-0.3 if k % 2 else 0.3), gain=0.12)
# ---- stereo room, gentle glue, fades
out = mix.copy()
for dly, g in ((0.029, 0.22), (0.051, 0.18), (0.083, 0.13), (0.127, 0.09)):
    k = int(dly * SR)
    out[k:, 0] += mix[:-k, 1] * g; out[k + int(0.006 * SR):, 1] += mix[:-k - int(0.006 * SR), 0] * g
out = np.tanh(out * 1.6) / 1.6
fi, fo = int(0.05 * SR), int(3.0 * SR)
out[:fi] *= np.linspace(0, 1, fi)[:, None]; out[-fo:] *= np.linspace(1, 0, fo)[:, None]
out = out / np.max(np.abs(out)) * 0.89
with wave.open("/tmp/claude-0/video/music2.wav", "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((out * 32767).astype("<i2").tobytes())
print("music2", TOTAL, "s")
