"""Voice-over for the AK Healthcare video (Kokoro TTS, Apache-2.0). One clip per part; writes narr.js with the timings
the stage uses, and voice.wav (the full narration track at those times).
Usage: python3 narrate.py [voice] [speed]"""
import json, sys, wave
import numpy as np
from kokoro_onnx import Kokoro

VOICE = sys.argv[1] if len(sys.argv) > 1 else "af_heart"
SPEED = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
SR = 24000
k = Kokoro("/tmp/claude-0/video/tts/kokoro-v1.0.onnx", "/tmp/claude-0/video/tts/voices-v1.0.bin")

HOOK = ["Waiting in long queues?", "Travelling far to see a doctor?", "Forgetting your medicines?"]
INTRO = "Meet AK Healthcare. Your doctor and dentist, in your phone. From Kapoor Clinic, Palia Kalan."
SCENES = [  # same order as the stage's scene list
    "Your whole health, in one free app. Doctors, medicines, health records, and answers to your health questions.",
    "See your own clinic doctors. Doctor Anil Kapoor, and our dentist, Doctor Siddharth Kapoor. Choose a video call, or a clinic visit.",
    "Booking takes four easy steps. Make a free account. Choose the doctor and the time. Pay safely online. And meet your doctor.",
    "No travel. No queue. Your video call happens right inside the app.",
    "You get a receipt, you can add the visit to your calendar, and the app reminds you before it starts.",
    "After the visit, your prescription and the doctor's notes stay in your phone, with simple care steps for home.",
    "Have a question later? Chat with your doctor, by text or by voice, for seven days after your visit.",
    "Never miss a dose. Reminders come on time, even when the app is closed. And your family can be told if a dose is missed.",
    "Track your blood pressure, sugar, oxygen, pulse and weight. The app tells you clearly when a reading is high.",
    "Your sugar diary even shows your estimated H B A one C.",
    "Log your sleep and your walking, check in on how you feel, or relax with calm breathing.",
    "Not feeling well? Tap where it hurts, and the app helps you know what to do next.",
    "Ask AI any health question, and get answers in simple words, in your own language. A real doctor can check the answer, for free.",
    "Your reports, vaccines, Abha number and insurance papers. All in one safe place.",
    "Your emergency card shows your blood group, allergies and medicines, with one one two, just one tap away.",
    "Need a medicine shop? Find one near you, anywhere in the world.",
    "Add your family, and book visits for your children and parents.",
    "Living outside India? Book in your own time zone, and see your own country's emergency number.",
    "Use the app in English, Hindi, and many more languages.",
    "No ads. No tracking. Your health stays private.",
]
OUTRO = "AK Healthcare. Start free today, at AK healthcare dot site."


FIX = {  # Indian names said the Indian way (espeak's guesses are American)
    "kæpˈʊɹ": "kəpˈʊɹ", "ˈænɪl": "ənˈiːl", "sˈɪdɑːɹθ": "sɪdˈɑːɹθ", "pˈeɪliə": "pəlˈiːjə", "kˈælæn": "kəlˈɑːn", "ɐbhˈæ": "ˈɑːbʰə",
    "ɐ kˈeɪ": "ˌeɪkˈeɪ", "ɐ ˈaɪ": "ˌeɪˈaɪ", "bˈiː ɐ wˈʌn": "bˈiː ˌeɪ wˈʌn"}


def say(text):
    ph = k.tokenizer.phonemize(text, "en-us")
    for a, b in FIX.items(): ph = ph.replace(a, b)
    a, sr = k.create(ph, voice=VOICE, speed=SPEED, lang="en-us", is_phonemes=True)
    assert sr == SR
    a = np.asarray(a, dtype=np.float32)
    nz = np.where(np.abs(a) > 0.01)[0]  # trim silence at both ends
    return a[max(0, nz[0] - 600): nz[-1] + 1200] if len(nz) else a


clips = []  # (start, audio)
t = 0.35; qt = []
for q in HOOK:
    a = say(q); qt.append(round(t - 0.12, 3)); clips.append((t, a)); t += len(a) / SR + 0.32
hook_end = t + 0.15
a = say(INTRO); intro_start = hook_end + 0.55; clips.append((intro_start, a))
intro_end = max(hook_end + 4.2, intro_start + len(a) / SR + 0.7)
durs = []; t = intro_end
for line in SCENES:
    a = say(line); d = len(a) / SR
    clips.append((t + 0.35, a)); dur = max(4.4, d + 0.35 + 0.75); durs.append(round(dur, 3)); t += dur
out_at = t
a = say(OUTRO); clips.append((out_at + 1.0, a)); total = max(out_at + 8.0, out_at + 1.0 + len(a) / SR + 3.5)
n = int(total * SR) + SR; v = np.zeros(n, np.float32)
for st, a in clips:
    i = int(st * SR); v[i:i + len(a)] += a
v = v[:int(total * SR)]
v = v / max(1e-6, np.abs(v).max()) * 0.92
with wave.open("/tmp/claude-0/video/voice.wav", "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((v * 32767).astype("<i2").tobytes())
marks = {"q": qt, "HOOK": round(hook_end, 3), "INTRO": round(intro_end, 3), "durs": durs, "OUT_AT": round(out_at, 3), "TOTAL": round(total, 3),
         "clips": [[round(st, 3), round(len(a) / SR, 3)] for st, a in clips]}
open("/tmp/claude-0/video/narr.js", "w").write("window.NARR = " + json.dumps(marks) + ";\n")
print(json.dumps({x: marks[x] for x in ("q", "HOOK", "INTRO", "OUT_AT", "TOTAL")}), "scenes", durs)
