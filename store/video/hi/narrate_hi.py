# Hindi voice-over for the 45 s patient guide (Kokoro TTS, Apache-2.0). Writes vo/<n>.wav and prints durations.
import sys, json, numpy as np, soundfile as sf
from kokoro_onnx import Kokoro
V = sys.argv[1] if len(sys.argv) > 1 else "hf_alpha"
SP = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
LINES = [
 "ए के हेल्थ केयर ऐप, ऐसे चलाएँ।",
 "हमारे डॉक्टर: डॉक्टर अनिल कपूर, एम डी मेडिसिन, और डॉक्टर सिद्धार्थ कपूर, दाँतों के डॉक्टर।",  # owner 2026-12-14: Dr. Anil is MD Medicine; 2026-12-28: say "डॉक्टर" before both names
 "पहले, इसमें अपना अकाउंट बनाएँ।",
 "होम पर, सब कुछ एक जगह।",
 "अपनी परेशानी चुनें, डॉक्टर बुक करें।",
 "आज, कल या परसों का दिन चुनें। फिर ग्यारह से एक, या तीन से पाँच बजे का, खाली समय दबाएँ।",
 "ऐप से बुकिंग करें, या नौ चार एक पाँच दो, तीन दो दो तीन एक पर, कॉल करके भी अपॉइंटमेंट लें।",
 "बुकिंग पक्की करें। पैसे ऐप में नहीं, क्लिनिक को दें।",  # 2026-12-28: no online payment in the app any more (was "ऑनलाइन पैसे दें, बुकिंग पक्की।")
 "समय पर, वीडियो कॉल शुरू करें।",
 "डॉक्टर का पर्चा, ऐप में ही मिलेगा।",
 "दवा के समय, आपके नाम के साथ, अलार्म बजेगा।",
 "बीपी और शुगर, यहाँ लिख लें।",
 "कोई भी सवाल हो, रिकॉर्ड करके डॉक्टर को भेजें। डॉक्टर समय निकालकर, जवाब देंगे।",
 "इमरजेंसी में, एक टैप में कॉल।",
 "पास की दवा दुकान, नक्शे पर।",
 "घरवालों के लिए भी, बुकिंग करें।",
 "अब अपॉइंटमेंट लेना हुआ और आसान, ए के हेल्थ केयर में।",  # owner 2026-12-14: this line at the end
 "आज ही, इस ऐप का इस्तेमाल करें। ए के हेल्थ केयर डॉट साइट।",
 # 18-21: the opening hook before the logo (owner 2026-12-14: "the video should make people want to try the app"), a little faster
 "डॉक्टर को दिखाने के लिए, घंटों लाइन में?",  # owner 2026-12-14 night: removed from the video (not used)
 # 19-22: the owner's own lines (2026-12-14 night, spelling corrected), right after the gold line
 "अपॉइंटमेंट लेने के लिए, ए के हेल्थ केयर ऐप का इस्तेमाल करें।",
 "इस ऐप में कई सुविधाएँ मिलेंगी, जैसे कि दवाई समय पर लेने के लिए, याद दिलाएगा।",
 "आप ऐप की मदद से भी अपॉइंटमेंट ले सकते हैं, या फिर इस नंबर पर कॉल करके, जिससे आपके समय की बचत होगी।",
 "ए के हेल्थ केयर में, बहुत सारी सुविधाएँ उपलब्ध हैं, जैसे कि एक्स-रे, अल्ट्रासाउंड, आदि।",
]
SPEED = {18: 1.1, 19: 1.08, 20: 1.08, 21: 1.08, 22: 1.08}
k = Kokoro('/tmp/claude-0/video/tts/kokoro-v1.0.onnx', '/tmp/claude-0/video/tts/voices-v1.0.bin')
out = []
ONLY = [int(x) for x in sys.argv[3].split(',')] if len(sys.argv) > 3 else None  # remake only these lines
if ONLY: out = json.load(open('/tmp/claude-0/video/hi/vo/durs.json'))
for i, t in enumerate(LINES):
    if ONLY and i not in ONLY: continue
    a, sr = k.create(t, voice=V, speed=SPEED.get(i, SP), lang='hi')
    a = np.asarray(a, dtype=np.float32)
    # trim silence at both ends
    thr = 0.01 * np.max(np.abs(a)); idx = np.where(np.abs(a) > thr)[0]
    a = a[max(0, idx[0] - 240): idx[-1] + 480]
    sf.write(f'/tmp/claude-0/video/hi/vo/{i}.wav', a, sr)
    while ONLY and len(out) <= i: out.append(0)
    if ONLY: out[i] = round(len(a) / sr, 3)
    else: out.append(round(len(a) / sr, 3))
    print(i, out[-1], t, k.tokenizer.phonemize(t, 'hi'))
json.dump(out, open('/tmp/claude-0/video/hi/vo/durs.json', 'w'))
print("total speech", round(sum(out), 2))
