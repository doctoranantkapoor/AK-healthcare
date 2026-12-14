"""Sound effects for the app video, made from scratch (numpy only): whooshes on screen changes, taps, pops, stamps,
shimmers on the logo. Reads hi/events.json (from the stage) and writes hi/sfx.wav (44.1 kHz stereo)."""
import json, math, wave
import numpy as np
SR = 44100
rng = np.random.default_rng(11)
db = lambda d: 10 ** (d / 20)

def svf_band(x, fc, q=0.9):
    """Chamberlin state-variable band-pass with a cutoff that can change every sample."""
    f = 2 * np.sin(np.pi * np.clip(fc, 20, SR / 6) / SR); low = band = 0.0; out = np.empty_like(x)
    for i in range(len(x)):
        high = x[i] - low - q * band; band += f[i] * high; low += f[i] * band; out[i] = band
    return out

def norm(x, peak_db):
    m = np.max(np.abs(x)) or 1.0
    return x / m * db(peak_db)

def env(n, a, d, curve=2.0):
    t = np.arange(n) / SR; e = np.where(t < a, (t / a) ** curve, np.exp(-(t - a) / d)); return e

def sweep(n, f0, f1, f2=None):
    u = np.linspace(0, 1, n)
    if f2 is None: return f0 * (f1 / f0) ** u
    return np.where(u < .5, f0 * (f1 / f0) ** (u * 2), f1 * (f2 / f1) ** ((u - .5) * 2))

def whoosh(dur=0.55, lo=380, hi=3200, end=1400, peak=-14):
    n = int(dur * SR); x = rng.standard_normal(n)
    y = svf_band(x, sweep(n, lo, hi, end), 0.7)
    u = np.linspace(0, 1, n); e = np.sin(np.pi * u) ** 1.6 * (1 - 0.3 * u)
    return norm(y * e, peak), np.linspace(0.55, -0.55, n)          # right to left, like the next screen sliding in

def whooshbig(dur=1.0):
    y, _ = whoosh(dur, 160, 4200, 900, -12); n = len(y); u = np.linspace(0, 1, n)
    sub = np.sin(2 * np.pi * np.cumsum(sweep(n, 45, 70)) / SR) * np.sin(np.pi * u) ** 2
    return norm(y + 0.5 * sub, -11), np.zeros(n)

def tick():
    n = int(0.09 * SR); t = np.arange(n) / SR
    y = np.sin(2 * np.pi * 1750 * t) * np.exp(-t / 0.018) + 0.6 * rng.standard_normal(n) * np.exp(-t / 0.002)
    return norm(y, -16), np.full(n, -0.2)

def swish():
    n = int(0.32 * SR); x = rng.standard_normal(n); y = svf_band(x, sweep(n, 1800, 6500), 1.1)
    u = np.linspace(0, 1, n); return norm(y * np.sin(np.pi * u) ** 1.2, -19), np.linspace(-0.6, 0.6, n)

def shimmer():
    n = int(1.4 * SR); L = np.zeros(n); R = np.zeros(n); t = np.arange(n) / SR
    for k in range(16):
        f = rng.uniform(2200, 7200); on = rng.uniform(0, 0.6); d = rng.uniform(0.18, 0.5); p = rng.uniform(-0.8, 0.8)
        s = np.where(t >= on, np.sin(2 * np.pi * f * (t - on)) * np.exp(-(t - on) / d), 0) * rng.uniform(.4, 1)
        L += s * (1 - p) / 2; R += s * (1 + p) / 2
    m = max(np.abs(L).max(), np.abs(R).max()); return (L / m * db(-20), R / m * db(-20))

def pop():
    n = int(0.11 * SR); t = np.arange(n) / SR; ph = 2 * np.pi * np.cumsum(sweep(n, 430, 980)) / SR
    y = np.sin(ph) * env(n, 0.002, 0.03, 1)
    return norm(y, -25), np.full(n, 0.35)                            # chips are on the right

def stamp():
    n = int(0.3 * SR); t = np.arange(n) / SR; ph = 2 * np.pi * np.cumsum(sweep(n, 150, 62)) / SR
    y = np.sin(ph) * np.exp(-t / 0.07) + 0.35 * svf_band(rng.standard_normal(n), np.full(n, 2500.0), 1.2) * np.exp(-t / 0.012)
    return norm(y, -15), np.full(n, 0.5)                             # stickers are on the right

def tap():
    n = int(0.12 * SR); t = np.arange(n) / SR
    y = 0.8 * np.sin(2 * np.pi * 2600 * t) * np.exp(-t / 0.004) + np.sin(2 * np.pi * 230 * t) * np.exp(-t / 0.03)
    return norm(y, -16), np.full(n, -0.3)                            # the phone is on the left

d = json.load(open('/tmp/claude-0/video/hi/events.json'))
N = int(math.ceil(d['total'] * SR)) + SR
L = np.zeros(N); R = np.zeros(N)
make = {'whoosh': whoosh, 'whooshbig': whooshbig, 'tick': tick, 'swish': swish, 'pop': pop, 'stamp': stamp, 'tap': tap}
cache = {}
for at, kind in d['ev']:
    if kind == 'shimmer':
        l, r = shimmer(); i = int(at * SR); L[i:i + len(l)] += l; R[i:i + len(r)] += r; continue
    if kind == 'whoosh':                                             # whooshes start a little early so the peak meets the slide
        y, pan = whoosh(); i = int((at - 0.05) * SR)
    else:
        if kind not in cache: cache[kind] = make[kind]()
        y, pan = cache[kind]; i = int(at * SR)
    if kind == 'whooshbig': i = int((at - 0.35) * SR)
    i = max(0, i); y = y[:N - i]; pan = pan[:len(y)]
    L[i:i + len(y)] += y * np.sqrt((1 - pan) / 2) * 1.414; R[i:i + len(y)] += y * np.sqrt((1 + pan) / 2) * 1.414

# 2026-12-14: the medicine step plays the app's own siren quietly (police wail, then ambulance hi-lo) until the tap on "दवा ले ली"
nj = json.load(open('/tmp/claude-0/video/hi/narr_hi.json')); KEYS = ['signup', 'home', 'doctor', 'slot', 'callbook', 'pay', 'meds']; MI = KEYS.index('meds')
HK = nj.get('HK', 0); st = HK + nj['INTRO'] + sum(nj['durs'][:MI]); tapt = st + min(nj['durs'][MI] - 0.95, 3.0); a0 = st + 0.35
n = int((tapt - a0) * SR); t = np.arange(n) / SR
f = np.where(t % 3.0 < 1.5, 650 + 650 * np.sin(np.pi * (t % 1.5) / 1.5) ** 2, np.where((t * 2.5).astype(int) % 2 == 0, 960.0, 770.0))
y = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * 0.35 + np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.65
y = svf_band(y, np.full(n, 1100.0), 0.5) + 0.4 * y
e = np.minimum(1, t / 0.3) * np.minimum(1, (len(t) - np.arange(n)) / (0.06 * SR)); y = norm(y * e, -27)
i = int(a0 * SR); L[i:i + n] += y * 0.9; R[i:i + n] += y * 0.9
print('siren', round(a0, 2), '->', round(tapt, 2))
if HK:  # the opening hook: the same siren, quieter, while the alarm phone is in the middle
    a0 = nj['P'][1] + 0.25; n = int(min(nj['P'][2] - 0.15 - a0, 3.2) * SR); t = np.arange(n) / SR  # owner's line 20 is long: a short siren only
    f = np.where(t % 3.0 < 1.5, 650 + 650 * np.sin(np.pi * (t % 1.5) / 1.5) ** 2, np.where((t * 2.5).astype(int) % 2 == 0, 960.0, 770.0))
    y = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * 0.35 + np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.65
    y = svf_band(y, np.full(n, 1100.0), 0.5) + 0.4 * y
    e = np.minimum(1, t / 0.25) * np.minimum(1, (n - np.arange(n)) / (0.15 * SR)); y = norm(y * e, -29)
    i = int(a0 * SR); L[i:i + n] += y * 0.9; R[i:i + n] += y * 0.9; print('hook siren', round(a0, 2), round(n / SR, 2))
L = L[:int(d['total'] * SR)]; R = R[:int(d['total'] * SR)]
m = max(np.abs(L).max(), np.abs(R).max()); print('peak', round(20 * np.log10(m), 1), 'dBFS', 'events', len(d['ev']))
if m > 0.95: L, R = L / m * 0.95, R / m * 0.95
out = (np.stack([L, R], 1) * 32767).astype('<i2')
with wave.open('/tmp/claude-0/video/hi/sfx.wav', 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(out.tobytes())
