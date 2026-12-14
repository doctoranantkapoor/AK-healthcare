"""Makes public/sounds/ak-medicine-alarm.mp3: the AK Healthcare medicine alarm (owner 2026-12-14: "like the ambulance
sound, or the police car"). Made from scratch (no recording): 3 s of a rising-and-falling wail like a police car,
then 3 s of a two-tone "dee-daa" like an ambulance. The app plays the same pattern in the browser (ALARM_JS); this
file is for phones whose notification sound the patient sets by hand (Android). Run: python3 scripts/make_alarm_sound.py"""
import os, subprocess, tempfile, wave
import numpy as np

SR = 44100


def square(phase):
    """A band-limited square wave (odd harmonics up to about 5 kHz): the hard edge of a real siren, without hiss."""
    out = np.zeros_like(phase)
    for k in range(1, 12, 2):
        out += np.sin(k * phase) / k
    return out * (4 / np.pi)


def tone(freq):
    phase = 2 * np.pi * np.cumsum(freq) / SR  # phase follows the changing pitch, so the sweep has no clicks
    return square(phase)


t1 = np.arange(int(3.0 * SR)) / SR
wail = tone(650 + 650 * (0.5 - 0.5 * np.cos(2 * np.pi * t1 / 1.5)))      # 650 → 1300 → 650 Hz, twice
t2 = np.arange(int(3.0 * SR)) / SR
hilo = tone(np.where((t2 // 0.375) % 2 == 0, 960.0, 770.0))               # dee-daa, 4 times
x = np.concatenate([wail, hilo]) * 0.55
fade = int(0.02 * SR)
x[:fade] *= np.linspace(0, 1, fade); x[-fade:] *= np.linspace(1, 0, fade)
x = np.clip(x, -0.98, 0.98)

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = os.path.join(root, "public", "sounds", "ak-medicine-alarm.mp3")
with tempfile.TemporaryDirectory() as d:
    w = os.path.join(d, "a.wav")
    with wave.open(w, "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(SR)
        f.writeframes((x * 32767).astype("<i2").tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", w, "-codec:a", "libmp3lame", "-b:a", "96k",
                    "-metadata", "title=AK Healthcare medicine alarm", out], check=True)
print(out, os.path.getsize(out), "bytes")
