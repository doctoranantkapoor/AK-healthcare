"""Very simple Hindi (owner 2026-12-13: "the Hindi is very hard to read ... very very simple Hindi in the app also"):
ak_hisimple.PAIRS win over the older dictionary, use everyday words, keep the same numbers as the English, and the
Hindi-only rules (HI_RULES_JS) turn dates, times, greetings and dose counts into simple Hindi."""
import json, os, re, subprocess, sys, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ak_app, ak_home, ak_hisimple  # noqa: E402  (ak_app first, as on the server)
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


DEV = re.compile("[ऀ-ॿ]")
P = dict(ak_hisimple.PAIRS)
check("about 200 simple lines", len(P) >= 200, len(P))
check("no English line is listed twice", len(P) == len(ak_hisimple.PAIRS))

# the dictionary the phones load: the simple lines win over the older ones
x = requests.Session(); x.cookies.set("akl", "hi")
d = x.get(B + "/i18n/hi.json?v=1").json()
lost = [en for en, hi in P.items() if d.get(ak_home._hash(en)) != hi]
check("every simple line is what phones get", not lost, lost[:5])
for en, hi in (("Pay", "पैसे दें"), ("Confirmed", "पक्की"), ("Blood pressure", "बीपी"), ("AK Healthcare", "एके हेल्थकेयर"),
               ("Doctor's notes", "डॉक्टर का पर्चा"), ("Type a message", "मैसेज लिखें")):
    check(f"{en!r} -> {hi}", d.get(ak_home._hash(en)) == hi, d.get(ak_home._hash(en)))

# owner 2026-12-13: "अकाउंट", not "खाता", for the app account; words that only contain the letters (दिखाते) stay
for en, hi in (("Create account", "अकाउंट बनाएँ"), ("Create your account", "अपना अकाउंट बनाएँ"), ("I already have an account", "मेरा अकाउंट पहले से है"),
               ("My account", "मेरा अकाउंट")):
    check(f"{en!r} -> {hi}", d.get(ak_home._hash(en)) == hi, d.get(ak_home._hash(en)))
check("no खाता / खाते left anywhere in the Hindi", not [v for v in d.values() if ak_app._KHATA.search(v)])
check("दिखाते is left alone", d.get(ak_home._hash("Simple charts that show how you are doing.")) == "आसान चार्ट जो दिखाते हैं कि आप कैसे हैं।")

# everyday words only
HARD = ("परामर्श", "भुगतान", "निदान", "आपातकालीन", "दंत चिकित्सक", "वैकल्पिक", "स्वास्थ्य चेतावनी", "चिकित्सीय", "औषधि")
bad = [(en, hi) for en, hi in P.items() if any(w in hi for w in HARD)]
check("no hard book words in the simple lines", not bad, bad[:5])
check("every simple line is Hindi (web addresses stay as they are)", all(DEV.search(hi) or hi == en for en, hi in P.items()),
      [en for en, hi in P.items() if not DEV.search(hi) and hi != en][:5])
nums = [(en, hi) for en, hi in P.items() if set(re.findall(r"\d+", en)) != set(re.findall(r"\d+", hi))]  # "10-10 मिनट" is fine
check("numbers stay the same as in English", not nums, nums[:5])

# the page carries the rules only through the Hindi script
t = x.get(B + "/login").text
check("Hindi pages carry the date and time rules", "function rx(t)" in t and "L==='hi'?rx(t)" in t)
check("placeholders are translated too (textarea fix)",
      ak_app.LG_JS.index("['placeholder','title','aria-label','alt']") < ak_app.LG_JS.index("if(T[n.nodeName]||n.getAttribute('translate')==='no')return;"))

# the rules themselves, run in node with a small dictionary
D = {ak_home._hash(k): v for k, v in (("Blood pressure", "बीपी"), ("High", "ज़्यादा"), ("Dr. Anil Kapoor", "डॉ. अनिल कपूर"))}
js = ("var D=" + json.dumps(D, ensure_ascii=False) + ";"
      "function h(s){var x=2166136261;for(var i=0;i<s.length;i++){x^=s.charCodeAt(i);x=Math.imul(x,16777619)>>>0}return x.toString(36)}"
      + ak_app.HI_RULES_JS +
      "var I=JSON.parse(require('fs').readFileSync(0,'utf8'));console.log(JSON.stringify(I.map(rx)))")
CASES = [
    ("Sun 13 Dec, 6:57 PM", "रवि, 13 दिसंबर, शाम 6:57"),
    ("Wednesday 2 December, 9:30 AM", "बुधवार, 2 दिसंबर, सुबह 9:30"),
    ("12:05 AM", "रात 12:05"),
    ("1:15 PM", "दोपहर 1:15"),
    ("Good evening, Riya", "नमस्ते, Riya"),
    ("2 of 4 doses taken today", "आज 4 में से 2 बार दवा ली"),
    ("1 new", "1 नया"),
    ("💬 Dr. Anil Kapoor", "💬 डॉ. अनिल कपूर"),
    ("Dr. Anil Kapoor will be called inside this app.", "डॉ. अनिल कपूर आपको इसी ऐप में कॉल करेंगे।"),
    ("Blood pressure 152/96 · High", "बीपी 152/96 · ज़्यादा"),
    ("71 kg", "71 किलो"),
    ("Sundown 5 Decimal", ""),          # not a date
    ("Call 112 now", ""),               # not touched
]
out = subprocess.run(["node", "-e", js], input=json.dumps([c for c, _ in CASES]), capture_output=True, text=True)
try:
    got = json.loads(out.stdout)
except Exception:
    got = [None] * len(CASES); print(out.stderr[:500])
for (en, want), g in zip(CASES, got):
    check(f"rule: {en!r}", g == want, g)

print(f"{ok} passed, {fail} failed")
